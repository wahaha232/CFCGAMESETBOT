param(
    [int]$Port = 8189,
    [double]$Duration = 150.0,
    [int64]$Seed = 2026121388
)

$ErrorActionPreference = "Stop"
$ComfyRoot = "G:\ComfyUI"
$PythonExe = Join-Path $ComfyRoot "python_embeded\python.exe"
$MainPy = Join-Path $ComfyRoot "ComfyUI\main.py"
$BaseUrl = "http://127.0.0.1:$Port"
$OutSub = "cfc12_5min_bgm"
$OutDir = Join-Path $ComfyRoot "ComfyUI\output\$OutSub"

$caption = @"
Global Metadata: Modern British Premier League television sports broadcast instrumental theme, sleek dramatic electronic orchestral news underscore. 118 BPM, D minor uplifting cinematic matchday energy, clean studio broadcast mix, strictly instrumental, no vocals, no singing, no voice, no lyrics.
Arrangement: Pulsing muted synth bassline, crisp modern broadcast percussion, driving staccato strings, subtle stadium brass swells designed to sit smoothly underneath a British sports presenter voiceover, seamless loopable structure with a clean resolved outro.
"@

$ComfyProc = $null
try {
    Get-CimInstance Win32_Process -Filter "Name = 'python.exe'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match "--port $Port" } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    Start-Sleep -Seconds 1

    Write-Host "[1/2] Starting ComfyUI on port $Port for MiniMax-Music-3 Premier League BGM..." -ForegroundColor Yellow
    $argsList = @("-s", $MainPy, "--windows-standalone-build", "--disable-assets", "--lowvram", "--listen", "127.0.0.1", "--port", "$Port")
    $ComfyProc = Start-Process -FilePath $PythonExe -ArgumentList $argsList -WorkingDirectory $ComfyRoot -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 120; $i++) {
        if ($ComfyProc.HasExited) { throw "ComfyUI exited unexpectedly." }
        try { Invoke-RestMethod -Uri "$BaseUrl/system_stats" -TimeoutSec 2 | Out-Null; $ready = $true; break } catch { Start-Sleep -Seconds 2 }
    }
    if (-not $ready) { throw "Timed out waiting for ComfyUI." }

    Write-Host "[2/2] Generating ${Duration}s instrumental Premier League BGM with MiniMax-Music-3..." -ForegroundColor Cyan
    $wf = @{
        "1" = @{ class_type = "UNETLoader"; inputs = @{ unet_name = "minimax_music3_dit_int8_convrot.safetensors"; weight_dtype = "default" } }
        "2" = @{ class_type = "CLIPLoader"; inputs = @{ clip_name = "minimax_music3_text_encoder_pruned_int8_convrot.safetensors"; type = "minimax"; device = "default" } }
        "3" = @{ class_type = "VAELoader"; inputs = @{ vae_name = "minimax_music3_dav.safetensors" } }
        "4" = @{ class_type = "MiniMaxMusic3TextEncode"; inputs = @{ clip = @("2", 0); caption = $caption; lyrics = "[Instrumental]"; seed = $Seed; max_duration = $Duration; cfg_scale = 1.7; top_k = 50 } }
        "5" = @{ class_type = "ConditioningZeroOut"; inputs = @{ conditioning = @("4", 0) } }
        "6" = @{ class_type = "EmptyMiniMaxMusic3LatentAudio"; inputs = @{ seconds = @("4", 1); batch_size = 1 } }
        "7" = @{ class_type = "KSampler"; inputs = @{ model = @("1", 0); positive = @("4", 0); negative = @("5", 0); latent_image = @("6", 0); seed = $Seed; steps = 25; cfg = 1.7; sampler_name = "euler"; scheduler = "simple"; denoise = 1.0 } }
        "8" = @{ class_type = "VAEDecodeAudioTiled"; inputs = @{ samples = @("7", 0); vae = @("3", 0); tile_size = 1536; overlap = 64 } }
        "9" = @{ class_type = "SaveAudioMP3"; inputs = @{ audio = @("8", 0); filename_prefix = "$OutSub/pl_broadcast_theme_MiniMaxMusic3"; quality = "320k" } }
    }
    $body = @{ prompt = $wf } | ConvertTo-Json -Depth 10
    $resp = Invoke-RestMethod -Uri "$BaseUrl/prompt" -Method Post -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -ContentType "application/json; charset=utf-8"
    $pidId = $resp.prompt_id

    $t0 = Get-Date
    while ($true) {
        Start-Sleep -Seconds 3
        if ($ComfyProc.HasExited) { throw "ComfyUI exited during MiniMax-Music-3." }
        $hist = $null
        try { $hist = Invoke-RestMethod -Uri "$BaseUrl/history/$pidId" -TimeoutSec 15 } catch { continue }
        if ($hist -and $hist.$pidId) {
            if ($hist.$pidId.status.status_str -eq "error") { throw "MiniMax-Music-3 error" }
            $elapsed = [int]((Get-Date) - $t0).TotalSeconds
            $mp3 = Get-ChildItem -LiteralPath $OutDir -Filter "pl_broadcast_theme_MiniMaxMusic3*.mp3" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
            Write-Host ("DONE in {0}s -> {1}" -f $elapsed, $mp3.FullName) -ForegroundColor Green
            break
        }
    }
}
finally {
    if ($ComfyProc -and -not $ComfyProc.HasExited) {
        Stop-Process -Id $ComfyProc.Id -Force -ErrorAction SilentlyContinue
    }
}
