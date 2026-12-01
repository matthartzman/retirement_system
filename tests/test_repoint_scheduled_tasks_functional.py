"""tools/launchers/repoint_scheduled_tasks.ps1: after the workspace folder is renamed,
re-point Windows scheduled tasks and Claude scheduled-job prompts at the new path.

Found 2026-12-01: the 12 -> 15 rename left five Windows tasks and one Claude job
pointing at the old folder. Each test touches only things it creates: a temp
Claude-jobs folder, and a throwaway task under its own Task Scheduler folder,
removed afterwards. Windows only (CI is Windows only).
"""
from __future__ import annotations

import subprocess
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools' / 'launchers' / 'repoint_scheduled_tasks.ps1'


def _run(*args: str) -> str:
    out = subprocess.run(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(SCRIPT), *args],
        capture_output=True, text=True, timeout=180,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    return out.stdout + out.stderr


def _ps(command: str) -> subprocess.CompletedProcess:
    return subprocess.run(['powershell', '-NoProfile', '-Command', command], capture_output=True, text=True, timeout=120)


NO_TASKS = '\\bump_version_no_such_folder\\'


def test_claude_job_prompts_are_rewritten_only_with_apply_and_keep_crlf(tmp_path):
    old, new = tmp_path / 'Version 12', tmp_path / 'Version 15'
    jobs = tmp_path / 'scheduled-tasks'
    skill = jobs / 'health-check' / 'SKILL.md'
    skill.parent.mkdir(parents=True)
    skill.write_bytes(f'Check the repo at "{old}".\r\ncd "{old}"\r\n'.encode('utf-8'))
    other = jobs / 'unrelated' / 'SKILL.md'
    other.parent.mkdir(parents=True)
    other.write_bytes(b'Nothing to change.\r\n')

    dry = _run('-Old', str(old), '-New', str(new), '-ClaudeTasksDir', str(jobs), '-TaskPath', NO_TASKS)
    assert 'health-check' in dry and 'unrelated' not in dry
    assert str(old).encode() in skill.read_bytes()

    _run('-Old', str(old), '-New', str(new), '-ClaudeTasksDir', str(jobs), '-TaskPath', NO_TASKS, '-Apply')
    assert skill.read_bytes() == f'Check the repo at "{new}".\r\ncd "{new}"\r\n'.encode('utf-8')
    assert other.read_bytes() == b'Nothing to change.\r\n'


@pytest.fixture
def throwaway_task(tmp_path):
    """A disabled task under its own folder whose action points into tmp_path / 'Version 12'."""
    folder = f'\\bump_version_test_{uuid.uuid4().hex[:8]}\\'
    name = 'repoint_probe'
    old = tmp_path / 'Version 12'
    (old / 'tools').mkdir(parents=True)
    (tmp_path / 'Version 15' / 'tools').mkdir(parents=True)
    reg = _ps(
        f'$a = New-ScheduledTaskAction -Execute "powershell.exe" -Argument \'-File "{old}\\tools\\job.ps1"\' '
        f'-WorkingDirectory "{old}"; '
        f'$s = New-ScheduledTaskSettingsSet; $s.Enabled = $false; '
        f'Register-ScheduledTask -TaskPath "{folder}" -TaskName "{name}" -Action $a -Settings $s | Out-Null'
    )
    assert reg.returncode == 0, f'cannot register a test task: {reg.stderr.strip()[:300]}'
    yield folder, name, tmp_path
    _ps(f'Unregister-ScheduledTask -TaskPath "{folder}" -TaskName "{name}" -Confirm:$false')
    _ps(f'$s = New-Object -ComObject Schedule.Service; $s.Connect(); '
        f'$s.GetFolder("\\").DeleteFolder("{folder.strip(chr(92))}", 0)')


def _action(folder: str, name: str) -> str:
    out = _ps(f'$t = Get-ScheduledTask -TaskPath "{folder}" -TaskName "{name}"; '
              f'"$($t.Actions[0].Arguments)|$($t.Actions[0].WorkingDirectory)|$($t.Actions.Count)"')
    return out.stdout.strip()


def test_windows_task_is_repointed_with_apply(throwaway_task):
    folder, name, base = throwaway_task
    old, new = base / 'Version 12', base / 'Version 15'
    output = _run('-Old', str(old), '-New', str(new), '-TaskPath', folder,
                  '-ClaudeTasksDir', str(base / 'none'), '-Apply')
    assert 'UPDATED' in output
    assert _action(folder, name) == f'-File "{new}\\tools\\job.ps1"|{new}|1'


def test_dry_run_leaves_the_windows_task_alone(throwaway_task):
    folder, name, base = throwaway_task
    old, new = base / 'Version 12', base / 'Version 15'
    output = _run('-Old', str(old), '-New', str(new), '-TaskPath', folder, '-ClaudeTasksDir', str(base / 'none'))
    assert 'Dry run' in output and f'{new}\\tools\\job.ps1' in output
    assert _action(folder, name) == f'-File "{old}\\tools\\job.ps1"|{old}|1'
