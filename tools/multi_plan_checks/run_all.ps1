# Runs the three owner checks for multiple plans per user one after the other, sharing one throwaway test venv.
# Elevated and machine-changing; run guide: documentation/OPERATIONS_RUNBOOK.md, section 5.3. Takes roughly 20 to 40 minutes.
#   powershell -ExecutionPolicy Bypass -File "<this folder>\run_all.ps1" -InstallDir C:\rp-multiplan-test\app
# Exit code 0 only when all three checks passed.
param([string]$InstallDir = "C:\rp-multiplan-test\app")
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")
Assert-Elevated

$work = New-PrivateWorkDir
$verdicts = [ordered]@{}
try {
    foreach ($check in @("check1_per_account_isolation", "check2_junctions_worker_account", "check3_job_object_disk")) {
        Write-Host ""
        Write-Host "===== $check =====" -ForegroundColor Cyan
        try {
            & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "$check.ps1") -InstallDir $InstallDir -WorkDir $work
            $verdicts[$check] = ($LASTEXITCODE -eq 0)
        } catch {
            Write-Host "$check could not run: $($_.Exception.Message)" -ForegroundColor Red
            $verdicts[$check] = $false
        }
    }
} finally {
    Remove-WorkDir $work
}
Write-Host ""
Write-Host "===== Summary =====" -ForegroundColor Cyan
foreach ($k in $verdicts.Keys) {
    if ($verdicts[$k]) { Write-Host "PASS  $k" -ForegroundColor Green } else { Write-Host "FAIL  $k" -ForegroundColor Red }
}
Write-Host "Reports: $(Join-Path $env:PUBLIC 'rpw_multiplan_checks')"
if (@($verdicts.Values | Where-Object { -not $_ }).Count) { exit 1 } else { exit 0 }
