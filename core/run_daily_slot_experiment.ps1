param(
    [Parameter(Mandatory = $true)]
    [string]$SlotName,
    [int]$MaxDynamicShots = 5,
    [switch]$SendTelegram
)

$ErrorActionPreference = "Stop"
$CoreDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $CoreDir
$PythonExe = "G:\ComfyUI\python_embeded\python.exe"
$DailyDir = Join-Path $ProjectRoot "data\daily_reports"
$HistPath = Join-Path $ProjectRoot "data\history.tsv"
$LogFile = Join-Path $DailyDir ("experiment_20261214_{0}.log" -f $SlotName)

New-Item -ItemType Directory -Path $DailyDir -Force | Out-Null
Start-Transcript -Path $LogFile -Force | Out-Null

try {
    $tStart = Get-Date
    Write-Host "================================================================="
    Write-Host "  CFCGAMESETBOT 12/14 Daily News Auto Experiment [$SlotName]"
    Write-Host "  Started: $($tStart.ToString('yyyy-MM-dd HH:mm:ss'))"
    Write-Host "================================================================="

    # 1. Fetch UK Tier-1 Media + Social Journalists & Build 10-Min Sports News Storyboard
    Write-Host "[STEP 1/3] Running build_daily_report.py --slot $SlotName ..."
    $out = & $PythonExe (Join-Path $CoreDir "build_daily_report.py") --slot $SlotName 2>&1
    $out | ForEach-Object { Write-Host $_ }
    if ($LASTEXITCODE -ne 0) { throw "build_daily_report.py failed (exit $LASTEXITCODE)" }

    $txtLine = ($out | Select-String -Pattern '^\[DAILY\] Report TXT:\s*(.+)$' | Select-Object -First 1)
    $sbLine  = ($out | Select-String -Pattern '^\[DAILY\] Storyboard:\s*(.+)$' | Select-Object -First 1)
    if (-not $sbLine) { throw "Could not locate storyboard path from build_daily_report output." }

    $txtPath = if ($txtLine) { $txtLine.Matches[0].Groups[1].Value.Trim() } else { "" }
    $sbPath  = $sbLine.Matches[0].Groups[1].Value.Trim()
    Write-Host "  TXT       : $txtPath"
    Write-Host "  Storyboard: $sbPath"

    # 2. Run MiniMax Hybrid Pipeline (includes Phase 0 AI Agent Proofreader + 5 Dynamic / 2 Static + BGM + Final 10-Min MP4)
    Write-Host "[STEP 2/3] Running run_chelsea_minimax.ps1 (MaxDynamicShots=$MaxDynamicShots, <=120 min) ..."
    $runArgs = @(
        "-ExecutionPolicy", "Bypass",
        "-File", (Join-Path $CoreDir "run_chelsea_minimax.ps1"),
        "-Storyboard", $sbPath,
        "-MaxDynamicShots", "$MaxDynamicShots"
    )
    if ($txtPath) { $runArgs += @("-ReportTxt", $txtPath) }
    if ($SendTelegram) { $runArgs += "-SendTelegram" }

    & powershell.exe @runArgs
    if ($LASTEXITCODE -ne 0) { throw "run_chelsea_minimax.ps1 failed (exit $LASTEXITCODE)" }

    # 3. Record in history.tsv
    $sbObj = Get-Content -LiteralPath $sbPath -Raw -Encoding UTF8 | ConvertFrom-Json
    $finalMp4 = Join-Path $ProjectRoot ("output\{0}_MiniMax_EN_UK.mp4" -f $sbObj.meta.slug)
    $elapsedMin = [Math]::Round(((Get-Date) - $tStart).TotalMinutes, 1)
    $histLine = "{0}`t12/14日報實驗({1})`t完成({2}分)`t{3}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, $elapsedMin, $finalMp4
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8

    Write-Host "[STEP 3/3] EXPERIMENT SLOT $SlotName COMPLETED in ${elapsedMin} min!"
    Write-Host "  Final MP4: $finalMp4"
}
catch {
    Write-Host "[ERROR] Slot $SlotName failed: $_" -ForegroundColor Red
    $histLine = "{0}`t12/14日報實驗({1})`t失敗`t{2}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $SlotName, ($_ -replace "[\r\n\t]+", " ")
    Add-Content -Path $HistPath -Value $histLine -Encoding UTF8
    throw
}
finally {
    Stop-Transcript | Out-Null
}
