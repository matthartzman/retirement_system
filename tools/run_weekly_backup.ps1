<#
.SYNOPSIS
    One weekly encrypted data backup with verification. Run by the scheduled task that
    tools/register_weekly_backup_task.ps1 registers; it can also be run by hand to test the setup.

.DESCRIPTION
    1. Reads the backup passphrase from a file protected with Windows DPAPI for the current user
       (written by the registration script, outside the repository). Only this Windows account can read it.
    2. Runs tools/backup_to_onedrive.py --include-data --fail-on-unreadable, passing the passphrase on
       standard input (never on a command line), plus each -Also path.
    3. Reads the new archive back from the backup folder with --verify.
    4. Appends one result line per step to the log (no passphrase, no file contents) and exits non-zero on any
       failure, so Task Scheduler's "Last Run Result" shows it.

    Exit codes: 0 backup written and verified; 1 backup failed; 3 some files could not be read (archive kept);
    4 the new archive failed verification; 5 setup problem (passphrase file, Python).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory)] [string] $PassphraseFile,
    [Parameter(Mandatory)] [string] $Python,
    [string[]] $Also = @(),      # several paths may also arrive as one "a|b" string (a task's -File call)
    [string] $Destination = "",
    [string] $Source = "",       # default: this repository; a drill points it at a copy
    [string] $LogFile = (Join-Path $env:LOCALAPPDATA "RetirementPlanner\weekly_backup.log")
)
$ErrorActionPreference = "Stop"
$repo = Split-Path -Parent $PSScriptRoot
$tool = Join-Path $repo "tools\backup_to_onedrive.py"

function Write-Log([string] $Message) {
    $dir = Split-Path -Parent $LogFile
    if (-not (Test-Path $dir)) { New-Item -ItemType Directory -Force $dir | Out-Null }
    Add-Content -Path $LogFile -Value ("{0:yyyy-MM-dd HH:mm:ss}  {1}" -f (Get-Date), $Message) -Encoding utf8
}

try {
    if (-not (Test-Path $PassphraseFile)) { throw "passphrase file not found: $PassphraseFile" }
    if (-not (Test-Path $Python)) { throw "Python not found: $Python" }
    $secure = Get-Content -Raw $PassphraseFile | ConvertTo-SecureString
} catch {
    Write-Log "SETUP FAILED: $($_.Exception.Message)"
    exit 5
}

$bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure)
try {
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    $OutputEncoding = [Text.UTF8Encoding]::new($false)  # non-ASCII passphrases reach Python intact

    $backupArgs = @($tool, "--include-data", "--passphrase-stdin", "--fail-on-unreadable")
    foreach ($p in ($Also | ForEach-Object { $_ -split '\|' } | Where-Object { $_ })) { $backupArgs += @("--also", $p) }
    if ($Destination) { $backupArgs += @("--dest", $Destination) }
    if ($Source) { $backupArgs += @("--source", $Source) }
    $out = $plain | & $Python @backupArgs 2>&1
    $rc = $LASTEXITCODE
    $text = ($out | ForEach-Object { "$_" }) -join "`n"
    $archive = ([regex]::Match($text, "(?m)^\s+-> (.+\.zip\.enc)\s*$")).Groups[1].Value
    $summary = ([regex]::Match($text, "(?m)^Backup complete: .*$")).Value
    if ($rc -ne 0 -and $rc -ne 3) {
        Write-Log "BACKUP FAILED (exit $rc): $(($text -split "`n" | Select-Object -Last 3) -join ' | ')"
        exit 1
    }
    if (-not $archive -or -not (Test-Path $archive)) {
        Write-Log "BACKUP FAILED: no archive path in the tool's output"
        exit 1
    }

    $vout = $plain | & $Python $tool "--verify" $archive "--passphrase-stdin" 2>&1
    if ($LASTEXITCODE -ne 0) {
        Write-Log "VERIFY FAILED for $archive : $(($vout | ForEach-Object { "$_" }) -join ' | ')"
        exit 4
    }
    if ($rc -eq 3) {
        Write-Log "PARTIAL: $archive verified, but some files could not be read. $summary"
        exit 3
    }
    Write-Log "OK: $archive verified. $summary"
    exit 0
} finally {
    [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    Remove-Variable plain -ErrorAction SilentlyContinue
}
