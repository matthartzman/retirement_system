"""financial_trends_reporter/launchers/reporter_startup_task.ps1 -Install must fail loudly.

Found 2026-12-01 after the Version 12 -> 15 folder rename: -Install hit "Cannot create a
file when that file already exists" (the task was already registered and the script did
not pass -Force), then printed "Registered RetirementReporterStartup" anyway, so the task
kept pointing at the deleted folder. The test uses a throwaway task name and a deliberately
wrong password, so registration must fail; it never touches the real task or needs the
owner's password.
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'financial_trends_reporter' / 'launchers' / 'reporter_startup_task.ps1'


def _ps(command: str) -> subprocess.CompletedProcess:
    return subprocess.run(['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-Command', command],
                          capture_output=True, text=True, timeout=120)


def test_install_with_a_failing_registration_reports_failure_not_success():
    name = f'bump_version_test_reporter_{uuid.uuid4().hex[:8]}'
    try:
        # SecureString built with .NET: ConvertTo-SecureString's module fails to load in
        # Windows PowerShell when the parent shell is PowerShell 7 (PSModulePath clash).
        out = _ps(
            '$s = New-Object System.Security.SecureString; '
            f'"not-the-password-{uuid.uuid4().hex}".ToCharArray() | ForEach-Object {{ $s.AppendChar($_) }}; '
            '$c = New-Object System.Management.Automation.PSCredential("$env:USERDOMAIN\\$env:USERNAME", $s); '
            f'& "{SCRIPT}" -Install -TaskName "{name}" -Credential $c'
        )
        text = out.stdout + out.stderr
        assert 'NamedParameterNotFound' not in text, text  # the failure must come from registering
        assert out.returncode != 0, text
        assert f'Registered {name}' not in text
        assert 'Could not register' in text
    finally:
        _ps(f'Unregister-ScheduledTask -TaskName "{name}" -Confirm:$false -ErrorAction SilentlyContinue')


def test_dry_run_names_the_task_and_changes_nothing():
    name = f'bump_version_test_reporter_{uuid.uuid4().hex[:8]}'
    out = _ps(f'& "{SCRIPT}" -TaskName "{name}"')
    assert out.returncode == 0, out.stdout + out.stderr
    assert f"'{name}'" in out.stdout and 'Nothing was changed' in out.stdout
    assert _ps(f'Get-ScheduledTask -TaskName "{name}" -ErrorAction Stop').returncode != 0
