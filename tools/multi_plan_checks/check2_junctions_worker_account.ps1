# Owner check 2 of 3 for multiple plans per user: directory junctions planted by a dedicated worker account.
# Elevated and machine-changing (throwaway rpwtest_ accounts and C:\rpwtest_* folders, removed afterwards).
# Run from an ELEVATED Windows PowerShell; run guide: documentation/OPERATIONS_RUNBOOK.md, section 5.3:
#   powershell -ExecutionPolicy Bypass -File "<this folder>\check2_junctions_worker_account.ps1" -InstallDir C:\rp-multiplan-test\app
# Prints PASS/FAIL per item and an overall verdict; exit code 0 only when everything passed.
param(
    [string]$InstallDir = "C:\rp-multiplan-test\app",
    [string]$WorkDir = ""  # set by run_all.ps1 so the three checks share one throwaway test venv
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

$expect = [ordered]@{
    "test_the_worker_can_plant_a_junction_but_cannot_read_or_list_through_it"       = "A worker account that plants a junction to another user's folder cannot read or list anything through it"
    "test_the_gateway_backup_skips_a_plan_registered_through_the_workers_junction"   = "The gateway backup skips (and reports) a plan registered through the worker's junction"
    "test_deleting_the_user_removes_the_link_but_never_the_other_users_files"        = "Deleting that user removes the junction, never the other user's files behind it"
    "test_junctions_neither_inflate_nor_hang_the_workers_quota_walk"                 = "A junction to another user, or a loop back into the user's own folder, neither inflates nor hangs the disk-quota count"
}
$result = @(Invoke-OwnerCheck -Name "check2" -Title "Check 2 of 3: Windows junctions under a dedicated worker account" `
    -InstallDir $InstallDir -WorkDir $WorkDir -Expect $expect -Targets @(
        "tests/test_multi_plan_junction_elevated_integration.py",
        "tests/test_multi_plan_quota_per_account_integration.py::test_junctions_neither_inflate_nor_hang_the_workers_quota_walk"))
if ([bool]$result[-1]) { exit 0 } else { exit 1 }
