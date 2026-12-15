param(
    [Parameter(Mandatory = $true)]
    [string]$SlotName,
    [int]$MaxDynamicShots = 2,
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
    $modeLabel = if ($DemoMode) { "DEMO (<48MB Telegram Video)" } else { "FULL (10-Min Whiteboard Stickman)" }
    Write-Log "================================================================="
    Write-Log "  CFCGAMESETBOT Daily Auto Experiment [$SlotName] | $modeLabel"
    Write-Log "  Started: $($tStart.ToString('yyyy-MM-dd HH:mm:ss'))"
    Write-Log "================================================================="

    # 1. Fetch UK Tier-1 Media + Social Journalists & Build 10-Min Whiteboard Stickman Storyboard
    Write-Log "[STEP 1/4] Running build_daily_report.py --slot $SlotName ..."
    $out = & $PythonExe (Join-Path $CoreDir "build_daily_report.py") --slot $SlotName 2>&1
    $out | ForEach-Object { Write-Log "$_" }
    if ($LASTEXITCODE -ne 0) { throw "build_daily_report.py failed (exit $LASTEXITCODE)" }

    $txtLine = ($out | Select-String -Pattern '^\[DAILY\] Report TXT:\s*(.+)$' | Select-Object -First 1)
    $sbLine  = ($out | Select-String -Pattern '^\[DAILY\] Storyboard:\s*(.+)$' | Select-Object -First 1)
    if (-not $sbLine) { throw "Could not locate storyboard path from build_daily_report output." }

    $txtPath = if ($txtLine) { $txtLine.Matches[0].Groups[1].Value.Trim() } else { "" }
    $sbPath  = $sbLine.Matches[0].Groups[1].Value.Trim()
    Write-Log "  TXT       : $txtPath"
    Write-Log "  Storyboard: $sbPath"

    # 2. Run MiniMax Hybrid Pipeline (in-process call avoids PS 5.1 nested transcript bug!)
    $dynShots = if ($DemoMode) { 0 } else { $MaxDynamicShots }
    Write-Log "[STEP 2/4] Running run_chelsea_minimax.ps1 (MaxDynamicShots=$dynShots, 1024x576/4steps) ..."
    $runParams = @{
        Storyboard      = $sbPath
        MaxDynamicShots = $dynShots
        JobType         = "daily"
    }
    if ($txtPath) { $runParams["ReportTxt"] = $txtPath }
    if ($SendTelegram -and -not $DemoMode) { $runParams["SendTelegram"] = $true }

    & (Join-Path $CoreDir "run_chelsea_minimax.ps1") @runParams
    if ($LASTEXITCODE -ne 0) { throw "run_chelsea_minimax.ps1 failed (exit $LASTEXITCODE)" }

    $sbObj = Get-Content -LiteralPath $sbPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $finalMp4 = Join-Path $ProjectRoot ("output\{0}_MiniMax_EN_UK.mp4" -f $sbObj.meta.slug)
    if (-not (Test-Path $finalMp4)) { throw "Expected MP4 not found: $finalMp4" }

    # 3. If DemoMode: transcode a guaranteed <45MB Telegram-direct MP4 and push via Telegram sendVideo!
    $deliverMp4 = $finalMp4
    if ($DemoMode) {
        $demoMp4 = Join-Path $ProjectRoot ("output\{0}_DEMO_TG_Under50MB.mp4" -f $sbObj.meta.slug)
        Write-Log "[STEP 3/4] Transcoding Telegram-ready Demo (<45MB): $demoMp4 ..."
        # 854x480 @ 420k video + 96k audio => ~516 kbps => ~38.7 MB for 10 min (safely <50MB!)
        & $Ffmpeg -y -hide_banner -loglevel error -i $finalMp4 `
            -vf "scale=854:480:force_original_aspect_ratio=decrease,pad=854:480:(ow-iw)/2:(oh-ih)/2" `
            -c:v libx264 -preset fast -b:v 420k -maxrate 480k -bufsize 960k -pix_fmt yuv420p `
            -c:a aac -b:a 96k -movflags +faststart $demoMp4
        if ($LASTEXITCODE -ne 0) { throw "Demo MP4 transcode failed" }
        $demoMb = [Math]::Round((Get-Item -LiteralPath $demoMp4).Length / 1MB, 2)
        Write-Log "  Demo MP4 ready: $demoMp4 ($demoMb MB)"
        $deliverMp4 = $demoMp4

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
                    $cap = "Chelsea Daily Demo ($SlotName) | ${demoMb}MB (<50MB Telegram Direct)"
                    $resp = (& curl.exe -sS -X POST "https://api.telegram.org/bot$tgToken/sendVideo" `
                        --form-string "chat_id=$tgChatId" --form-string "caption=$cap" `
                        -F "supports_streaming=true" -F "video=@$demoMp4" 2>&1 | Out-String)
                    Write-Log "  Telegram Demo sendVideo response: $($resp.Trim())"
                    if ($txtPath -and (Test-Path $txtPath)) {
                        & curl.exe -sS -X POST "https://api.telegram.org/bot$tgToken/sendDocument" --form-string "chat_id=$tgChatId" -F "document=@$txtPath" | Out-Null
                    }
                }
            }
        }
    }

    # 4. Record in history.tsv (UTF-8)
    $elapsedMin = [Math]::Round(((Get-Date) - $tStart).TotalMinutes, 1)
    $histLine = "{0}`t12/15日報實驗({1})`t完成({2}分)`t{3}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, $elapsedMin, $deliverMp4
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8
    Write-Log "[STEP 4/4] SLOT $SlotName COMPLETED in ${elapsedMin} min -> $deliverMp4"
}
catch {
    Write-Log "[ERROR] Slot $SlotName failed: $_"
    $histLine = "{0}`t12/15日報實驗({1})`t失敗`t{2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, ($_ -replace "[\r\n\t]+", " ")
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8
    throw
}
