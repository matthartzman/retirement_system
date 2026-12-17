# Makes (or removes) a separate installed copy of a branch for the multiple-plans owner checks, so they never touch
# the live server: no service stop, no change to Server\app, Server\data or Server\state.
# It automates steps 2 and 3 of the runbook's "Part A" (documentation/OPERATIONS_RUNBOOK.md, section 5.2):
#   1. exports the git ref into the target with tools\export_main_to_install.ps1 (tracked files only);
#   2. builds the copy's own runtime venv on the SAME base Python as the live runtime (installed for all users, so
#      the throwaway worker accounts can run it) and installs requirements + requirements-gateway;
#   3. locks the copy like the real install (read and run for every account, write for SYSTEM and Administrators).
# Run from an ELEVATED Windows PowerShell in your checkout, after `git fetch origin`:
#   powershell -ExecutionPolicy Bypass -File tools\multi_plan_checks\prepare_test_copy.ps1 -Ref origin/<branch>
#   powershell -ExecutionPolicy Bypass -File tools\multi_plan_checks\prepare_test_copy.ps1 -Remove   (afterwards)
param(
    [string]$Ref = "origin/main",
    [string]$Target = "C:\rp-multiplan-test\app",
    [string]$LiveInstall = "C:\Projects\Retirement Planning\Server\app",
    [switch]$Remove
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")
Assert-Elevated

$full = [IO.Path]::GetFullPath($Target).TrimEnd("\")
$live = [IO.Path]::GetFullPath($LiveInstall).TrimEnd("\")
$liveRoot = Split-Path -Parent $live
if ($full -eq $live -or $full.StartsWith($liveRoot + "\", [StringComparison]::OrdinalIgnoreCase) -or
    $full -eq $liveRoot -or $full.Length -lt 8) {
    throw "Refusing to use ${full}: it is (or is inside) the live server folder $liveRoot."
}

if ($Remove) {
    if (-not (Test-Path -LiteralPath $full)) { Write-Host "Nothing to remove: $full does not exist."; exit 0 }
    if (-not (Test-Path -LiteralPath (Join-Path $full "EXPORTED_FROM.txt"))) {
        throw "$full has no EXPORTED_FROM.txt, so it was not made by this script; remove it yourself if you are sure."
    }
    Remove-Item -LiteralPath $full -Recurse -Force
    $parent = Split-Path -Parent $full
    if ((Split-Path -Leaf $parent) -eq "rp-multiplan-test" -and -not @(Get-ChildItem -LiteralPath $parent -Force).Count) {
        Remove-Item -LiteralPath $parent -Force
    }
    Write-Host "Removed $full."
    exit 0
}

$cfg = Join-Path $live "runtime\pyvenv.cfg"
if (-not (Test-Path -LiteralPath $cfg)) { throw "No ${cfg}: cannot tell which base Python the live runtime uses." }
$base = $null
foreach ($line in Get-Content -LiteralPath $cfg) {
    if ($line -match "^\s*executable\s*=\s*(.+)$") { $base = $Matches[1].Trim() }
}
if (-not $base) {
    foreach ($line in Get-Content -LiteralPath $cfg) {
        if ($line -match "^\s*home\s*=\s*(.+)$") { $base = Join-Path $Matches[1].Trim() "python.exe" }
    }
}
if (-not $base -or -not (Test-Path -LiteralPath $base)) { throw "The live runtime's base Python ($base) was not found." }
if ($base -like "*\AppData\*") {
    throw "The base Python $base is installed for one account only; worker accounts cannot run it. Install Python for all users."
}

New-Item -ItemType Directory -Path $full -Force | Out-Null
Write-Host "Exporting $Ref into $full ..."
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "..\export_main_to_install.ps1") -Ref $Ref -InstallDir $full -Force
if ($LASTEXITCODE -ne 0) { throw "The export failed." }

$py = Join-Path $full "runtime\Scripts\python.exe"
$ErrorActionPreference = "Continue"  # pip warnings on stderr must not stop Windows PowerShell 5.1
if (-not (Test-Path -LiteralPath $py)) {
    Write-Host "Creating the copy's runtime from $base ..."
    & $base -m venv (Join-Path $full "runtime")
    if ($LASTEXITCODE -ne 0) { throw "Creating the runtime venv failed." }
}
Write-Host "Installing requirements (a few minutes) ..."
& $py -m pip install --disable-pip-version-check -q -r (Join-Path $full "requirements.txt") -r (Join-Path $full "requirements-gateway.txt")
if ($LASTEXITCODE -ne 0) { throw "pip install failed." }
Write-Host "Locking the copy like the real install ..."
Push-Location -LiteralPath $full
try {
    & $py -B -c "import sys; from pathlib import Path; from src.gateway import acl; acl.lock_install_readonly(Path(sys.argv[1]), gateway_sid='S-1-5-18')" $full
    if ($LASTEXITCODE -ne 0) { throw "Locking the copy failed." }
} finally { Pop-Location }
$ErrorActionPreference = "Stop"

foreach ($f in @("tests\test_multi_plan_junction_elevated_integration.py", "tests\test_multi_plan_job_disk_elevated_integration.py",
                 "tests\test_multi_plan_quota_per_account_integration.py", "tests\test_multi_plan_isolation_integration.py")) {
    if (-not (Test-Path -LiteralPath (Join-Path $full $f))) { throw "$f is missing from the copy: is $Ref a branch that has these checks?" }
}
Write-Host ""
Write-Host "Test copy ready: $full ($((Get-Content -LiteralPath (Join-Path $full 'EXPORTED_FROM.txt') -Raw).Trim()))" -ForegroundColor Green
Write-Host "Next: powershell -ExecutionPolicy Bypass -File `"$PSScriptRoot\run_all.ps1`" -InstallDir $full"
