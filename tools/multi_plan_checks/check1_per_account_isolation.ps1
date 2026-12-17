# Owner check 1 of 3 for multiple plans per user: the plan isolation tests with real per-account workers.
# Elevated and machine-changing (throwaway rpwtest_ accounts and C:\rpwtest_* folders, removed afterwards).
# Run from an ELEVATED Windows PowerShell; run guide: documentation/OPERATIONS_RUNBOOK.md, section 5.3:
#   powershell -ExecutionPolicy Bypass -File "<this folder>\check1_per_account_isolation.ps1" -InstallDir C:\rp-multiplan-test\app
# Prints PASS/FAIL per item and an overall verdict; exit code 0 only when everything passed.
param(
    [string]$InstallDir = "C:\rp-multiplan-test\app",
    [string]$WorkDir = ""  # set by run_all.ps1 so the three checks share one throwaway test venv
)
$ErrorActionPreference = "Stop"
. (Join-Path $PSScriptRoot "common.ps1")

$expect = [ordered]@{
    "test_alice_never_sees_bobs_plan_in_her_list_or_anywhere"          = "User A's plan list never shows user B's plan name or id"
    "test_alice_cannot_act_on_bobs_plan_id"                            = "User A cannot switch to, rename, duplicate or delete user B's plan by its id"
    "test_alice_cannot_download_bobs_plan_by_id"                       = "User A cannot download user B's plan by its id (her own download still works)"
    "test_crafted_ids_are_refused_the_same_way_and_touch_no_disk"      = "Crafted plan ids (../x, CON, NUL, B's demo, long, unicode) are refused and change no file"
    "test_hostile_names_never_become_paths"                            = "Hostile plan names never become file paths; every new plan is plans\<32 hex>.rpx"
    "test_uploading_with_bobs_file_or_plan_name_cannot_overwrite_him"  = "An upload named after user B's file or plan cannot overwrite B"
    "test_alices_delete_leaves_bobs_files_byte_identical"              = "User A's delete leaves user B's files byte-identical"
}
$result = @(Invoke-OwnerCheck -Name "check1" -Title "Check 1 of 3: per-account isolation of multiple plans (real worker accounts behind the gateway)" `
    -InstallDir $InstallDir -WorkDir $WorkDir -Expect $expect -Targets @("tests/test_multi_plan_isolation_integration.py"))
if ([bool]$result[-1]) { exit 0 } else { exit 1 }
