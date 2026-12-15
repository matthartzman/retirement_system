"""The pre-push hook gates the checkout being pushed, not the one it was started in."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

_HOOK = Path(__file__).resolve().parents[1] / ".claude" / "hooks" / "pre_push_fast_gates.py"
_spec = importlib.util.spec_from_file_location("pre_push_fast_gates", _HOOK)
hook = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(hook)


@pytest.fixture
def dirs(tmp_path):
    main, tree = tmp_path / "main repo", tmp_path / "work tree"
    main.mkdir()
    tree.mkdir()
    return main, tree


@pytest.mark.parametrize("command", [
    "git push",
    "git status --short; git push -u origin HEAD 2>&1 | tail -15",
    "git add -A\ngit push",
])
def test_plain_push_uses_the_tool_cwd(dirs, command):
    _, tree = dirs
    assert hook.push_directory(command, str(tree)) == tree


@pytest.mark.parametrize("template", [
    'git -C "{tree}" push',
    "git -C '{tree}' push origin HEAD",
    'cd "{tree}" && git push',
    'cd "{tree}"\ngit push',
    'M="x"; cd "{tree}"; git -c core.pager=cat push',
])
def test_cd_and_dash_c_select_the_pushed_checkout(dirs, template):
    main, tree = dirs
    assert hook.push_directory(template.format(tree=tree.as_posix()), str(main)) == tree


def test_cd_after_the_push_is_ignored(dirs):
    main, tree = dirs
    assert hook.push_directory(f'git push; cd "{tree.as_posix()}"', str(main)) == main


def test_unresolvable_directory_falls_back_to_the_tool_cwd(dirs):
    main, _ = dirs
    assert hook.push_directory('cd "$NOWHERE" && git push', str(main)) == main


@pytest.mark.parametrize("command", ["git status", "echo git push", 'git commit -m "push"'])
def test_not_a_push(dirs, command):
    main, _ = dirs
    assert hook.push_directory(command, str(main)) is None
