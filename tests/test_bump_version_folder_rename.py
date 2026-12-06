"""Ticket 288: bump_version.py's folder-reference sweep and rename preflight.

Two things this file deliberately does NOT do, both per the ticket's own
Step 6.4:
  - It never calls rename_folder_out_of_process() for real -- that function
    launches a detached PowerShell process and calls sys.exit(0), which would
    kill the test runner. Only its pure string-builder half
    (_build_rename_script) is exercised.
  - It never runs the actual Move-Item against this checkout. All rename
    tests are against temp directories the test creates and owns.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.bump_version as bv  # noqa: E402


# --------------------------------------------------------------------------
# sweep_folder_references
# --------------------------------------------------------------------------


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding='utf-8')


def test_sweep_rewrites_the_allowlisted_file(tmp_path):
    swept = tmp_path / 'src' / 'thing.py'
    _write(swept, "PATH = r'C:\\RetirementPlanning\\Version 10\\input'\n")

    report = bv.sweep_folder_references(
        'Version 10', 'Version 11', roots=[tmp_path / 'src'], apply=True,
    )

    assert swept in report
    assert 'Version 11' in swept.read_text(encoding='utf-8')
    assert 'Version 10' not in swept.read_text(encoding='utf-8')


def test_sweep_dry_run_reports_without_writing(tmp_path):
    swept = tmp_path / 'src' / 'thing.py'
    original = "PATH = 'Version 10'\n"
    _write(swept, original)

    report = bv.sweep_folder_references(
        'Version 10', 'Version 11', roots=[tmp_path / 'src'], apply=False,
    )

    assert swept in report
    assert swept.read_text(encoding='utf-8') == original, 'dry run must not write'


def test_sweep_leaves_a_report_root_untouched(tmp_path):
    """The exclusion decision, exercised directly: a caller that does not pass
    a documentation/reports-style root in `roots` gets no changes there, even
    if such a file exists on disk with the old name in it."""
    report_dir = tmp_path / 'documentation' / 'reports'
    report_file = report_dir / 'SYSTEM_REVIEW_2026-07-18.md'
    _write(report_file, 'cd "C:/RetirementPlanning/Version 10"\n')
    swept = tmp_path / 'src' / 'thing.py'
    _write(swept, 'Version 10\n')

    report = bv.sweep_folder_references(
        'Version 10', 'Version 11', roots=[tmp_path / 'src'], apply=True,
    )

    assert swept in report
    assert report_file not in report
    assert 'Version 10' in report_file.read_text(encoding='utf-8'), (
        'a root not passed to sweep_folder_references must never be touched'
    )


def test_sweep_skips_binary_suffixes(tmp_path):
    binary = tmp_path / 'src' / 'icon.ico'
    binary.parent.mkdir(parents=True, exist_ok=True)
    binary.write_bytes(b'Version 10' + bytes(range(256)))

    report = bv.sweep_folder_references(
        'Version 10', 'Version 11', roots=[tmp_path / 'src'], apply=True,
    )

    assert binary not in report
    assert binary.read_bytes().startswith(b'Version 10'), 'binary file was rewritten'


def test_sweep_does_not_reach_into_nested_worktrees_or_dependency_folders(tmp_path):
    """.claude/worktrees/ holds other checkouts of this repo; the sweep must only
    touch this checkout's own files (found 2026-11-30 before the 12 -> 15 sweep)."""
    own = tmp_path / '.claude' / 'hooks' / 'guard.py'
    _write(own, 'ROOT = "Version 12"\n')
    nested = tmp_path / '.claude' / 'worktrees' / 'wave6' / 'documentation' / 'CONTRIBUTING.md'
    _write(nested, 'lives at Version 12\n')
    dep = tmp_path / '.claude' / 'node_modules' / 'pkg' / 'README.md'
    _write(dep, '// Version 12\n')
    report = bv.sweep_folder_references('Version 12', 'Version 15', roots=[tmp_path / '.claude'], apply=True)
    assert set(report) == {own}
    assert 'Version 12' in nested.read_text(encoding='utf-8')
    assert 'Version 12' in dep.read_text(encoding='utf-8')


def test_sweep_skips_the_version_tools_own_examples(tmp_path):
    """The two version tools quote old folder paths as historical examples in their
    docstrings; rewriting them would make those examples false (2026-11-30 trial)."""
    tool = tmp_path / 'tools' / 'bump_version.py'
    _write(tool, '# a `cd "C:/.../Version 12"` in a 2026-07-18 report\n')
    other = tmp_path / 'tools' / 'helper.py'
    _write(other, 'ROOT = "Version 12"\n')
    report = bv.sweep_folder_references('Version 12', 'Version 15', roots=[tmp_path / 'tools'], apply=True)
    assert set(report) == {other}
    assert 'Version 12' in tool.read_text(encoding='utf-8')


def test_sweep_preserves_the_chatpgpt_suffix_verbatim(tmp_path):
    """The specific wrinkle the brief calls out: documentation/CONTRIBUTING.md says
    "Version 10 - ChatpGPT", not bare "Version 10". Plain substring replacement
    must rewrite only the "Version 10" prefix and leave " - ChatpGPT" -- typo
    included -- exactly as it was; correcting the typo is a different ticket."""
    claude_md = tmp_path / 'documentation' / 'CLAUDE.md'
    _write(claude_md, 'Workspace: C:\\RetirementPlanning\\Version 10 - ChatpGPT\n')

    report = bv.sweep_folder_references(
        'Version 10', 'Version 11', roots=[tmp_path / 'documentation' / 'CLAUDE.md'], apply=True,
    )

    text = claude_md.read_text(encoding='utf-8')
    assert 'Version 11 - ChatpGPT' in text, 'suffix was not preserved after the new name'
    assert 'Version 10' not in text
    assert 'ChatpGPT' in text, 'the existing typo must be preserved verbatim, not corrected'
    assert report[claude_md] == [(1, 'Workspace: C:\\RetirementPlanning\\Version 10 - ChatpGPT',
                                   'Workspace: C:\\RetirementPlanning\\Version 11 - ChatpGPT')]


def test_sweep_include_history_adds_the_excluded_roots(tmp_path, monkeypatch):
    report_file = tmp_path / 'documentation' / 'reports' / 'SOME_REPORT.md'
    _write(report_file, 'Version 10\n')
    monkeypatch.setattr(bv, 'HISTORY_ROOTS', [tmp_path / 'documentation' / 'reports'])

    without = bv.sweep_folder_references('Version 10', 'Version 11', roots=[], include_history=False)
    with_history = bv.sweep_folder_references('Version 10', 'Version 11', roots=[], include_history=True)

    assert report_file not in without
    assert report_file in with_history


# --------------------------------------------------------------------------
# preflight_folder_rename -- all real dependencies faked, per Step 6.4
# --------------------------------------------------------------------------


def test_preflight_clear_when_everything_is_fine(tmp_path):
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', tmp_path / 'new',
        git_status_dirty_fn=lambda root: False,
        process_lister_fn=lambda root: [],
        db_handle_probe_fn=lambda root: False,
    )
    assert blockers == []


def test_preflight_blocks_on_dirty_git_tree(tmp_path):
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', tmp_path / 'new',
        git_status_dirty_fn=lambda root: True,
        process_lister_fn=lambda root: [],
        db_handle_probe_fn=lambda root: False,
    )
    assert any('dirty' in b.lower() for b in blockers)


def test_preflight_blocks_when_target_already_exists(tmp_path):
    existing = tmp_path / 'new'
    existing.mkdir()
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', existing,
        git_status_dirty_fn=lambda root: False,
        process_lister_fn=lambda root: [],
        db_handle_probe_fn=lambda root: False,
    )
    assert any('already exists' in b for b in blockers)


def test_preflight_blocks_and_names_a_running_process(tmp_path):
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', tmp_path / 'new',
        git_status_dirty_fn=lambda root: False,
        process_lister_fn=lambda root: ['4321:Code.exe'],
        db_handle_probe_fn=lambda root: False,
    )
    assert any('4321:Code.exe' in b for b in blockers), (
        'the blocker must NAME the process, not just say "something is running" -- '
        '"rename failed" with no name sends the user hunting, per the brief'
    )


def test_preflight_blocks_on_open_db_handle(tmp_path):
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', tmp_path / 'new',
        git_status_dirty_fn=lambda root: False,
        process_lister_fn=lambda root: [],
        db_handle_probe_fn=lambda root: True,
    )
    assert any('handle' in b.lower() for b in blockers)


def test_preflight_reports_every_blocker_at_once(tmp_path):
    """A user should not have to run this five times to discover five problems."""
    existing = tmp_path / 'new'
    existing.mkdir()
    blockers = bv.preflight_folder_rename(
        tmp_path / 'root', existing,
        git_status_dirty_fn=lambda root: True,
        process_lister_fn=lambda root: ['111:python.exe'],
        db_handle_probe_fn=lambda root: True,
    )
    assert len(blockers) == 4


def test_default_db_handle_probe_detects_no_lock_when_file_absent(tmp_path):
    assert bv._default_db_handle_open(tmp_path) is False


def test_default_db_handle_probe_is_false_when_unlocked(tmp_path):
    db = tmp_path / 'local_state' / 'retirement_system_v10.db'
    db.parent.mkdir(parents=True)
    db.write_bytes(b'not a real sqlite file, just needs to exist')
    assert bv._default_db_handle_open(tmp_path) is False


# --------------------------------------------------------------------------
# _build_rename_script -- pure string builder; the only part of the actual
# rename mechanism this test file is allowed to exercise (see module docstring)
# --------------------------------------------------------------------------


def _run_rename_script(tmp_path, pid, old, new):
    """Write the generated helper to tmp_path and run it with Windows PowerShell (CI is Windows only); returns
    its output."""
    script = tmp_path / "rename_helper.ps1"
    script.write_text(bv._build_rename_script(pid, old, new), encoding="utf-8")
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                         capture_output=True, text=True, timeout=90)
    return script, out.stdout + out.stderr


def test_rename_script_moves_the_folder_reports_it_and_deletes_itself(tmp_path):
    old, new = tmp_path / "Version 10", tmp_path / "Version 11"
    (old / "launchers").mkdir(parents=True)
    (old / "launchers" / "START_APP.bat").write_text("rem", encoding="utf-8")
    dead_pid = 2_000_000_000  # no such process: the bounded wait ends at once
    started = time.monotonic()
    script, output = _run_rename_script(tmp_path, dead_pid, old, new)
    assert time.monotonic() - started < 60
    assert not old.exists() and (new / "launchers" / "START_APP.bat").is_file()
    assert f"Renamed to: {new}" in output and "INSTALL_DESKTOP_ICON.py" in output
    assert not script.exists(), "the helper deletes itself"


def test_rename_script_failure_moves_nothing_rolls_nothing_back_and_still_deletes_itself(tmp_path):
    old, new = tmp_path / "Version 10", tmp_path / "Version 11"
    old.mkdir()
    (old / "kept.txt").write_text("x", encoding="utf-8")
    new.mkdir()  # the target exists: Move-Item cannot put the folder there under that name
    (new / "Version 10").mkdir()
    script, output = _run_rename_script(tmp_path, 2_000_000_000, old, new)
    assert "Rename FAILED" in output and "git checkout --" in output  # tells the user how to undo; runs no git
    assert (old / "kept.txt").is_file()
    assert not script.exists()


def test_helper_launches_in_its_own_console_not_detached():
    """2026-11-30: a DETACHED_PROCESS PowerShell never ran on the owner's machine
    (from a normal terminal too), so the rename silently did nothing. A new
    console runs, and is the window the tool tells the user to watch."""
    create_new_console, detached_process = 0x00000010, 0x00000008
    assert bv.HELPER_CREATIONFLAGS & create_new_console
    assert not bv.HELPER_CREATIONFLAGS & detached_process


def test_rename_script_keeps_its_window_readable_only_when_asked():
    """The launched helper owns its console window, so it waits before closing:
    for Enter after a failure, briefly after a success. The synchronous tests
    above build it without the pause."""
    plain = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'))
    paused = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'), pause=True)
    assert 'Read-Host' not in plain
    assert 'Read-Host' in paused and 'Start-Sleep -Seconds 15' in paused


def test_rename_script_failure_names_the_usual_blockers():
    script = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'))
    assert 'Claude Code' in script and 'working directory' in script


def test_rename_script_retries_past_a_briefly_open_file(tmp_path):
    """Windows Search and Defender hold files for a moment; one locked file makes a
    directory move fail (2026-12-01). The helper retries instead of giving up."""
    import threading

    old, new = tmp_path / "Version 10", tmp_path / "Version 11"
    old.mkdir()
    held = (old / "busy.txt").open("w", encoding="utf-8")  # no share-delete: blocks the move
    threading.Timer(3.0, held.close).start()
    script = tmp_path / "rename_helper.ps1"
    script.write_text(bv._build_rename_script(2_000_000_000, old, new, retries=8, retry_seconds=1),
                      encoding="utf-8")
    out = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                         capture_output=True, text=True, timeout=90)
    assert f"Renamed to: {new}" in out.stdout, out.stdout + out.stderr
    assert (new / "busy.txt").is_file() and not old.exists()


def test_rename_script_repoints_scheduled_jobs_only_when_asked():
    plain = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'))
    helper = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'), repoint_jobs=True)
    assert 'repoint_scheduled_tasks.ps1' not in plain
    assert 'repoint_scheduled_tasks.ps1' in helper and '-Apply' in helper


def test_launched_helper_retries_and_repoints(monkeypatch, tmp_path):
    """rename_folder_out_of_process builds the helper with retries, the pause and the re-point."""
    built = {}

    def _fake_build(pid, root, new_path, **kw):
        built.update(kw)
        return '# helper'

    monkeypatch.setattr(bv, '_build_rename_script', _fake_build)
    monkeypatch.setattr(bv.subprocess, 'Popen', lambda *a, **k: None)
    monkeypatch.setattr(bv.tempfile, 'gettempdir', lambda: str(tmp_path))
    with pytest.raises(SystemExit):
        bv.rename_folder_out_of_process(tmp_path / 'Version 10', tmp_path / 'Version 11')
    assert built == {'pause': True, 'repoint_jobs': True, 'retries': bv.RENAME_RETRIES,
                     'retry_seconds': bv.RENAME_RETRY_SECONDS}
    assert bv.RENAME_RETRIES > 1


def test_rename_cli_shows_the_scheduled_job_dry_run_before_launching(monkeypatch, tmp_path, capsys):
    root = tmp_path / 'Version 10'
    root.mkdir()
    monkeypatch.setattr(bv, 'ROOT', root)
    monkeypatch.setattr(bv, 'bump', lambda v: None)
    monkeypatch.setattr(bv, 'preflight_folder_rename', lambda r, n: [])
    monkeypatch.setattr(bv, 'scheduled_jobs_dry_run', lambda r, n: f'DRY RUN {r} -> {n}')
    monkeypatch.setattr(bv, 'rename_folder_out_of_process', lambda r, n: None)
    assert bv.main(['11', '--rename-folder', '--apply']) == 0
    assert f'DRY RUN {root} -> {tmp_path / "Version 11"}' in capsys.readouterr().out


def test_rename_script_waits_for_the_parent_pid_with_a_bound():
    """The wait itself needs a live parent to observe; the bound (30 s) and the PID it polls are checked here."""
    script = bv._build_rename_script(12345, Path('C:/old'), Path('C:/new'))
    assert '$parentPid = 12345' in script and 'AddSeconds(30)' in script


# --------------------------------------------------------------------------
# CLI wiring
# --------------------------------------------------------------------------


def test_rename_folder_without_apply_fails_fast(tmp_path, monkeypatch, capsys):
    """--rename-folder must require --apply -- this is the step that actually
    moves the folder, so it must not be reachable via the sweep's --apply
    alone.

    preflight_folder_rename and rename_folder_out_of_process are BOTH faked --
    the first to always report clear, the second to raise if it is ever
    reached -- so this test fails for the right reason (the --apply gate is
    what stops it) regardless of whatever git/process state this worktree
    happens to be in when the suite runs. Without those fakes, an earlier
    version of this test "passed" only because the real preflight incidentally
    found this worktree dirty -- which would not have caught the same defect
    on a clean tree."""
    monkeypatch.setattr(bv, 'bump', lambda v: '10')
    monkeypatch.setattr(bv, 'preflight_folder_rename', lambda root, new_path: [])

    def _must_not_be_reached(root, new_path):
        raise AssertionError('rename_folder_out_of_process must not run without --apply')

    monkeypatch.setattr(bv, 'rename_folder_out_of_process', _must_not_be_reached)

    with pytest.raises(SystemExit) as exc:
        bv.main(['11', '--rename-folder'])
    assert exc.value.code != 0
    assert 'requires --apply' in capsys.readouterr().err


def test_process_query_excludes_itself_and_this_python_process():
    """2026-11-30 trial: the query's own powershell.exe has the folder path in its
    command line, so without these exclusions preflight blocked every rename."""
    query = bv._build_process_query(Path(r'C:\RetirementPlanning\Version 12'), own_pid=4242)
    assert '$_.ProcessId -ne $PID' in query
    assert '$_.ProcessId -ne 4242' in query
    assert r'C:\RetirementPlanning\Version 12' in query


def test_rename_only_rerun_works_once_the_bump_is_committed(monkeypatch, tmp_path):
    """The documented two-step flow (2026-11-30 trial): bump and sweep, commit,
    then re-run with just --rename-folder --apply. The rename moves ROOT itself,
    so it does not need the old version number."""
    root = tmp_path / 'Version 10'
    root.mkdir()
    monkeypatch.setattr(bv, 'ROOT', root)
    monkeypatch.setattr(bv, 'bump', lambda v: None)  # already at target version
    monkeypatch.setattr(bv, 'preflight_folder_rename', lambda r, n: [])
    moves = []
    monkeypatch.setattr(bv, 'rename_folder_out_of_process', lambda r, n: moves.append((r, n)))
    assert bv.main(['11', '--rename-folder', '--apply']) == 0
    assert moves == [(root, tmp_path / 'Version 11')]


def test_rename_only_rerun_is_a_no_op_when_the_folder_already_has_the_new_name(monkeypatch, tmp_path, capsys):
    root = tmp_path / 'Version 11'
    root.mkdir()
    monkeypatch.setattr(bv, 'ROOT', root)
    monkeypatch.setattr(bv, 'bump', lambda v: None)

    def _must_not_be_reached(r, n):
        raise AssertionError('nothing to rename')

    monkeypatch.setattr(bv, 'rename_folder_out_of_process', _must_not_be_reached)
    assert bv.main(['11', '--rename-folder', '--apply']) == 0
    assert 'already named' in capsys.readouterr().out


def test_rename_is_a_no_op_for_a_checkout_named_retirement_planner(monkeypatch, tmp_path, capsys):
    """The dev checkout is 'Retirement Planner', not 'Version N': the bump still runs,
    but the folder is left alone and the rename helper (which re-points scheduled
    tasks) is never launched."""
    root = tmp_path / 'Retirement Planner'
    root.mkdir()
    monkeypatch.setattr(bv, 'ROOT', root)
    monkeypatch.setattr(bv, 'bump', lambda v: '10')
    monkeypatch.setattr(bv, 'preflight_folder_rename', lambda r, n: pytest.fail('preflight must not run'))

    def _must_not_be_reached(r, n):
        raise AssertionError('folder must not be renamed')

    monkeypatch.setattr(bv, 'rename_folder_out_of_process', _must_not_be_reached)
    assert bv.main(['11', '--rename-folder', '--apply']) == 0
    assert root.exists() and not (tmp_path / 'Version 11').exists()
    out = capsys.readouterr().out
    assert "'Retirement Planner'" in out and 'not re-pointed' in out


def test_folder_work_without_a_version_change_fails_with_a_clear_message(monkeypatch, capsys):
    monkeypatch.setattr(bv, 'bump', lambda v: None)  # already at target version
    with pytest.raises(SystemExit):
        bv.main(['11', '--sweep-folder-refs'])
    assert 'Already at this version' in capsys.readouterr().err
