param(
    [int]$Port = 8189
)

$ErrorActionPreference = "Stop"
$ComfyRoot = "G:\ComfyUI"
$ProjectRoot = "G:\CFCGAMESETBOT"
$PythonExe = Join-Path $ComfyRoot "python_embeded\python.exe"
$MainPy = Join-Path $ComfyRoot "ComfyUI\main.py"
$Ffmpeg = "G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
$BaseUrl = "http://127.0.0.1:$Port"
$InputDir = Join-Path $ComfyRoot "ComfyUI\input"
$OutImgSub = "cfc12_fix_img"
$OutVidSub = "cfc12_5min_i2v"
$OutImgDir = Join-Path $ComfyRoot "ComfyUI\output\$OutImgSub"
$OutClipDir = Join-Path $ComfyRoot "ComfyUI\output\$OutVidSub"
$BackupDir = Join-Path $OutClipDir "_backup_v3"

$FinalVoMp4 = Join-Path $ProjectRoot "output\MCI_3_3_CHE_12Scenes_5Min_MiniMaxH3_EN_UK.mp4"
$FinalBgm1  = Join-Path $ProjectRoot "output\MCI_3_3_CHE_12Scenes_7Min_With_BlueIsTheColour_BGM.mp4"
$FinalBgm2  = Join-Path $ProjectRoot "output\MCI_3_3_CHE_12Scenes_7Min_With_MIDI_Piano_BGM.mp4"
$BgmNoVoc   = Join-Path $ProjectRoot "data\bgm\blue_is_the_colour_no_vocals.wav"
$BgmMidi    = Join-Path $ProjectRoot "data\bgm\blue_is_the_colour_midi_synth.wav"

New-Item -ItemType Directory -Path $BackupDir -Force | Out-Null
foreach ($pat in @("Scene_03_Haaland_Goal_1_1_*.mp4", "Scene_09_Xabi_Alonso_Press_*.mp4")) {
    Get-ChildItem -LiteralPath $OutClipDir -Filter $pat -ErrorAction SilentlyContinue | ForEach-Object {
        Move-Item -LiteralPath $_.FullName -Destination (Join-Path $BackupDir $_.Name) -Force
    }
}

# Ensure original Scene_03 & Scene_09 JPGs are in ComfyUI\input
$src03 = Join-Path $ProjectRoot "_archive\ref_style_12_scenes_v2\man_city_3_3_chelsea_stickman_12_scenes\Scene_03_Haaland_Goal_1_1.jpg"
$src09 = Join-Path $ProjectRoot "_archive\ref_style_12_scenes_v2\man_city_3_3_chelsea_stickman_12_scenes\Scene_09_Xabi_Alonso_Press.jpg"
Copy-Item -LiteralPath $src03 -Destination (Join-Path $InputDir "orig_Scene_03.jpg") -Force
Copy-Item -LiteralPath $src09 -Destination (Join-Path $InputDir "orig_Scene_09.jpg") -Force

function Wait-ComfyJob {
    param([string]$PromptId, [string]$Label, [System.Diagnostics.Process]$Proc)
    $t0 = Get-Date
    while ($true) {
        Start-Sleep -Seconds 5
        if ($Proc.HasExited) { throw "ComfyUI exited unexpectedly during $Label." }
        $hist = $null
        try { $hist = Invoke-RestMethod -Uri "$BaseUrl/history/$PromptId" -TimeoutSec 15 } catch { continue }
        if ($hist -and $hist.$PromptId) {
            if ($hist.$PromptId.status.status_str -eq "error") { throw "ComfyUI error on $Label" }
            Write-Host ("  DONE {0} in {1}s" -f $Label, [int]((Get-Date) - $t0).TotalSeconds) -ForegroundColor Green
            return $hist.$PromptId
        }
    }
}

$ComfyProc = $null
try {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "--port $Port" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1

    Write-Host "[1/5] Starting ComfyUI on port $Port (--lowvram)..." -ForegroundColor Yellow
    $argsList = @("-s", $MainPy, "--windows-standalone-build", "--disable-assets", "--lowvram", "--listen", "127.0.0.1", "--port", "$Port")
    $ComfyProc = Start-Process -FilePath $PythonExe -ArgumentList $argsList -WorkingDirectory $ComfyRoot -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($ComfyProc.HasExited) { throw "ComfyUI exited unexpectedly." }
        try { Invoke-RestMethod -Uri "$BaseUrl/system_stats" -TimeoutSec 2 | Out-Null; $ready = $true; break } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw "Timed out waiting for ComfyUI." }

    # STEP 2A: Fix Scene 03 Image (Haaland SHORT blonde hair, no ponytail, strictly 1 ball)
    Write-Host "[2/5] Editing Scene_03 image (Haaland short blonde hair)..." -ForegroundColor Cyan
    $pImg03 = "Edit <Picture 1>. Strictly preserve the exact 16:9 white dot-grid whiteboard background, bold hand-drawn black-ink stickman comic style, goal net, diving goalkeeper, Chelsea defender, single soccer ball inside the left corner of the net, dashed arrow, and all text 100% UNCHANGED. Make ONLY ONE edit to player 'HAALAND 9': REMOVE his ponytail/man-bun completely and give Erling Haaland neat SHORT CROPPED BLONDE HAIR (modern short football haircut, no long hair, no bun, no ponytail). Strictly keep ONLY ONE soccer ball in the entire image."
    $wfImg03 = @{
        "1"  = @{ class_type = "UnetLoaderGGUF"; inputs = @{ unet_name = "minimax_h3_image_pruned-Q4_K_M.gguf" } }
        "2"  = @{ class_type = "CLIPLoaderGGUF"; inputs = @{ clip_name = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"; type = "minimax" } }
        "3"  = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_image_vae_fp16.safetensors" } }
        "5"  = @{ class_type = "LoadImage"; inputs = @{ image = "orig_Scene_03.jpg" } }
        "4"  = @{ class_type = "MiniMaxH3ImageConditioning"; inputs = @{ clip = @("2", 0); vae = @("3", 0); prompt = $pImg03; width = 1344; height = 768; "images.image_1" = @("5", 0) } }
        "6"  = @{ class_type = "ConditioningZeroOut"; inputs = @{ conditioning = @("4", 0) } }
        "8"  = @{ class_type = "KSampler"; inputs = @{ model = @("1", 0); positive = @("4", 0); negative = @("6", 0); latent_image = @("4", 1); seed = 2026121303; steps = 6; cfg = 1.0; sampler_name = "euler"; scheduler = "simple"; denoise = 1.0 } }
        "9"  = @{ class_type = "VAEDecode"; inputs = @{ samples = @("8", 0); vae = @("3", 0) } }
        "10" = @{ class_type = "SaveImage"; inputs = @{ images = @("9", 0); filename_prefix = "$OutImgSub/Scene_03_fixed" } }
    }
    $r = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ prompt = $wfImg03 } | ConvertTo-Json -Depth 10))) -ContentType "application/json; charset=utf-8"
    Wait-ComfyJob -PromptId $r.prompt_id -Label "IMG Scene_03" -Proc $ComfyProc | Out-Null
    $img03File = Get-ChildItem -LiteralPath $OutImgDir -Filter "Scene_03_fixed_*.png" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    Copy-Item -LiteralPath $img03File.FullName -Destination (Join-Path $InputDir "cfc12_Scene_03_fixed.png") -Force

    # STEP 2B: Fix Scene 09 Image (Xabi Alonso cartoon portrait face + blurred sponsor-free blue backdrop)
    Write-Host "[2/5] Editing Scene_09 image (Xabi Alonso likeness + blurred sponsor-free backdrop)..." -ForegroundColor Cyan
    $pImg09 = "Edit <Picture 1>. Strictly preserve the exact 16:9 white dot-grid whiteboard background, bold hand-drawn black-ink editorial cartoon style, press desk, microphones, reporter stickmen with cameras, all four speech bubbles and all text ('XABI ALONSO POST-MATCH INTERVIEW', 'CHELSEA MANAGER', 'PRAISED OUR CHARACTER!', 'SET-PIECE WORKED', '1 POINT IS FAIR', 'VAR: 1 FOR US, 1 AGAINST', bottom banner) 100% UNCHANGED. Make TWO targeted edits: 1) Replace the blank stickman head of Xabi Alonso with a clean, recognizable hand-drawn comic caricature portrait of Chelsea manager Xabi Alonso featuring neat swept-back dark brown hair, sharp Spanish eyebrows, expressive thoughtful eyes, and a neat trimmed short beard/stubble (matching clean hand-drawn editorial cartoon style). 2) REMOVE ALL Nike swooshes, Three '3' logos, and every sponsor logo/text from the blue press conference backdrop behind him—replace the sponsor squares with clean, softly blurred hand-hatched light-blue and royal-blue abstract geometric squares (zero brand logos, zero Nike, zero Three)."
    $wfImg09 = @{
        "1"  = @{ class_type = "UnetLoaderGGUF"; inputs = @{ unet_name = "minimax_h3_image_pruned-Q4_K_M.gguf" } }
        "2"  = @{ class_type = "CLIPLoaderGGUF"; inputs = @{ clip_name = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"; type = "minimax" } }
        "3"  = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_image_vae_fp16.safetensors" } }
        "5"  = @{ class_type = "LoadImage"; inputs = @{ image = "orig_Scene_09.jpg" } }
        "4"  = @{ class_type = "MiniMaxH3ImageConditioning"; inputs = @{ clip = @("2", 0); vae = @("3", 0); prompt = $pImg09; width = 1344; height = 768; "images.image_1" = @("5", 0) } }
        "6"  = @{ class_type = "ConditioningZeroOut"; inputs = @{ conditioning = @("4", 0) } }
        "8"  = @{ class_type = "KSampler"; inputs = @{ model = @("1", 0); positive = @("4", 0); negative = @("6", 0); latent_image = @("4", 1); seed = 2026121309; steps = 6; cfg = 1.0; sampler_name = "euler"; scheduler = "simple"; denoise = 1.0 } }
        "9"  = @{ class_type = "VAEDecode"; inputs = @{ samples = @("8", 0); vae = @("3", 0) } }
        "10" = @{ class_type = "SaveImage"; inputs = @{ images = @("9", 0); filename_prefix = "$OutImgSub/Scene_09_fixed" } }
    }
    $r = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ prompt = $wfImg09 } | ConvertTo-Json -Depth 10))) -ContentType "application/json; charset=utf-8"
    Wait-ComfyJob -PromptId $r.prompt_id -Label "IMG Scene_09" -Proc $ComfyProc | Out-Null
    $img09File = Get-ChildItem -LiteralPath $OutImgDir -Filter "Scene_09_fixed_*.png" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    Copy-Item -LiteralPath $img09File.FullName -Destination (Join-Path $InputDir "cfc12_Scene_09_fixed.png") -Force

    # STEP 3: Regenerate I2V clips for Scene_03 (strictly 1 ball!) & Scene_09
    $StyleKeep = "Smooth 2D hand-drawn whiteboard stickman comic animation starting from <Picture 1>. Strictly preserve the exact pure white dot-grid background, bold black-ink outlines, character appearance, and keep all text sharp and unchanged."
    $VidJobs = @(
        @{
            name = "Scene_03_Haaland_Goal_1_1"
            input = "cfc12_Scene_03_fixed.png"
            seed = 2026121333
            motion = "$StyleKeep STRICTLY ONLY ONE SINGLE SOCCER BALL IN THE ENTIRE ANIMATION—keep only the single ball already inside the left corner of the goal net and NEVER spawn a second ball anywhere near Haaland's feet or inside the goal. The single soccer ball spins inside the rippling white net as the net shakes from impact, the diving blue goalkeeper lands on the grass, and short-haired sky-blue striker 'HAALAND 9' finishes his follow-through stride and pumps his fist."
        },
        @{
            name = "Scene_09_Xabi_Alonso_Press"
            input = "cfc12_Scene_09_fixed.png"
            seed = 2026121390
            motion = "$StyleKeep At the Chelsea press conference desk, manager Xabi Alonso (with his neat dark brown hair and short beard) nods thoughtfully, blinks, and gestures calmly with both hands while speaking into the microphones; foreground reporter cameras softly flash around the desk while the blurred logo-free blue backdrop and all speech bubbles stay completely crisp and static."
        }
    )

    Write-Host "[3/5] Regenerating Scene_03 & Scene_09 I2V clips..." -ForegroundColor Cyan
    foreach ($vj in $VidJobs) {
        $wfV = @{
            "1"  = @{ class_type = "UnetLoaderGGUF"; inputs = @{ unet_name = "minimax_h3_fl2va_pruned-Q4_K.gguf" } }
            "2"  = @{ class_type = "LoraLoaderModelOnly"; inputs = @{ model = @("1", 0); lora_name = "minimax_h3_fl2v_turbo_4step_v1.0_768p_comfyui_bf16.safetensors"; strength_model = 1.0 } }
            "3"  = @{ class_type = "CLIPLoaderGGUF"; inputs = @{ clip_name = "qwen3vl_32b_minimax_h3-Q2_K_M.gguf"; type = "minimax" } }
            "4"  = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_h3_video_vae_int8_convrot.safetensors" } }
            "5"  = @{ class_type = "LoadImage"; inputs = @{ image = $vj.input } }
            "6"  = @{ class_type = "MiniMaxH3ImageToVideo"; inputs = @{ clip = @("3", 0); vae = @("4", 0); first_frame = @("5", 0); prompt = $vj.motion; width = 864; height = 480; length = 73 } }
            "7"  = @{ class_type = "RandomNoise"; inputs = @{ noise_seed = $vj.seed } }
            "8"  = @{ class_type = "BasicGuider"; inputs = @{ model = @("2", 0); conditioning = @("6", 0) } }
            "9"  = @{ class_type = "KSamplerSelect"; inputs = @{ sampler_name = "res_multistep" } }
            "10" = @{ class_type = "BasicScheduler"; inputs = @{ model = @("2", 0); scheduler = "simple"; steps = 4; denoise = 1.0 } }
            "11" = @{ class_type = "SamplerCustomAdvanced"; inputs = @{ noise = @("7", 0); guider = @("8", 0); sampler = @("9", 0); sigmas = @("10", 0); latent_image = @("6", 1) } }
            "12" = @{ class_type = "VAEDecode"; inputs = @{ samples = @("11", 0); vae = @("4", 0) } }
            "13" = @{ class_type = "CreateVideo"; inputs = @{ images = @("12", 0); fps = 24.0 } }
            "14" = @{ class_type = "SaveVideo"; inputs = @{ video = @("13", 0); filename_prefix = "$OutVidSub/$($vj.name)"; format = "mp4"; codec = "h264" } }
        }
        $r = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes((@{ prompt = $wfV } | ConvertTo-Json -Depth 10))) -ContentType "application/json; charset=utf-8"
        Wait-ComfyJob -PromptId $r.prompt_id -Label "VID $($vj.name)" -Proc $ComfyProc | Out-Null
    }
}
finally {
    if ($ComfyProc -and -not $ComfyProc.HasExited) {
        Stop-Process -Id $ComfyProc.Id -Force -ErrorAction SilentlyContinue
        Start-Sleep -Seconds 2
    }
}

# STEP 4: Re-assemble pure-VO 7-min master MP4
Write-Host "[4/5] Re-assembling updated 7-min 1080p master MP4..." -ForegroundColor Yellow
& $PythonExe -u (Join-Path $ProjectRoot "core\assemble_12scenes_5min.py") --clips-dir $OutClipDir --output $FinalVoMp4 --bgm NONE
if ($LASTEXITCODE -ne 0) { throw "Re-assembly failed." }

# STEP 5: Re-mix BOTH BGM versions with clearly audible yet voice-safe volume (volume=0.32 + gentle 3:1 sidechain ducking)
Write-Host "[5/5] Mixing clearly audible Blue Is The Colour BGM (voice-safe sidechain)..." -ForegroundColor Yellow
$fc = "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[vo][vo_sc];[1:a]aloop=loop=-1:size=2e+09,aresample=48000,aformat=channel_layouts=stereo,highpass=f=70,lowpass=f=9000,volume=0.34[bgm_raw];[bgm_raw][vo_sc]sidechaincompress=threshold=0.03:ratio=2.8:attack=50:release=400:makeup=1[bgm_ducked];[vo][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,alimiter=limit=0.96[aout]"
& $Ffmpeg -y -hide_banner -loglevel error -i $FinalVoMp4 -i $BgmNoVoc -filter_complex $fc -map "0:v" -map "[aout]" -c:v copy -c:a aac -b:a 192k -movflags +faststart $FinalBgm1
& $Ffmpeg -y -hide_banner -loglevel error -i $FinalVoMp4 -i $BgmMidi  -filter_complex $fc -map "0:v" -map "[aout]" -c:v copy -c:a aac -b:a 192k -movflags +faststart $FinalBgm2

# Send fixed Scene_03 & Scene_09 clips to Telegram
try {
    $tgCfg = Get-Content "G:\ComfyUI\telegram_bot\config.json" -Raw | ConvertFrom-Json
    $tgState = Get-Content "G:\ComfyUI\telegram_bot\state.json" -Raw | ConvertFrom-Json
    $token = $tgCfg.token; $chatId = @($tgState.chats.PSObject.Properties.Name)[0]
    foreach ($pat in @("Scene_03_Haaland_Goal_1_1_*.mp4", "Scene_09_Xabi_Alonso_Press_*.mp4")) {
        $c = Get-ChildItem -LiteralPath $OutClipDir -Filter $pat | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($c) {
            & curl.exe -sS -X POST "https://api.telegram.org/bot$token/sendVideo" -F "chat_id=$chatId" -F "caption=[FIXED] $($c.BaseName)" -F "supports_streaming=true" -F "video=@$($c.FullName)" | Out-Null
            Write-Host "SENT TO TELEGRAM: $($c.Name)" -ForegroundColor Magenta
        }
    }
} catch {}

Write-Host "ALL 5 FIXES COMPLETE!" -ForegroundColor Green
