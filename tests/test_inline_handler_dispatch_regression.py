"""No inline on*= handlers in the planner, its HTML pages or the Admin app; every data-on-* list names a registered
action; and the window global-name count only falls (system review 2026-11-28, W3-01 / W3-02, ARC-01 / ARC-04).

The content security policy has no 'unsafe-inline' for scripts (tests/test_security_headers_functional.py), so an
inline handler would simply not run. The checker is tools/js_codemod/inline_handlers.mjs; this file runs it.
"""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "js_codemod" / "inline_handlers.mjs"

# Distinct names frontend/js assigns to window. Ratchet DOWN only, in the commit that moves callers to imports.
# 2026-11-29 (W3-01): 1,672 measured after the inline handlers became data-on-* lists.
# 2026-11-30 (Wave 5 item 9): 1,672 -> 1,289. The converter's notice left, and 377 names came off the modules'
# Object.assign(window, {...}) bridges: names no other file, page or test mentions, never quoted (so no window[name]
# lookup) and never read as window.name. Markup reaches them through the action registry; the module calls them bare.
WINDOW_GLOBALS_CEILING = 1_289

pytestmark = pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "node_modules" / "@babel" / "parser").exists(),
                                reason="needs node and npm ci")


def _run(flag: str) -> subprocess.CompletedProcess:
    return subprocess.run(["node", str(TOOL), flag], cwd=ROOT, capture_output=True, text=True, timeout=120)


def test_no_inline_handlers_and_every_action_is_registered():
    result = _run("--check")
    assert result.returncode == 0, result.stdout + result.stderr


def test_window_global_names_do_not_grow():
    result = _run("--globals")
    assert result.returncode == 0, result.stderr
    count = int(result.stdout.strip())
    assert count <= WINDOW_GLOBALS_CEILING, (
        f"frontend/js puts {count:,} names on window, over the {WINDOW_GLOBALS_CEILING:,} ceiling. Import from the "
        "module instead of adding a window export; markup reaches actions through the action registry.")
