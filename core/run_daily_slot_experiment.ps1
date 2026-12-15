param(
    [Parameter(Mandatory = $true)]
    [string]$SlotName,
    [switch]$DemoMode,
    [switch]$SendTelegram
)

$ErrorActionPreference = "Stop"
$CoreDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $CoreDir
$PythonExe = "G:\ComfyUI\python_embeded\python.exe"
$Ffmpeg = "G:\AIMUSIC\AI_Music\tools\ffmpeg\bin\ffmpeg.exe"
$DailyDir = Join-Path $ProjectRoot "data\daily_reports"
$HistPath = Join-Path $ProjectRoot "data\history.tsv"
$DateTag = (Get-Date).ToString("yyyyMMdd")
$LogFile = Join-Path $DailyDir ("experiment_{0}_{1}.log" -f $DateTag, $SlotName)

New-Item -ItemType Directory -Path $DailyDir -Force | Out-Null

function Write-Log {
    param([string]$Msg)
    $line = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $Msg
    Write-Host $line
    Add-Content -Path $LogFile -Value $line -Encoding UTF8
}

try {
    $tStart = Get-Date
    $modeLabel = if ($DemoMode) { "DEMO (<50MB Telegram Direct)" } else { "FULL (10-Min Photorealistic Newspaper + Stickman)" }
    Write-Log "================================================================="
    Write-Log "  CFCGAMESETBOT Daily Auto Experiment [$SlotName] | $modeLabel"
    Write-Log "  Started: $($tStart.ToString('yyyy-MM-dd HH:mm:ss'))"
    Write-Log "================================================================="

    # 1. Fetch London/UK Media + X/Twitter Journalists & Build Storyboard
    Write-Log "[STEP 1/4] Running build_daily_report.py --slot $SlotName ..."
    $out = & $PythonExe (Join-Path $CoreDir "build_daily_report.py") --slot $SlotName 2>&1
    $out | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -ne 0) { throw "build_daily_report.py failed (exit $LASTEXITCODE)" }

    $txtLine = ($out | Select-String -Pattern '^\[DAILY\] Report TXT:\s*(.+)$' | Select-Object -First 1)
    $sbLine  = ($out | Select-String -Pattern '^\[DAILY\] Storyboard:\s*(.+)$' | Select-Object -First 1)
    if (-not $sbLine) { throw "Could not locate storyboard path." }

    $txtPath = if ($txtLine) { $txtLine.Matches[0].Groups[1].Value.Trim() } else { "" }
    $sbPath  = $sbLine.Matches[0].Groups[1].Value.Trim()

    # 2. Run AI Agent Proofreader
    Write-Log "[STEP 2/4] Running ai_proofreader.py --fix ..."
    & $PythonExe (Join-Path $CoreDir "ai_proofreader.py") --storyboard $sbPath --fix 2>&1 | ForEach-Object { Write-Log "$_" }

    # 3. Render ~10-Min Animated Photorealistic Newspaper + Stickman Video (~2 min!)
    $sbObj = Get-Content -LiteralPath $sbPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $suffix = if ($DemoMode) { "DEMO_TG_Under50MB" } else { "FULL_10Min_Stickman_EN_UK" }
    $finalMp4 = Join-Path $ProjectRoot ("output\{0}_{1}.mp4" -f $sbObj.meta.slug, $suffix)
    Write-Log "[STEP 3/4] Running render_daily_fast.py -> $finalMp4 ..."
    & $PythonExe (Join-Path $CoreDir "render_daily_fast.py") --storyboard $sbPath --output $finalMp4 --ffmpeg $Ffmpeg 2>&1 | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $finalMp4)) { throw "render_daily_fast.py failed" }

    $sizeMb = [Math]::Round((Get-Item -LiteralPath $finalMp4).Length / 1MB, 2)
    Write-Log "  Video ready: $finalMp4 ($sizeMb MB)"

    # Ensure Demo is strictly <48MB if ever larger
    if ($DemoMode -and $sizeMb -gt 48.0) {
        $compMp4 = $finalMp4 -replace '\.mp4$', '_480p.mp4'
        & $Ffmpeg -y -hide_banner -loglevel error -i $finalMp4 -vf "scale=854:480" -c:v libx264 -preset fast -b:v 400k -c:a aac -b:a 96k -movflags +faststart $compMp4
        Move-Item -Force $compMp4 $finalMp4
        $sizeMb = [Math]::Round((Get-Item -LiteralPath $finalMp4).Length / 1MB, 2)
    }

    # 4. Telegram Delivery (Demo & Full <48MB directly send playable MP4!)
    if ($SendTelegram) {
        $TgCfgPath = "G:\ComfyUI\telegram_bot\config.json"
        $TgStatePath = "G:\ComfyUI\telegram_bot\state.json"
        if ((Test-Path $TgCfgPath) -and (Test-Path $TgStatePath)) {
            $tgCfg = Get-Content $TgCfgPath -Raw | ConvertFrom-Json
            $tgState = Get-Content $TgStatePath -Raw | ConvertFrom-Json
            $tgToken = $tgCfg.token
            $chatKeys = @($tgState.chats.PSObject.Properties.Name)
            if ($tgToken -and $chatKeys.Count -gt 0) {
                $tgChatId = $chatKeys[0]
                $cap = "Chelsea Daily ($SlotName | $modeLabel) · ${sizeMb}MB"
                if ($sizeMb -le 48.0) {
                    $resp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$tgToken/sendVideo" `
                        --form-string "chat_id=$tgChatId" --form-string "caption=$cap" `
                        -F "supports_streaming=true" -F "video=@$finalMp4" 2>&1 | Out-String)
                    Write-Log "  Telegram sendVideo: $($resp.Trim())"
                } else {
                    $resp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$tgToken/sendMessage" `
                        --form-string "chat_id=$tgChatId" --form-string "text=$cap`nSaved locally: $finalMp4" 2>&1 | Out-String)
                    Write-Log "  Telegram sendMessage: $($resp.Trim())"
                }
                if ($txtPath -and (Test-Path $txtPath)) {
                    & curl.exe -sS -X POST "https://api.telegram.org/bot$tgToken/sendDocument" --form-string "chat_id=$tgChatId" -F "document=@$txtPath" | Out-Null
                }
            }
        }
    }

    $elapsedMin = [Math]::Round(((Get-Date) - $tStart).TotalMinutes, 1)
    $histLine = "{0}`t日報實驗({1})`t完成({2}分/{3}MB)`t{4}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, $elapsedMin, $sizeMb, $finalMp4
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8
    Write-Log "[STEP 4/4] SLOT $SlotName COMPLETED in ${elapsedMin} min ($sizeMb MB) -> $finalMp4"
}
catch {
    Write-Log "[ERROR] Slot $SlotName failed: $_"
    $histLine = "{0}`t日報實驗({1})`t失敗`t{2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, ($_ -replace "[\r\n\t]+", " ")
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8
    throw
}
