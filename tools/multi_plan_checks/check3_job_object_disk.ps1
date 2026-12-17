# Owner check 3 of 3 for multiple plans per user: how a worker's Job Object behaves with disk writes.
# Elevated and machine-changing (throwaway rpwtest_ accounts and C:\rpwtest_* folders, removed afterwards). It writes
# about 400 MB of throwaway data under C:\rpwtest_*, deleted again; keep at least 2 GB free on C:.
# Run from an ELEVATED Windows PowerShell; run guide: documentation/OPERATIONS_RUNBOOK.md, section 5.3:
#   powershell -ExecutionPolicy Bypass -File "<this folder>\check3_job_object_disk.ps1" -InstallDir C:\rp-multiplan-test\app
# Prints PASS/FAIL per item and an overall verdict; exit code 0 only when everything passed.
param(
    [string]$InstallDir = "C:\rp-multiplan-test\app",
    [string]$WorkDir = ""  # set by run_all.ps1 so the three checks share one throwaway test venv
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

$expect = [ordered]@{
    "test_a_worker_inside_its_job_writes_well_past_its_memory_cap_to_disk"                      = "A worker writes 3x its job's memory cap to disk without being stopped (the job does not cap disk; the file cache is not charged to it)"
    "test_closing_the_job_mid_transaction_kills_the_worker_and_keeps_the_plan_file_consistent" = "Closing the job mid-write kills the worker at once, frees its files, and the plan file keeps only committed data"
    "test_the_disk_quota_holds_for_a_per_account_worker_inside_its_job"                         = "The per-user disk quota reaches the per-account worker, sees all its files, and refuses create, duplicate and upload when full"
}
$free = (Get-PSDrive -Name C).Free
if ($free -lt 2GB) { throw ("Only {0:N1} GB free on C:. This check writes about 400 MB; free at least 2 GB first." -f ($free / 1GB)) }
$result = @(Invoke-OwnerCheck -Name "check3" -Title "Check 3 of 3: Job Object disk behaviour of a worker" `
    -InstallDir $InstallDir -WorkDir $WorkDir -Expect $expect -Targets @(
        "tests/test_multi_plan_job_disk_elevated_integration.py",
        "tests/test_multi_plan_quota_per_account_integration.py::test_the_disk_quota_holds_for_a_per_account_worker_inside_its_job"))
if ([bool]$result[-1]) { exit 0 } else { exit 1 }
