<#
.SYNOPSIS
  Register/unregister the Task Scheduler entry that keeps the Financial Insight
  server running whenever the owner is logged on to Windows.

.DESCRIPTION
  Starts financial_trends_reporter\main.py hidden (pythonw, --no-open) at logon,
  restarts it if it exits, and has no run-time limit. After an unattended reboot
  the server (and the Tailscale Funnel link) is down until the owner logs on.
  Stop it at the PC with stop_trends_server.ps1, never from a web page.

.EXAMPLE
  .\register_trends_server_task.ps1 -Action Register
#>
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("Register", "Unregister")]
    [string]$Action
)

$ErrorActionPreference = "Stop"
$TaskName = "FinancialTrendsReporter_Server"
$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$AppRoot = Join-Path $RepoRoot "financial_trends_reporter"

if ($Action -eq "Unregister") {
    Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Removed scheduled task '$TaskName'."
    exit 0
}

$PythonCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (-not $PythonCmd) { $PythonCmd = Get-Command python.exe -ErrorAction SilentlyContinue }
if (-not $PythonCmd) { throw "Neither pythonw.exe nor python.exe was found on PATH." }
$Arguments = "`"$(Join-Path $AppRoot 'main.py')`" --no-open"

Write-Host "Registering '$TaskName' to run at logon for $env:USERNAME :"
Write-Host "  $($PythonCmd.Source) $Arguments"

$taskAction = New-ScheduledTaskAction -Execute $PythonCmd.Source -Argument $Arguments -WorkingDirectory $RepoRoot
$taskTrigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
# -Priority 4 = Normal. Without it Task Scheduler runs the task at priority 7 (BelowNormal), and the server
# is starved (Current Snapshot / Trends / Projections time out) whenever anything else is using the CPU.
$settings = New-ScheduledTaskSettingsSet -Priority 4 -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $TaskName -Action $taskAction -Trigger $taskTrigger -Settings $settings -Force | Out-Null
Write-Host "Done. Start it now with: Start-ScheduledTask -TaskName $TaskName"
