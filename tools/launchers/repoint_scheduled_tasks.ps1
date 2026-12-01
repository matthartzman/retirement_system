<#
.SYNOPSIS
  After the workspace folder is renamed, re-point Windows scheduled tasks and Claude
  scheduled-job prompts from the old folder path to the new one.
.DESCRIPTION
  Dry run by default: prints every task and Claude job that mentions -Old, with the new
  paths and whether they exist. Nothing changes unless -Apply is passed.

  Windows tasks: each action's program, arguments and working directory have -Old
  replaced by -New. A task Windows will not let this account change is reported, not
  forced: one registered from an admin prompt needs an elevated PowerShell, and one that
  runs whether or not you are signed in needs your password. For those, re-run the
  task's own registration script from the new folder (named in the report when known).

  Claude scheduled jobs: every SKILL.md under -ClaudeTasksDir that mentions -Old has it
  replaced, keeping the file's own line endings.

  bump_version.py --rename-folder runs this with -Apply right after a successful move.
  Found 2026-12-01: the 12 -> 15 rename left five Windows tasks and one Claude job
  pointing at the old folder.
.EXAMPLE
  .\repoint_scheduled_tasks.ps1 -Old "C:\RetirementPlanning\Version 12" -New "C:\RetirementPlanning\Version 15"
.EXAMPLE
  .\repoint_scheduled_tasks.ps1 -Old "C:\RetirementPlanning\Version 12" -New "C:\RetirementPlanning\Version 15" -Apply
#>
param(
    [Parameter(Mandatory = $true)][string]$Old,
    [Parameter(Mandatory = $true)][string]$New,
    [switch]$Apply,
    [string]$ClaudeTasksDir = (Join-Path $HOME '.claude\scheduled-tasks'),
    # Task Scheduler folder to search; tests pass their own throwaway folder.
    [string]$TaskPath = '*'
)
$ErrorActionPreference = 'Stop'

# Task name -> the registration script (relative to the workspace) that rebuilds it.
$Registrars = @{
    'RetirementReporterStartup'          = 'financial_trends_reporter\launchers\reporter_startup_task.ps1 -Install'
    'FinancialTrendsReporter_Server'     = 'financial_trends_reporter\tools\launchers\register_trends_server_task.ps1 -Action Register'
    'FinancialTrendsReporter_AppendLog'  = 'financial_trends_reporter\tools\launchers\register_trends_report_task.ps1 -Action Register'
    'RetirementSystem_MonarchAutoImport' = 'tools\launchers\register_monarch_autoimport_task.ps1'
    'RetirementSystem_MonarchExtract'    = 'Monarch Extractor\register_monarch_extract_task.ps1 -Action Register'
}

function Convert-Path([string]$Text) { if ($Text) { $Text.Replace($Old, $New) } else { $Text } }

$needsYou = @()
Write-Output "Windows scheduled tasks mentioning $Old"
$tasks = @(Get-ScheduledTask -TaskPath $TaskPath -ErrorAction SilentlyContinue | Where-Object {
    ($_.Actions | ForEach-Object { "$($_.Execute) $($_.Arguments) $($_.WorkingDirectory)" }) -match [regex]::Escape($Old)
})
if (-not $tasks) { Write-Output '  none' }
foreach ($t in $tasks) {
    Write-Output "== $($t.TaskPath)$($t.TaskName)"
    $actions = @()
    foreach ($a in $t.Actions) {
        $exe, $arg, $wd = (Convert-Path $a.Execute), (Convert-Path $a.Arguments), (Convert-Path $a.WorkingDirectory)
        Write-Output "   run:  $exe $arg"
        if ($wd) { Write-Output "   in:   $wd (exists: $(Test-Path -LiteralPath $wd))" }
        $params = @{ Execute = $exe }
        if ($arg) { $params.Argument = $arg }
        if ($wd) { $params.WorkingDirectory = $wd }
        $actions += New-ScheduledTaskAction @params
    }
    if (-not $Apply) { continue }
    $fix = if ($Registrars.ContainsKey($t.TaskName)) { "run `"$New\$($Registrars[$t.TaskName])`"" } else { 're-register it from the new folder' }
    if ($t.Principal.LogonType -eq 'Password') {
        Write-Output '   NEEDS YOU: it runs whether or not you are signed in, so Windows needs your password to change it'
        $needsYou += "$($t.TaskName): in an elevated PowerShell, $fix"
        continue
    }
    try {
        Set-ScheduledTask -TaskPath $t.TaskPath -TaskName $t.TaskName -Action $actions -ErrorAction Stop | Out-Null
        Write-Output '   UPDATED'
    } catch {
        Write-Output "   NEEDS YOU: $($_.Exception.Message.Trim()) (registered from an admin prompt?)"
        $needsYou += "$($t.TaskName): in an elevated PowerShell, $fix"
    }
}

Write-Output ''
Write-Output "Claude scheduled jobs mentioning $Old (under $ClaudeTasksDir)"
$skills = @()
if (Test-Path -LiteralPath $ClaudeTasksDir) {
    $skills = @(Get-ChildItem -LiteralPath $ClaudeTasksDir -Filter SKILL.md -Recurse -File | Where-Object {
        [System.IO.File]::ReadAllText($_.FullName).Contains($Old)
    })
}
if (-not $skills) { Write-Output '  none' }
foreach ($s in $skills) {
    Write-Output "== $($s.Directory.Name)"
    if ($Apply) {
        $text = [System.IO.File]::ReadAllText($s.FullName)
        [System.IO.File]::WriteAllText($s.FullName, $text.Replace($Old, $New), (New-Object System.Text.UTF8Encoding($false)))
        Write-Output '   UPDATED'
    }
}

Write-Output ''
if (-not $Apply) {
    Write-Output 'Dry run: nothing changed. Re-run with -Apply to write.'
} elseif ($needsYou) {
    Write-Output 'Still pointing at the old folder -- these need you:'
    $needsYou | ForEach-Object { Write-Output "  - $_" }
} else {
    Write-Output 'All scheduled tasks and Claude jobs now point at the new folder.'
}
exit 0
