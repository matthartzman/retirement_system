# Shared by the three owner-run checks for multiple plans per user (run guide: documentation/OPERATIONS_RUNBOOK.md, section 5.3).
# Dot-source it from a check script; it only defines functions. Windows PowerShell 5.1 or later, elevated.
#
# What every check does, in order:
#   1. refuses to start unless elevated and the install folder holds the test modules it needs;
#   2. removes throwaway rpwtest_ accounts, profiles and C:\rpwtest_* folders left by an earlier, killed run;
#   3. makes a private work folder (SYSTEM and Administrators only) for the test venv, the pytest log and the
#      .cmd the scheduled task runs, so no other local account can change what runs as SYSTEM;
#   4. runs pytest as SYSTEM in session 0 (the way the gateway service runs) from the installed copy, with real
#      per-account workers;
#   5. checks and, if needed, removes every throwaway account, profile and folder again;
#   6. prints a PASS/FAIL line per item and an overall verdict, and saves the report (and on failure the logs)
#      under C:\Users\Public\rpw_multiplan_checks, the only thing it leaves behind;
#   7. deletes its work folder and scheduled task.
# It never touches the server's data or state folders, the running service, or the installed files.

Set-StrictMode -Version 2

$script:ReportRoot = Join-Path $env:PUBLIC "rpw_multiplan_checks"

function Assert-Elevated {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    $admin = ([Security.Principal.WindowsPrincipal]$id).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $admin) { throw "Run this from an elevated PowerShell (right-click PowerShell, Run as administrator)." }
}

function Resolve-InstallCopy([string]$InstallDir, [string[]]$Targets) {
    if (-not (Test-Path -LiteralPath $InstallDir)) { throw "Install folder $InstallDir does not exist." }
    $dir = (Resolve-Path -LiteralPath $InstallDir).Path
    $py = Join-Path $dir "runtime\Scripts\python.exe"
    if (-not (Test-Path -LiteralPath $py)) { $py = Join-Path $dir "runtime\python.exe" }
    if (-not (Test-Path -LiteralPath $py)) { throw "No runtime Python under $dir\runtime. See documentation/OPERATIONS_RUNBOOK.md, section 5.3, step 1." }
    $needed = @("requirements.txt", "requirements-gateway.txt", "tests\isolation_per_account.py")
    foreach ($t in $Targets) { $needed += (($t -split "::", 2)[0] -replace "/", "\") }
    $missing = @($needed | Select-Object -Unique | Where-Object { -not (Test-Path -LiteralPath (Join-Path $dir $_)) })
    if ($missing.Count) {
        throw ("Missing from ${dir}: " + ($missing -join ", ") + ". The install folder must be an export of a branch " +
               "that contains these checks. See documentation/OPERATIONS_RUNBOOK.md, section 5.3, step 1.")
    }
    return @{ Dir = $dir; Python = $py }
}

function Get-Leftovers {
    $accounts = @(Get-LocalUser | Where-Object { $_.Name -like "rpwtest_*" } | ForEach-Object { $_.Name })
    $folders = @(Get-ChildItem -LiteralPath "C:\" -Directory -Force -ErrorAction SilentlyContinue |
                 Where-Object { $_.Name -match "^rpwtest_[0-9a-f]{6}$" } | ForEach-Object { $_.FullName })
    $profileDirs = @(Get-ChildItem -LiteralPath "C:\Users" -Directory -Force -ErrorAction SilentlyContinue |
                     Where-Object { $_.Name -like "rpwtest_*" } | ForEach-Object { $_.FullName })
    $profiles = @(Get-CimInstance Win32_UserProfile -ErrorAction SilentlyContinue |
                  Where-Object { $_.LocalPath -like "C:\Users\rpwtest_*" } | ForEach-Object { $_.LocalPath })
    return [pscustomobject]@{ Accounts = $accounts; Folders = $folders; ProfileDirs = $profileDirs; Profiles = $profiles }
}

function Test-LeftoversEmpty($Left) {
    return -not ($Left.Accounts.Count -or $Left.Folders.Count -or $Left.ProfileDirs.Count -or $Left.Profiles.Count)
}

function Format-Leftovers($Left) {
    return ("accounts: [{0}]  folders: [{1}]  profiles: [{2}]" -f ($Left.Accounts -join ", "),
            (($Left.Folders + $Left.ProfileDirs) -join ", "), ($Left.Profiles -join ", "))
}

function Remove-ThrowawayFolder([string]$Path, [hashtable]$Install) {
    $ErrorActionPreference = "Continue"  # native tools' stderr must not stop Windows PowerShell 5.1
    if (-not (Test-Path -LiteralPath $Path)) { return }
    $leaf = Split-Path -Leaf $Path
    if ($leaf -notlike "rpwtest_*") { throw "Refusing to remove ${Path}: not a throwaway rpwtest_ folder." }
    # Links first: takeown /R and icacls /T follow junctions, and a failed junction test may have left one behind.
    Push-Location -LiteralPath $Install.Dir
    try {
        & $Install.Python -B -c "import sys; from src.gateway import fsguard; fsguard.remove_reparse_points(sys.argv[1])" $Path 2>$null | Out-Null
    } finally { Pop-Location }
    & takeown /F $Path /R /D Y 2>$null | Out-Null
    & icacls $Path /grant "*S-1-5-32-544:F" /T /C /Q 2>$null | Out-Null
    Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction SilentlyContinue
}

function Remove-Leftovers([hashtable]$Install) {
    $left = Get-Leftovers
    foreach ($name in $left.Accounts) { Remove-LocalUser -Name $name -ErrorAction SilentlyContinue }
    Get-CimInstance Win32_UserProfile -ErrorAction SilentlyContinue |
        Where-Object { $_.LocalPath -like "C:\Users\rpwtest_*" } |
        ForEach-Object { Remove-CimInstance -InputObject $_ -ErrorAction SilentlyContinue }
    foreach ($p in @($left.Folders + $left.ProfileDirs)) { Remove-ThrowawayFolder $p $Install }
    return Get-Leftovers
}

function New-PrivateWorkDir {
    $dir = Join-Path $env:SystemRoot ("Temp\rpw_mpc_" + [guid]::NewGuid().ToString("N").Substring(0, 12))
    New-Item -ItemType Directory -Path $dir | Out-Null
    & icacls $dir /inheritance:r /grant:r "*S-1-5-18:(OI)(CI)F" "*S-1-5-32-544:(OI)(CI)F" /Q | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not lock the work folder $dir." }
    if (@(Get-ChildItem -LiteralPath $dir -Force).Count) { throw "$dir was written to before it was locked; not using it." }
    return $dir
}

function Remove-WorkDir([string]$Dir) {
    if ($Dir -and (Split-Path -Leaf $Dir) -like "rpw_mpc_*" -and (Test-Path -LiteralPath $Dir)) {
        Remove-Item -LiteralPath $Dir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

function Initialize-TestVenv([string]$WorkDir, [hashtable]$Install) {
    # A throwaway venv with pytest, built from the installed runtime's own Python: the installed runtime has no pytest
    # and must stay clean. The gateway and every worker still use the installed runtime and the installed code.
    $vpy = Join-Path $WorkDir "venv\Scripts\python.exe"
    if (Test-Path -LiteralPath $vpy) { return $vpy }
    $setup = Join-Path $WorkDir "venv_setup.txt"
    Write-Host "Creating the throwaway test venv (a few minutes) ..."
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"  # pip warnings on stderr must not stop Windows PowerShell 5.1
    try {
        & $Install.Python -m venv (Join-Path $WorkDir "venv") *> $setup
        if ($LASTEXITCODE -ne 0) { throw "Creating the test venv failed; see $setup" }
        & $vpy -m pip install --disable-pip-version-check -r (Join-Path $Install.Dir "requirements.txt") `
            -r (Join-Path $Install.Dir "requirements-gateway.txt") "pytest>=8.0,<10" "pytest-timeout>=2.3,<3" *>> $setup
        if ($LASTEXITCODE -ne 0) { throw "Installing the test venv's packages failed; see $setup" }
    } finally { $ErrorActionPreference = $old }
    return $vpy
}

function Invoke-PytestAsSystem([string]$WorkDir, [hashtable]$Install, [string]$VenvPython, [string[]]$Targets,
                               [string]$DiagDir, [string]$TaskName, [int]$TimeoutMinutes) {
    $ErrorActionPreference = "Continue"  # schtasks warnings on stderr must not stop Windows PowerShell 5.1
    $log = Join-Path $WorkDir "pytest.txt"
    $exitFile = Join-Path $WorkDir "pytest_exit.txt"
    $cmd = Join-Path $WorkDir "run.cmd"
    $basetemp = Join-Path $WorkDir "basetemp"
    Remove-Item -LiteralPath $log, $exitFile -ErrorAction SilentlyContinue
    $targetText = ($Targets | ForEach-Object { '"' + $_ + '"' }) -join " "
    $body = @(
        "@echo off",
        "set RETIREMENT_ELEVATED_TESTS=1",
        "set RETIREMENT_ISOLATION_LAUNCHER=per-account",
        "set RETIREMENT_ISOLATION_INSTALL_DIR=$($Install.Dir)",
        "set RETIREMENT_ISOLATION_PYTHON=$($Install.Python)",
        "set PYTHONDONTWRITEBYTECODE=1",
        "set RETIREMENT_ISOLATION_DIAG_DIR=$DiagDir",
        "cd /d `"$($Install.Dir)`"",
        "`"$VenvPython`" -m pytest -p no:cacheprovider --basetemp=`"$basetemp`" --timeout=900 $targetText -s -v -rA > `"$log`" 2>&1",
        ">`"$exitFile`" echo %ERRORLEVEL%"
    ) -join "`r`n"
    Set-Content -LiteralPath $cmd -Value $body -Encoding ascii

    & schtasks /create /tn $TaskName /tr $cmd /sc once /st 00:00 /ru SYSTEM /rl HIGHEST /f 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not create the scheduled task $TaskName." }
    try {
        & schtasks /run /tn $TaskName | Out-Null
        $started = Get-Date
        $deadline = $started.AddMinutes($TimeoutMinutes)
        Write-Host "Running as SYSTEM (several minutes; started $($started.ToString('HH:mm:ss'))) ..."
        while (-not (Test-Path -LiteralPath $exitFile)) {
            Start-Sleep -Seconds 5
            $state = (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue).State
            if ((Get-Date) -gt $deadline) {
                & schtasks /end /tn $TaskName 2>$null | Out-Null
                Write-Host "Stopped after $TimeoutMinutes minutes."
                break
            }
            if ("$state" -eq "Ready" -and ((Get-Date) - $started).TotalSeconds -gt 30) { break }
        }
    } finally {
        & schtasks /delete /tn $TaskName /f 2>$null | Out-Null
    }
    $code = $null
    if (Test-Path -LiteralPath $exitFile) { $code = [int]((Get-Content -LiteralPath $exitFile -Raw).Trim()) }
    return @{ Log = $log; ExitCode = $code }
}

function Read-PytestResults([string]$Log) {
    $lines = @()
    if (Test-Path -LiteralPath $Log) { $lines = @(Get-Content -LiteralPath $Log) }
    $start = -1
    for ($i = 0; $i -lt $lines.Count; $i++) { if ($lines[$i] -match "short test summary info") { $start = $i } }
    $results = @()
    if ($start -ge 0) {
        for ($i = $start + 1; $i -lt $lines.Count; $i++) {
            if ($lines[$i] -match "^(PASSED|FAILED|ERROR|SKIPPED|XFAIL|XPASS)\s+(.*)$") {
                $status = $Matches[1]
                $rest = $Matches[2]
                $parts = $rest -split " - ", 2
                $func = ""
                if ($parts[0] -match "::([A-Za-z0-9_]+)") { $func = $Matches[1] }
                $reason = ""
                if ($parts.Count -gt 1) { $reason = $parts[1] }
                elseif ($status -eq "SKIPPED") { $reason = $rest }
                $results += [pscustomobject]@{ Status = $status; Function = $func; Reason = $reason }
            }
        }
    }
    $measured = @()
    foreach ($l in $lines) { if ($l -match "((MEASURED|NOTE): .*)$") { $measured += $Matches[1] } }
    return [pscustomobject]@{ Results = $results; Measured = $measured; Tail = @($lines | Select-Object -Last 30) }
}

function Invoke-OwnerCheck {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][string]$Title,
        [Parameter(Mandatory = $true)][string]$InstallDir,
        [Parameter(Mandatory = $true)][string[]]$Targets,
        [Parameter(Mandatory = $true)][System.Collections.Specialized.OrderedDictionary]$Expect,
        [string]$WorkDir = "",
        [int]$TimeoutMinutes = 60
    )
    $ErrorActionPreference = "Stop"
    Assert-Elevated
    $install = Resolve-InstallCopy $InstallDir $Targets
    $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
    New-Item -ItemType Directory -Path $script:ReportRoot -Force | Out-Null
    $diag = Join-Path $script:ReportRoot "$Name-$stamp-logs"
    $reportFile = Join-Path $script:ReportRoot "$Name-$stamp.txt"
    $report = New-Object System.Collections.Generic.List[string]
    $report.Add("$Title")
    $report.Add("Install folder: $($install.Dir)   Started: $(Get-Date -Format s)   Machine: $env:COMPUTERNAME")
    $exported = Join-Path $install.Dir "EXPORTED_FROM.txt"
    if (Test-Path -LiteralPath $exported) { $report.Add("Exported from: " + (Get-Content -LiteralPath $exported -Raw).Trim()) }
    $report.Add("")

    $before = Get-Leftovers
    if (-not (Test-LeftoversEmpty $before)) {
        Write-Host ("Removing throwaway leftovers of an earlier run: " + (Format-Leftovers $before))
        $after = Remove-Leftovers $install
        if (-not (Test-LeftoversEmpty $after)) {
            throw ("Could not remove leftovers of an earlier run (" + (Format-Leftovers $after) + "). Reboot, then run again.")
        }
    }

    $own = -not $WorkDir
    if ($own) { $WorkDir = New-PrivateWorkDir }
    $ok = $true
    try {
        $vpy = Initialize-TestVenv $WorkDir $install
        $run = Invoke-PytestAsSystem $WorkDir $install $vpy $Targets $diag ("rpw_mpc_" + $Name) $TimeoutMinutes
        $parsed = Read-PytestResults $run.Log

        foreach ($fn in $Expect.Keys) {
            $mine = @($parsed.Results | Where-Object { $_.Function -eq $fn })
            $bad = @($mine | Where-Object { $_.Status -ne "PASSED" })
            if (-not $mine.Count) {
                $ok = $false
                $report.Add("FAIL  $($Expect[$fn])")
                $report.Add("      did not run ($fn)")
            } elseif ($bad.Count) {
                $ok = $false
                $report.Add("FAIL  $($Expect[$fn])")
                foreach ($b in $bad) { $report.Add("      $($b.Status) $fn : $($b.Reason)") }
            } else {
                $n = if ($mine.Count -gt 1) { " ($($mine.Count) cases)" } else { "" }
                $report.Add("PASS  $($Expect[$fn])$n")
            }
        }
        $others = @($parsed.Results | Where-Object { $_.Status -ne "PASSED" -and -not $Expect.Contains($_.Function) })
        foreach ($o in $others) {
            $ok = $false
            $report.Add("FAIL  $($o.Status) $($o.Function) $($o.Reason)")
        }
        if ($run.ExitCode -ne 0) {
            $ok = $false
            $report.Add("FAIL  pytest exit code: $(if ($null -eq $run.ExitCode) { 'none (the run did not finish)' } else { $run.ExitCode })")
        }

        $left = Get-Leftovers
        if (Test-LeftoversEmpty $left) {
            $report.Add("PASS  Every throwaway rpwtest_ account, profile and C:\rpwtest_* folder is gone")
        } else {
            Write-Host ("Removing what the run left behind: " + (Format-Leftovers $left))
            $after = Remove-Leftovers $install
            if (Test-LeftoversEmpty $after) {
                $report.Add("PASS  Throwaway accounts, profiles and folders removed (the script had to remove: " +
                            (Format-Leftovers $left) + ")")
            } else {
                $ok = $false
                $report.Add("FAIL  Throwaway leftovers remain after cleanup: " + (Format-Leftovers $after) +
                            ". A profile Windows holds loaded clears after a reboot; run the check again to remove it.")
            }
        }
        $since = (Get-Date).AddHours(-3)
        $dirty = @(Get-ChildItem -LiteralPath $install.Dir -Recurse -Directory -Force -ErrorAction SilentlyContinue |
                   Where-Object { $_.Name -in @("__pycache__", ".pytest_cache") -and
                                  $_.FullName -notlike "$($install.Dir)\runtime\*" -and $_.LastWriteTime -gt $since })
        if ($dirty.Count) {
            $ok = $false
            $report.Add("FAIL  The run wrote into the install folder: " + (($dirty | ForEach-Object { $_.FullName }) -join "; "))
        } else {
            $report.Add("PASS  The install folder is unchanged (no bytecode or cache written)")
        }

        if ($parsed.Measured.Count) {
            $report.Add("")
            $report.Add("Measured on this machine:")
            foreach ($m in $parsed.Measured) { $report.Add("  $m") }
        }
        $report.Add("")
        $report.Add($(if ($ok) { "OVERALL: PASS" } else { "OVERALL: FAIL" }))
        if (-not $ok) {
            New-Item -ItemType Directory -Path $diag -Force | Out-Null
            Copy-Item -LiteralPath $run.Log -Destination $diag -ErrorAction SilentlyContinue
            Copy-Item -LiteralPath (Join-Path $WorkDir "venv_setup.txt") -Destination $diag -ErrorAction SilentlyContinue
            $report.Add("Full pytest log and worker/gateway logs: $diag")
            $report.Add("Last lines of the pytest log:")
            foreach ($t in $parsed.Tail) { $report.Add("  $t") }
        }
    } catch {
        $ok = $false
        $report.Add("FAIL  The check could not run: $($_.Exception.Message)")
        $report.Add("")
        $report.Add("OVERALL: FAIL")
    } finally {
        if ($own) { Remove-WorkDir $WorkDir }
        if ($ok -and (Test-Path -LiteralPath $diag)) { Remove-Item -LiteralPath $diag -Recurse -Force -ErrorAction SilentlyContinue }
        Set-Content -LiteralPath $reportFile -Value $report -Encoding utf8
        Write-Host ""
        foreach ($line in $report) {
            $color = "Gray"
            if ($line -like "PASS*" -or $line -eq "OVERALL: PASS") { $color = "Green" }
            if ($line -like "FAIL*" -or $line -eq "OVERALL: FAIL") { $color = "Red" }
            Write-Host $line -ForegroundColor $color
        }
        Write-Host ""
        Write-Host "Report saved to $reportFile"
    }
    return $ok
}
