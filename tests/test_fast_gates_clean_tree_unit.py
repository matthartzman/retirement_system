"""tools/fast_gates.py must fail when a gate run creates or rewrites a file.

The census test used to rewrite tools/js_codemod/census_report.json on every
gate run, leaving the tree dirty (CODE-07). fast_gates.py now snapshots
`git status` before and after the gates; these tests pin that comparison on a
throwaway repository so they never depend on the real tree's state.
"""
from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_fast_gates():
    spec = importlib.util.spec_from_file_location("fast_gates", ROOT / "tools" / "fast_gates.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "gate-test@example.invalid")
    _git(tmp_path, "config", "user.name", "gate test")
    _git(tmp_path, "config", "core.autocrlf", "false")
    (tmp_path / ".gitignore").write_text("ignored/\n", encoding="utf-8")
    (tmp_path / "tracked.txt").write_text("one\n", encoding="utf-8")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "commit", "-q", "-m", "init")
    return tmp_path


def test_unchanged_tree_reports_nothing(tmp_path):
    fg = _load_fast_gates()
    repo = _repo(tmp_path)
    before = fg.tree_snapshot(repo)
    assert fg.tree_changes(before, fg.tree_snapshot(repo)) == []


def test_rewritten_tracked_file_is_reported(tmp_path):
    fg = _load_fast_gates()
    repo = _repo(tmp_path)
    before = fg.tree_snapshot(repo)
    (repo / "tracked.txt").write_text("two\n", encoding="utf-8")
    assert fg.tree_changes(before, fg.tree_snapshot(repo)) == ["tracked.txt"]


def test_further_edit_to_an_already_dirty_file_is_reported(tmp_path):
    fg = _load_fast_gates()
    repo = _repo(tmp_path)
    (repo / "tracked.txt").write_text("work in progress\n", encoding="utf-8")
    before = fg.tree_snapshot(repo)
    (repo / "tracked.txt").write_text("rewritten by a gate\n", encoding="utf-8")
    assert fg.tree_changes(before, fg.tree_snapshot(repo)) == ["tracked.txt"]


def test_pre_existing_work_in_progress_is_not_blamed_on_the_gates(tmp_path):
    fg = _load_fast_gates()
    repo = _repo(tmp_path)
    (repo / "tracked.txt").write_text("work in progress\n", encoding="utf-8")
    (repo / "new_wip.txt").write_text("draft\n", encoding="utf-8")
    before = fg.tree_snapshot(repo)
    assert fg.tree_changes(before, fg.tree_snapshot(repo)) == []


def test_new_untracked_file_is_reported_but_ignored_files_are_not(tmp_path):
    fg = _load_fast_gates()
    repo = _repo(tmp_path)
    before = fg.tree_snapshot(repo)
    (repo / "stray_report.json").write_text("{}\n", encoding="utf-8")
    (repo / "ignored").mkdir()
    (repo / "ignored" / "cache.bin").write_text("x\n", encoding="utf-8")
    assert fg.tree_changes(before, fg.tree_snapshot(repo)) == ["stray_report.json"]
