<#
.SYNOPSIS
  Opt-in Windows Task Scheduler helper to run a weekly read-only 5S Sustain Audit.
  NEVER deletes or moves files — only runs `audit` and writes _5S_System/SHINE_REPORT.md + audit_history.json.
.EXAMPLE
  .\windows-task-scheduler.ps1 -TargetFolder "C:\Users\You\Documents\Work" -EngineScript "C:\Users\You\.gemini\config\skills\5s-folder-organizer\scripts\five_s_engine.py"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$TargetFolder,

    [Parameter(Mandatory = $true)]
    [string]$EngineScript,

    [string]$TaskName = "5S-Weekly-Sustain-Audit",
    [string]$DayOfWeek = "Friday",
    [string]$Time = "16:00"
)

$PythonExe = (Get-Command python -ErrorAction Stop).Source
$Action = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$EngineScript`" audit `"$TargetFolder`""
$Trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DayOfWeek -At $Time
$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -DontStopIfGoingOnBatteries

Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "Weekly read-only 5S Sustain Audit (Shitsuke)" -Force
Write-Host "Registered weekly 5S audit task '$TaskName' ($DayOfWeek at $Time) for $TargetFolder"
