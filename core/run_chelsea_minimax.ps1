param(
    [Parameter(Mandatory = $true)]
    [string]$Storyboard,
    [string]$ReportTxt = "",
    [int]$Port = 8189,
    [int]$ImgWidth = 1024,
    [int]$ImgHeight = 576,
    [int]$ImgSteps = 4,
    [int]$VidWidth = 864,
    [int]$VidHeight = 480,
    [int]$VidLength = 158,
    [int]$VidSteps = 4,
    [double]$BgmDuration = 68.0,
    [int]$MaxDynamicShots = 2,
    [string]$JobType = "auto",
    [switch]$AllDynamic,
    [switch]$SkipProofread,
    [switch]$SkipBgm,
    [switch]$SendTelegram
)

$ErrorActionPreference = "Stop"
$CoreDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $CoreDir
$ComfyRoot = "G:\ComfyUI"
$PythonExe = Join-Path $ComfyRoot "python_embeded\python.exe"
$MainPy = Join-Path $ComfyRoot "ComfyUI\main.py"
$BaseUrl = "http://127.0.0.1:$Port"
$Ffmpeg = "G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
$InputDir = Join-Path $ComfyRoot "ComfyUI\input"

$sb = Get-Content -LiteralPath $Storyboard -Raw -Encoding UTF8 | ConvertFrom-Json
$slug = if ($sb.meta.slug) { $sb.meta.slug } else { [System.IO.Path]::GetFileNameWithoutExtension($Storyboard) }

$ImgOutSub = "cfcgamesetbot/${slug}_img"
$VidOutSub = "cfcgamesetbot/${slug}_av"
$BgmOutSub = "cfcgamesetbot/${slug}_bgm"

$ImgOutDir = Join-Path $ComfyRoot "ComfyUI\output\cfcgamesetbot\${slug}_img"
$VidOutDir = Join-Path $ComfyRoot "ComfyUI\output\cfcgamesetbot\${slug}_av"
$BgmOutDir = Join-Path $ComfyRoot "ComfyUI\output\cfcgamesetbot\${slug}_bgm"
$FinalMp4  = Join-Path $ProjectRoot "output\${slug}_MiniMax_EN_UK.mp4"

# Load Telegram config if requested
$TgToken = $null; $TgChatId = $null
if ($SendTelegram) {
    $TgConfigPath = Join-Path $ComfyRoot "telegram_bot\config.json"
    $TgStatePath = Join-Path $ComfyRoot "telegram_bot\state.json"
    if ((Test-Path $TgConfigPath) -and (Test-Path $TgStatePath)) {
        try {
            $tgCfg = Get-Content $TgConfigPath -Raw | ConvertFrom-Json
            $tgState = Get-Content $TgStatePath -Raw | ConvertFrom-Json
            $TgToken = $tgCfg.token
            $chatKeys = @($tgState.chats.PSObject.Properties.Name)
            if ($chatKeys.Count -gt 0) { $TgChatId = $chatKeys[0] }
        } catch {}
    }
}

function Get-ShortHash {
    param([string]$Text)
    $sha = [System.Security.Cryptography.SHA256]::Create()
    $bytes = [System.Text.Encoding]::UTF8.GetBytes($Text)
    $hash = $sha.ComputeHash($bytes)
    return ([System.BitConverter]::ToString($hash).Replace("-", "").Substring(0, 16).ToLower())
}

function Wait-ComfyJob {
    param(
        [string]$PromptId,
        [string]$Label,
        [System.Diagnostics.Process]$Proc,
        [int]$TimeoutSeconds = 1800,
        [int]$MaxHttpFailures = 20
    )
    $t0 = Get-Date
    $httpFail = 0
    while ($true) {
        Start-Sleep -Seconds 3
        if ($Proc.HasExited) { throw "ComfyUI exited unexpectedly during $Label." }
        $elapsed = [int]((Get-Date) - $t0).TotalSeconds
        if ($elapsed -gt $TimeoutSeconds) {
            throw "TIMEOUT: ComfyUI job $Label ($PromptId) exceeded ${TimeoutSeconds}s limit."
        }
        $hist = $null
        try {
            $hist = Invoke-RestMethod -Uri "$BaseUrl/history/$PromptId" -TimeoutSec 15
            $httpFail = 0
        } catch {
            $httpFail++
            if ($httpFail -ge $MaxHttpFailures) {
                throw "ComfyUI HTTP unreachable $httpFail consecutive times during $Label ($PromptId)."
            }
            continue
        }
        if ($hist -and $hist.$PromptId) {
            if ($hist.$PromptId.status.status_str -eq "error") {
                $errJson = $hist.$PromptId.status.messages | ConvertTo-Json -Depth 6 -Compress
                throw "ComfyUI error on ${Label}: $errJson"
            }
            Write-Host ("    DONE in {0}s" -f $elapsed) -ForegroundColor Green
            return $hist.$PromptId
        }
    }
}

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "  Chelsea Auto Broadcast | 100% MiniMax ComfyUI Pipeline [$slug]" -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan

# PHASE 0: AI Agent Automated Proofread (P0-1: never default to QA_PASS if skipped or failed!)
$ProofPy = Join-Path $CoreDir "ai_proofreader.py"
$QaStatus = "QA_UNCHECKED"
if (-not $SkipProofread -and (Test-Path $ProofPy)) {
    Write-Host "[0/5] Running AI Agent Broadcast Proofreader on storyboard..." -ForegroundColor Magenta
    & $PythonExe $ProofPy --storyboard $Storyboard --fix
    if ($LASTEXITCODE -ne 0) {
        Write-Host "[WARN] Proofreader exited with code $LASTEXITCODE -> marking QA_FAIL (auto-upload blocked)." -ForegroundColor Red
        $QaStatus = "QA_FAIL"
    } else {
        $sb = Get-Content -LiteralPath $Storyboard -Raw -Encoding UTF8 | ConvertFrom-Json
        $QaStatus = if ($sb.meta.PSObject.Properties['qa_status']) { [string]$sb.meta.qa_status } else { "QA_UNCHECKED" }
    }
}

# P0-4: Unified atomic GPU lock across ALL entry points (watcher / manual URL / studio / direct PS1)
$LockFile = Join-Path $ProjectRoot "data\gpu.lock"
$OwnLock = $false
if (-not $env:CFC_GPU_LOCK_HELD) {
    try {
        $fs = [System.IO.File]::Open($LockFile, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        $lockText = "pid=$PID started=$((Get-Date).ToString('o')) sb=$Storyboard`n"
        $lockBytes = [System.Text.Encoding]::UTF8.GetBytes($lockText)
        $fs.Write($lockBytes, 0, $lockBytes.Length)
        $fs.Close()
        $OwnLock = $true
    } catch {
        Write-Host "[BUSY] GPU lock already active ($LockFile). Exiting cleanly to avoid VRAM collision." -ForegroundColor Yellow
        exit 75
    }
}

$Shots = @($sb.shots)
$ComfyProc = $null
$bgmPath = ""

# Decide which shots are DYNAMIC (MiniMax-H3 FL2VA GPU video) vs STATIC (Ken Burns + UK Female TTS, ~8s/clip)
# Target: total video build <= 120 minutes on RTX 3060 12GB (default up to 5 dynamic key scenes)!
$DynamicSet = @{}
if ($AllDynamic) {
    foreach ($s in $Shots) { $DynamicSet[$s.name] = $true }
} elseif ($MaxDynamicShots -gt 0) {
    $explicit = @($Shots | Where-Object { $_.PSObject.Properties['motion'] -and $_.motion -eq 'dynamic' })
    if ($explicit.Count -gt 0) {
        foreach ($s in ($explicit | Select-Object -First $MaxDynamicShots)) { $DynamicSet[$s.name] = $true }
    } else {
        # Auto-pick up to MaxDynamicShots evenly distributed key scenes (always including Intro & Outro)
        if ($Shots.Count -le $MaxDynamicShots) {
            foreach ($s in $Shots) { $DynamicSet[$s.name] = $true }
        } else {
            $step = ($Shots.Count - 1) / [double]([Math]::Max(1, $MaxDynamicShots - 1))
            for ($k = 0; $k -lt $MaxDynamicShots; $k++) {
                $pickIdx = [int][Math]::Round($k * $step)
                $DynamicSet[$Shots[$pickIdx].name] = $true
            }
        }
    }
}
Write-Host ("Hybrid Motion Plan (<=120 min): {0} DYNAMIC key shots (MiniMax-H3 FL2VA) + {1} STATIC broadcast shots (Ken Burns + UK TTS)" -f $DynamicSet.Count, ($Shots.Count - $DynamicSet.Count)) -ForegroundColor Cyan

try {
    Write-Host "[1/5] Starting ComfyUI on port $Port (--disable-assets --lowvram)..." -ForegroundColor Yellow
    $argsList = @("-s", $MainPy, "--windows-standalone-build", "--disable-assets", "--lowvram", "--listen", "127.0.0.1", "--port", "$Port")
    $ComfyProc = Start-Process -FilePath $PythonExe -ArgumentList $argsList -WorkingDirectory $ComfyRoot -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($ComfyProc.HasExited) { throw "ComfyUI exited unexpectedly (code $($ComfyProc.ExitCode))." }
        try { Invoke-RestMethod -Uri "$BaseUrl/system_stats" -TimeoutSec 2 | Out-Null; $ready = $true; break } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw "Timed out waiting for ComfyUI on port $Port." }
    Write-Host "ComfyUI READY at $BaseUrl" -ForegroundColor Green

    # PHASE 1: MiniMax-H3-Image Keyframes
    Write-Host "[2/5] Generating $($Shots.Count) keyframes with MiniMax-H3-Image..." -ForegroundColor Yellow
    $idx = 0
    foreach ($s in $Shots) {
        $idx++
        $imgHash = Get-ShortHash "$($s.img_prompt)|$ImgWidth|$ImgHeight|$ImgSteps"
        $imgHashFile = Join-Path $ImgOutDir "$($s.name).hash"
        $existing = if (Test-Path $ImgOutDir) { Get-ChildItem -LiteralPath $ImgOutDir -Filter "$($s.name)_*.png" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 } else { $null }
        $savedHash = if (Test-Path $imgHashFile) { (Get-Content -LiteralPath $imgHashFile -Raw).Trim() } else { "" }
        if ($existing -and $existing.Length -gt 50KB -and $savedHash -eq $imgHash) {
            Write-Host "  [$idx/$($Shots.Count)] SKIP keyframe (hash match): $($existing.Name)" -ForegroundColor DarkGreen
            continue
        }
        $seed = Get-Random -Minimum 100000 -Maximum 999999999
        Write-Host ("  --> [{0}/{1}] Keyframe {2} (seed={3})" -f $idx, $Shots.Count, $s.name, $seed) -ForegroundColor Cyan
        $wfImg = @{
            "1"  = @{ class_type = "UnetLoaderGGUF"; inputs = @{ unet_name = "minimax_h3_image_pruned-Q4_K_M.gguf" } }
            "2"  = @{ class_type = "CLIPLoaderGGUF"; inputs = @{ clip_name = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"; type = "minimax" } }
            "3"  = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_image_vae_fp16.safetensors" } }
            "4"  = @{ class_type = "MiniMaxH3ImageConditioning"; inputs = @{ clip = @("2", 0); prompt = $s.img_prompt; width = $ImgWidth; height = $ImgHeight } }
            "5"  = @{ class_type = "ConditioningZeroOut"; inputs = @{ conditioning = @("4", 0) } }
            "8"  = @{ class_type = "KSampler"; inputs = @{ model = @("1", 0); positive = @("4", 0); negative = @("5", 0); latent_image = @("4", 1); seed = $seed; steps = $ImgSteps; cfg = 1.0; sampler_name = "euler"; scheduler = "simple"; denoise = 1.0 } }
            "9"  = @{ class_type = "VAEDecode"; inputs = @{ samples = @("8", 0); vae = @("3", 0) } }
            "10" = @{ class_type = "SaveImage"; inputs = @{ images = @("9", 0); filename_prefix = "$ImgOutSub/$($s.name)" } }
        }
        $body = @{ prompt = $wfImg } | ConvertTo-Json -Depth 10
        $resp = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ContentType "application/json; charset=utf-8"
        Wait-ComfyJob -PromptId $resp.prompt_id -Label "IMG $($s.name)" -Proc $ComfyProc | Out-Null
        New-Item -ItemType Directory -Path $ImgOutDir -Force | Out-Null
        Set-Content -LiteralPath $imgHashFile -Value $imgHash -Encoding ASCII
    }

    # Copy keyframes to ComfyUI\input
    $inputNames = @{}
    foreach ($s in $Shots) {
        $srcPng = Get-ChildItem -LiteralPath $ImgOutDir -Filter "$($s.name)_*.png" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if (-not $srcPng) { throw "Missing keyframe for $($s.name)" }
        $inName = "${slug}_$($s.name).png"
        Copy-Item -LiteralPath $srcPng.FullName -Destination (Join-Path $InputDir $inName) -Force
        $inputNames[$s.name] = $inName
    }

    # PHASE 2: Hybrid Motion — Dynamic Key Shots (MiniMax-H3 FL2VA) + Static Broadcast Shots (Ken Burns + UK Female TTS)
    Write-Host "[3/5] Generating $($Shots.Count) AV clips (Hybrid Dynamic-Key / Static-Rest Mode)..." -ForegroundColor Yellow
    $RenderStaticPy = Join-Path $CoreDir "render_static_clip.py"
    $idx = 0
    foreach ($s in $Shots) {
        $idx++
        $isDynamic = $DynamicSet.ContainsKey($s.name)
        $imgHashFile = Join-Path $ImgOutDir "$($s.name).hash"
        $imgH = if (Test-Path $imgHashFile) { (Get-Content -LiteralPath $imgHashFile -Raw).Trim() } else { "nohash" }
        $clipHash = Get-ShortHash "$($s.vid_prompt)|$($s.subtitle)|$imgH|$isDynamic|$VidWidth|$VidHeight|$VidLength|$VidSteps"
        $clipHashFile = Join-Path $VidOutDir "$($s.name).clip.hash"
        $savedClipHash = if (Test-Path $clipHashFile) { (Get-Content -LiteralPath $clipHashFile -Raw).Trim() } else { "" }
        $existing = if (Test-Path $VidOutDir) { Get-ChildItem -LiteralPath $VidOutDir -Filter "$($s.name)_*.mp4" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 } else { $null }
        if ($existing -and $existing.Length -gt 80KB -and $savedClipHash -eq $clipHash) {
            Write-Host "  [$idx/$($Shots.Count)] SKIP AV clip (hash match): $($existing.Name)" -ForegroundColor DarkGreen
            continue
        }
        if (-not $isDynamic -and (Test-Path $RenderStaticPy)) {
            $srcPng = Get-ChildItem -LiteralPath $ImgOutDir -Filter "$($s.name)_*.png" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            $staticMp4 = Join-Path $VidOutDir "$($s.name)_static.mp4"
            Write-Host ("  --> [{0}/{1}] STATIC Broadcast Clip {2} (Ken Burns + UK Female TTS ~30s)" -f $idx, $Shots.Count, $s.name) -ForegroundColor DarkCyan
            & $PythonExe $RenderStaticPy --image $srcPng.FullName --text "$($s.subtitle)" --output $staticMp4 --ffmpeg $Ffmpeg
            if ($LASTEXITCODE -ne 0) { throw "Static clip render failed for $($s.name)" }
            New-Item -ItemType Directory -Path $VidOutDir -Force | Out-Null
            Set-Content -LiteralPath $clipHashFile -Value $clipHash -Encoding ASCII
            continue
        }
        $seed = Get-Random -Minimum 100000 -Maximum 999999999
        Write-Host ("  --> [{0}/{1}] DYNAMIC Key Clip {2} (MiniMax-H3 FL2VA, seed={3})" -f $idx, $Shots.Count, $s.name, $seed) -ForegroundColor Cyan
        $wfVid = @{
            "1"  = @{ class_type = "UnetLoaderGGUF"; inputs = @{ unet_name = "minimax_h3_fl2va_pruned-Q4_K.gguf" } }
            "2"  = @{ class_type = "LoraLoaderModelOnly"; inputs = @{ model = @("1", 0); lora_name = "minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors"; strength_model = 1.0 } }
            "3"  = @{ class_type = "CLIPLoaderGGUF"; inputs = @{ clip_name = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"; type = "minimax" } }
            "4"  = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_video_vae_int8_convrot.safetensors" } }
            "15" = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_audio_vae_fp32.safetensors" } }
            "5"  = @{ class_type = "LoadImage"; inputs = @{ image = $inputNames[$s.name] } }
            "6"  = @{ class_type = "MiniMaxH3ImageToVideo"; inputs = @{ clip = @("3", 0); vae = @("4", 0); first_frame = @("5", 0); prompt = $s.vid_prompt; width = $VidWidth; height = $VidHeight; length = $VidLength } }
            "7"  = @{ class_type = "RandomNoise"; inputs = @{ noise_seed = $seed } }
            "8"  = @{ class_type = "BasicGuider"; inputs = @{ model = @("2", 0); conditioning = @("6", 0) } }
            "9"  = @{ class_type = "KSamplerSelect"; inputs = @{ sampler_name = "res_multistep" } }
            "10" = @{ class_type = "BasicScheduler"; inputs = @{ model = @("2", 0); scheduler = "simple"; steps = $VidSteps; denoise = 1.0 } }
            "11" = @{ class_type = "SamplerCustomAdvanced"; inputs = @{ noise = @("7", 0); guider = @("8", 0); sampler = @("9", 0); sigmas = @("10", 0); latent_image = @("6", 1) } }
            "12" = @{ class_type = "VAEDecode"; inputs = @{ samples = @("11", 0); vae = @("4", 0) } }
            "16" = @{ class_type = "VAEDecodeAudio"; inputs = @{ samples = @("11", 0); vae = @("15", 0) } }
            "13" = @{ class_type = "CreateVideo"; inputs = @{ images = @("12", 0); audio = @("16", 0); fps = 24.0 } }
            "14" = @{ class_type = "SaveVideo"; inputs = @{ video = @("13", 0); filename_prefix = "$VidOutSub/$($s.name)"; format = "mp4"; codec = "h264" } }
        }
        $body = @{ prompt = $wfVid } | ConvertTo-Json -Depth 10
        $resp = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ContentType "application/json; charset=utf-8"
        Wait-ComfyJob -PromptId $resp.prompt_id -Label "AV $($s.name)" -Proc $ComfyProc | Out-Null

        # If spoken script is longer than 6.5s (>25 words), smoothly extend the MiniMax-H3 FL2VA motion clip to full British anchor TTS duration
        $wordCount = (($s.subtitle -split '\s+') | Where-Object { $_ }).Count
        if ($wordCount -gt 25 -and (Test-Path $RenderStaticPy)) {
            $rawDyn = Get-ChildItem -LiteralPath $VidOutDir -Filter "$($s.name)_*.mp4" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            if ($rawDyn) {
                $fullDyn = Join-Path $VidOutDir "$($s.name)_dyn_full.mp4"
                & $PythonExe $RenderStaticPy --video-loop $rawDyn.FullName --text "$($s.subtitle)" --output $fullDyn --ffmpeg $Ffmpeg
                if ($LASTEXITCODE -ne 0) { throw "Dynamic full-VO extension failed for $($s.name)" }
            }
        }
        New-Item -ItemType Directory -Path $VidOutDir -Force | Out-Null
        Set-Content -LiteralPath $clipHashFile -Value $clipHash -Encoding ASCII
    }

    # PHASE 3: MiniMax-Music-3 Instrumental Broadcast BGM
    if (-not $SkipBgm) {
        Write-Host "[4/5] Generating instrumental Premier League BGM with MiniMax-Music-3..." -ForegroundColor Yellow
        $existingBgm = if (Test-Path $BgmOutDir) { Get-ChildItem -LiteralPath $BgmOutDir -Filter "pl_bgm_*.mp3" | Sort-Object LastWriteTime -Descending | Select-Object -First 1 } else { $null }
        if ($existingBgm -and $existingBgm.Length -gt 50KB) {
            Write-Host "  SKIP BGM (exists): $($existingBgm.Name)" -ForegroundColor DarkGreen
            $bgmPath = $existingBgm.FullName
        } else {
            $bgmSeed = Get-Random -Minimum 100000 -Maximum 999999999
            $bgmCaption = "Global Metadata: Modern British Premier League television sports broadcast instrumental theme, sleek dramatic electronic orchestral news underscore, 118 BPM, D minor uplifting cinematic tension, clean studio mix, strictly instrumental, no vocals, no singing, no lyrics. Arrangement: Pulsing muted synth bassline, crisp modern percussion, subtle driving staccato strings, understated brass swells suitable as background underscore beneath a news presenter voiceover."
            $wfBgm = @{
                "1" = @{ class_type = "UNETLoader"; inputs = @{ unet_name = "minimax_music3_dit_int8_convrot.safetensors"; weight_dtype = "default" } }
                "2" = @{ class_type = "CLIPLoader"; inputs = @{ clip_name = "minimax_music3_text_encoder_pruned_int8_convrot.safetensors"; type = "minimax"; device = "default" } }
                "3" = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_music3_dav.safetensors" } }
                "4" = @{ class_type = "MiniMaxMusic3TextEncode"; inputs = @{ clip = @("2", 0); caption = $bgmCaption; lyrics = "[Instrumental]"; seed = $bgmSeed; max_duration = $BgmDuration; cfg_scale = 1.7; top_k = 50 } }
                "5" = @{ class_type = "ConditioningZeroOut"; inputs = @{ conditioning = @("4", 0) } }
                "6" = @{ class_type = "EmptyMiniMaxMusic3LatentAudio"; inputs = @{ seconds = @("4", 1); batch_size = 1 } }
                "7" = @{ class_type = "KSampler"; inputs = @{ model = @("1", 0); positive = @("4", 0); negative = @("5", 0); latent_image = @("6", 0); seed = $bgmSeed; steps = 25; cfg = 1.7; sampler_name = "euler"; scheduler = "simple"; denoise = 1.0 } }
                "8" = @{ class_type = "VAEDecodeAudioTiled"; inputs = @{ samples = @("7", 0); vae = @("3", 0); tile_size = 1536; overlap = 64 } }
                "9" = @{ class_type = "SaveAudioMP3"; inputs = @{ audio = @("8", 0); filename_prefix = "$BgmOutSub/pl_bgm"; quality = "320k" } }
            }
            $body = @{ prompt = $wfBgm } | ConvertTo-Json -Depth 10
            $resp = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ContentType "application/json; charset=utf-8"
            Wait-ComfyJob -PromptId $resp.prompt_id -Label "BGM MiniMax-Music-3" -Proc $ComfyProc | Out-Null
            $existingBgm = Get-ChildItem -LiteralPath $BgmOutDir -Filter "pl_bgm_*.mp3" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            if ($existingBgm) { $bgmPath = $existingBgm.FullName }
        }
    }
}
finally {
    Write-Host "Shutting down ComfyUI (port $Port)..." -ForegroundColor Yellow
    if ($ComfyProc -and -not $ComfyProc.HasExited) {
        Stop-Process -Id $ComfyProc.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
    if ($OwnLock -and (Test-Path $LockFile)) {
        Remove-Item -LiteralPath $LockFile -Force -ErrorAction SilentlyContinue
    }
}

# PHASE 4: Assemble final broadcast MP4
Write-Host "[5/5] Assembling final broadcast MP4..." -ForegroundColor Yellow
$asmArgs = @(
    (Join-Path $CoreDir "assemble_chelsea_video.py"),
    "--storyboard", $Storyboard,
    "--clips-dir", $VidOutDir,
    "--ffmpeg", $Ffmpeg,
    "--output", $FinalMp4
)
if ($bgmPath) { $asmArgs += @("--bgm", $bgmPath) }
& $PythonExe @asmArgs
if ($LASTEXITCODE -ne 0) { throw "Final video assembly failed." }

# P0-02 + P0-1 + P0-3: Write verified Job Manifest JSON (with job_type, SHA-256 & strict QA status)
if (Test-Path $FinalMp4) {
    $mp4Hash = (Get-FileHash -LiteralPath $FinalMp4 -Algorithm SHA256).Hash.ToLower()
    $inferredType = if ($JobType -ne "auto") { $JobType } elseif ($slug -match "Daily") { "daily" } elseif ($slug -match "url_report") { "url" } else { "match" }
    $manifestPath = [System.IO.Path]::ChangeExtension($FinalMp4, ".manifest.json")
    $manifestObj = @{
        job_id = "${slug}_$(Get-Date -Format 'yyyyMMddHHmmss')"
        job_type = $inferredType
        slug = $slug
        title = "$($sb.meta.home_name) - $($sb.meta.away_name)"
        video_path = $FinalMp4
        video_sha256 = $mp4Hash
        qa_status = $QaStatus
        storyboard = $Storyboard
        created_at = (Get-Date).ToString("o")
    }
    $manifestObj | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $manifestPath -Encoding UTF8
    Write-Host "Manifest written (job_type=$inferredType, qa_status=$QaStatus): $manifestPath" -ForegroundColor Green
}

# P1-5: Telegram push with 48MB size guard, --form-string safe captions, and JSON ok verification
if ($SendTelegram -and $TgToken -and $TgChatId -and (Test-Path $FinalMp4)) {
    $sizeMb = [Math]::Round((Get-Item -LiteralPath $FinalMp4).Length / 1MB, 1)
    $cap = "$($sb.meta.home_name) | $($sb.meta.away_name) (${sizeMb}MB, QA=$QaStatus)"
    $tgResp = ""
    if ($sizeMb -le 48.0) {
        $tgResp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$TgToken/sendVideo" --form-string "chat_id=$TgChatId" --form-string "caption=$cap" -F "supports_streaming=true" -F "video=@$FinalMp4" 2>&1 | Out-String)
    } else {
        $thumb = Get-ChildItem -LiteralPath $ImgOutDir -Filter "01_*.png" -ErrorAction SilentlyContinue | Select-Object -First 1
        $msg = "$cap`n檔案大小 ${sizeMb}MB 超過 Telegram 50MB 上限，已存於本機：$FinalMp4"
        if ($thumb) {
            $tgResp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$TgToken/sendPhoto" --form-string "chat_id=$TgChatId" --form-string "caption=$msg" -F "photo=@$($thumb.FullName)" 2>&1 | Out-String)
        } else {
            $tgResp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$TgToken/sendMessage" --form-string "chat_id=$TgChatId" --form-string "text=$msg" 2>&1 | Out-String)
        }
    }
    if ($tgResp -match '"ok"\s*:\s*true') {
        Write-Host "Telegram notification confirmed OK." -ForegroundColor Magenta
    } else {
        Write-Host "[WARN] Telegram API did not return ok:true -> $tgResp" -ForegroundColor Yellow
    }
    if ($ReportTxt -and (Test-Path $ReportTxt)) {
        & curl.exe -sS -X POST "https://api.telegram.org/bot$TgToken/sendDocument" --form-string "chat_id=$TgChatId" -F "document=@$ReportTxt" | Out-Null
    }
}

Write-Host "DONE! Final Video: $FinalMp4" -ForegroundColor Green
