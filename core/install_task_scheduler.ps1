param(
    [switch]$WithTelegram,
    [switch]$SkipDailyOnMatchday,
    [string]$DailyFetchTime = "15:30",
    [string]$DailyBuildTime = "16:00",
    [string]$DailyUploadTime = "18:00",
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$CoreDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $CoreDir
$PythonExe = "G:\ComfyUI\python_embeded\python.exe"
$WatcherPy = Join-Path $CoreDir "chelsea_auto_watcher.py"
$YoutubePy = Join-Path $CoreDir "youtube_uploader.py"

$AllTasks = @(
    "ChelseaAutoESPNPoll",
    "ChelseaAutoInbox",
    "ChelseaAutoDailyReport",
    "ChelseaDaily_1_Fetch",
    "ChelseaDaily_2_Build",
    "ChelseaDaily_3_UploadYT"
)

if ($Uninstall) {
    foreach ($tn in $AllTasks) {
        Unregister-ScheduledTask -TaskName $tn -Confirm:$false -ErrorAction SilentlyContinue
    }
    Write-Host "已移除所有 CFCGAMESETBOT Windows 自動排程。" -ForegroundColor Yellow
    exit 0
}

$tgFlag = if ($WithTelegram) { " --telegram" } else { "" }
$skipFlag = if ($SkipDailyOnMatchday) { " --skip-matchday" } else { "" }
$settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -StartWhenAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Hours 4)

# 1) Matchday ESPN Poll (every 30 min)
$aPoll = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode poll-espn --once$tgFlag" -WorkingDirectory $ProjectRoot
$tPoll = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 30) -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "ChelseaAutoESPNPoll" -Action $aPoll -Trigger $tPoll -Settings $settings -Force | Out-Null

# 2) Inbox Watcher (data\match_reports\inbox\)
$aInbox = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode watch-inbox$tgFlag" -WorkingDirectory $ProjectRoot
$tInbox = New-ScheduledTaskTrigger -AtLogOn
Register-ScheduledTask -TaskName "ChelseaAutoInbox" -Action $aInbox -Trigger $tInbox -Settings $settings -Force | Out-Null

# 3) Daily 3-Stage Sports News Schedule (Fetch -> Build-Only -> Upload daily QA_PASS)
$aD1 = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode daily-report --once --dry-run$skipFlag" -WorkingDirectory $ProjectRoot
Register-ScheduledTask -TaskName "ChelseaDaily_1_Fetch" -Action $aD1 -Trigger (New-ScheduledTaskTrigger -Daily -At $DailyFetchTime) -Settings $settings -Force | Out-Null

$aD2 = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode daily-report --once --build-only$tgFlag$skipFlag" -WorkingDirectory $ProjectRoot
Register-ScheduledTask -TaskName "ChelseaDaily_2_Build" -Action $aD2 -Trigger (New-ScheduledTaskTrigger -Daily -At $DailyBuildTime) -Settings $settings -Force | Out-Null

$aD3 = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$YoutubePy`" --upload-latest --job-type daily --non-interactive" -WorkingDirectory $ProjectRoot
Register-ScheduledTask -TaskName "ChelseaDaily_3_UploadYT" -Action $aD3 -Trigger (New-ScheduledTaskTrigger -Daily -At $DailyUploadTime) -Settings $settings -Force | Out-Null

Write-Host "已統一註冊 CFCGAMESETBOT 排程（ESPN 30分輪詢 + data\match_reports\inbox 監控 + 每日三段 $DailyFetchTime/$DailyBuildTime/$DailyUploadTime）。" -ForegroundColor Green
