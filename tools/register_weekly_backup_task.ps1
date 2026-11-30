<#
.SYNOPSIS
    OWNER STEP: register a weekly, encrypted, verified household-data backup as a Windows scheduled task.

.DESCRIPTION
    Run once by the owner, in their own (non-elevated) PowerShell, from the repository:

        powershell -ExecutionPolicy Bypass -File tools\register_weekly_backup_task.ps1 -Also C:\path\to\active.rpx

    It asks for the backup passphrase twice (at least 12 characters). The passphrase is stored ONLY as a
    Windows-DPAPI blob for the current user at %LOCALAPPDATA%\RetirementPlanner\weekly_backup_passphrase.dpapi
    (outside the repository; only this Windows account can decrypt it). Keep a copy of the passphrase itself
    somewhere safe offline: without it the archives cannot be opened.

    The task runs tools\run_weekly_backup.ps1 every week at -At on -DayOfWeek, as the current user, only while that
    user is signed in (DPAPI needs the user's logon); a missed run starts at the next sign-in. Each run writes one
    encrypted .zip.enc with --include-data (plan files, local_state, input, Financial Insight logs, and each -Also
    path) to the backup folder (-Destination, else RP_BACKUP_DIR, else OneDrive\Retirement Planning\Backups), reads
    it back with --verify, and logs to %LOCALAPPDATA%\RetirementPlanner\weekly_backup.log.

    -Also: the active plan when it lives outside the repository folder (the planner's plan switcher shows its path).
    -Unregister removes the task and the stored passphrase. -RunNow starts one run right after registering.
    Documented in documentation/OPERATIONS_RUNBOOK.md section 9 ("Weekly encrypted data backup").
#>
[CmdletBinding(SupportsShouldProcess)]
param(
    [string] $TaskName = "Retirement Planner weekly data backup",
    [ValidateSet("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")]
    [string] $DayOfWeek = "Sunday",
    [string] $At = "03:00",
    [string[]] $Also = @(),
    [string] $Destination = "",
    [string] $Python = "",
    [switch] $RunNow,
    [switch] $Unregister
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$runner = Join-Path $PSScriptRoot "run_weekly_backup.ps1"
$stateDir = Join-Path $env:LOCALAPPDATA "RetirementPlanner"
$pwFile = Join-Path $stateDir "weekly_backup_passphrase.dpapi"

if ($Unregister) {
    if ($PSCmdlet.ShouldProcess($TaskName, "Unregister the scheduled task and delete the stored passphrase")) {
        if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
            Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        }
        if (Test-Path $pwFile) { Remove-Item $pwFile -Force }
        Write-Host "Removed the task '$TaskName' and the stored passphrase."
    }
    exit 0
}

if (-not $Python) { $Python = (Get-Command python -ErrorAction Stop).Source }
$Python = (Resolve-Path $Python).Path
$Also = @($Also | ForEach-Object { $_ -split ',' } | ForEach-Object { $_.Trim() } | Where-Object { $_ })  # -File passes "a,b" as one string
foreach ($p in $Also) { if (-not (Test-Path $p)) { throw "-Also path not found: $p" } }
$Also = @($Also | ForEach-Object { (Resolve-Path $_).Path })
if ($stateDir.StartsWith($repo, [StringComparison]::OrdinalIgnoreCase)) {
    throw "the passphrase must not be stored inside the repository ($stateDir)"
}

$first = Read-Host -AsSecureString "Backup passphrase (at least 12 characters)"
$second = Read-Host -AsSecureString "Repeat it"
$b1 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($first)
$b2 = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($second)
try {
    $p1 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b1)
    $p2 = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($b2)
    if ($p1 -cne $p2) { throw "the passphrases do not match" }
    if ($p1.Length -lt 12) { throw "use a passphrase of at least 12 characters" }
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b1)
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($b2)
    Remove-Variable p1, p2 -ErrorAction SilentlyContinue
}

if (-not $PSCmdlet.ShouldProcess($TaskName, "Store the passphrase (DPAPI, current user) and register a weekly task")) {
    exit 0
}
New-Item -ItemType Directory -Force $stateDir | Out-Null
ConvertFrom-SecureString $first | Set-Content -Path $pwFile -Encoding ascii -NoNewline
& icacls $pwFile /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(R,W)" | Out-Null

$quoted = { param($s) '"' + $s + '"' }
$argList = @("-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", (& $quoted $runner),
             "-PassphraseFile", (& $quoted $pwFile), "-Python", (& $quoted $Python))
if ($Also.Count) { $argList += @("-Also", (& $quoted ($Also -join "|"))) }  # "|" cannot occur in a Windows path
if ($Destination) { $argList += @("-Destination", (& $quoted $Destination)) }

$action = New-ScheduledTaskAction -Execute "powershell.exe" -Argument ($argList -join " ") -WorkingDirectory $repo
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek $DayOfWeek -At $At
$principal = New-ScheduledTaskPrincipal -UserId "$($env:USERDOMAIN)\$($env:USERNAME)" -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Principal $principal `
    -Settings $settings -Description "Weekly encrypted, verified Retirement Planner data backup ($repo)" -Force | Out-Null

Write-Host "Registered '$TaskName': every $DayOfWeek at $At (runs at the next sign-in if missed)."
Write-Host "Passphrase stored for this Windows account only: $pwFile"
Write-Host "Log: $(Join-Path $stateDir 'weekly_backup.log')"
if ($RunNow) {
    Start-ScheduledTask -TaskName $TaskName
    Write-Host "Started one run now; check the log and the task's Last Run Result (0 means written and verified)."
}
