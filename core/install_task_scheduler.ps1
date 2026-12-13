<#
One-click installer for Windows Task Scheduler:
  1) ChelseaAutoESPNPoll : Runs every 30 minutes to detect newly finished Chelsea matches,
                           generate .txt + storyboard.json, and trigger ComfyUI MiniMax.
  2) ChelseaAutoInbox    : Runs at user logon to continuously watch G:\ComfyUI\match_reports\inbox\*.txt
                           and trigger ComfyUI MiniMax whenever you drop a text file in.
#>
param(
    [switch]$WithTelegram,
    [switch]$Uninstall
)

$ErrorActionPreference = "Stop"
$CoreDir = $PSScriptRoot
$ProjectRoot = Split-Path -Parent $CoreDir
$PythonExe = "G:\ComfyUI\python_embeded\python.exe"
$WatcherPy = Join-Path $CoreDir "chelsea_auto_watcher.py"
$TgFlag = if ($WithTelegram) { "--telegram" } else { "" }

if ($Uninstall) {
    Unregister-ScheduledTask -TaskName "ChelseaAutoESPNPoll" -Confirm:$false -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName "ChelseaAutoInbox" -Confirm:$false -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName "ChelseaAutoDailyReport" -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed ChelseaAutoESPNPoll, ChelseaAutoInbox, and ChelseaAutoDailyReport scheduled tasks." -ForegroundColor Yellow
    exit 0
}

# 1) Every 30 min ESPN post-match auto-detector
$actEspn = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode poll-espn --once $TgFlag" -WorkingDirectory $ProjectRoot
$trigEspn = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 30)
$setEspn = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "ChelseaAutoESPNPoll" -Action $actEspn -Trigger $trigEspn -Settings $setEspn -Force | Out-Null

# 2) Logon folder watcher for data\match_reports\inbox\*.txt
$actInbox = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode watch-inbox $TgFlag" -WorkingDirectory $ProjectRoot
$trigInbox = New-ScheduledTaskTrigger -AtLogOn
$setInbox = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Days 365)
Register-ScheduledTask -TaskName "ChelseaAutoInbox" -Action $actInbox -Trigger $trigInbox -Settings $setInbox -Force | Out-Null

# 3) Daily 08:00 AM Chelsea UK Tier-1 Media + Social Daily Report (auto-skips on Chelsea matchdays!)
$actDaily = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$WatcherPy`" --mode daily-report --once --skip-matchday $TgFlag" -WorkingDirectory $ProjectRoot
$trigDaily = New-ScheduledTaskTrigger -Daily -At "08:00"
$setDaily = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4)
Register-ScheduledTask -TaskName "ChelseaAutoDailyReport" -Action $actDaily -Trigger $trigDaily -Settings $setDaily -Force | Out-Null

Write-Host "Registered all 3 Windows Scheduled Tasks:" -ForegroundColor Green
Write-Host "  1) ChelseaAutoESPNPoll    (every 30 min -> auto-detect Chelsea FT & build MiniMax video)" -ForegroundColor Cyan
Write-Host "  2) ChelseaAutoInbox       (watches G:\CFCGAMESETBOT\match_reports\inbox\*.txt)" -ForegroundColor Cyan
Write-Host "  3) ChelseaAutoDailyReport (daily 08:00 -> UK/EU media + Reddit/X daily report & MiniMax video)" -ForegroundColor Cyan
