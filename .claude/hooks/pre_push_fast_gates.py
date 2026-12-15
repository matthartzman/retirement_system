"""PreToolUse guard: run the CI fast-gates locally before any `git push`.

Review of 40 failed CI runs showed the same cheap static checks (doc Status
line, architecture-diagram freshness, frontend size ratchet, frontend-source
grep freeze, data-file I/O allowlist) failing repeatedly, each found only after
a CI round trip. This hook blocks the push (exit 2, message goes back to the
model) when `python tools/fast_gates.py` fails, so the fix lands in the same
push instead of a follow-up `Fix CI:` commit.

Bypass deliberately by setting SKIP_FAST_GATES=1 in the command, e.g.
`SKIP_FAST_GATES=1 git push` -- only for pushes that touch nothing the gates
cover and where the gates are known-broken on main.

The gates run in the checkout being pushed (the Bash tool's cwd, then any
``cd`` before the push, then ``git -C``), with that checkout's own
``tools/fast_gates.py``. The hook process itself starts in the project
directory, which for a worktree session is another checkout.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

_ARG = r"""(?:"[^"]*"|'[^']*'|[^\s;&|]+)"""
_START = r"(?:^|[;&|\n])\s*"
_PUSH = re.compile(_START + rf"git((?:\s+-[Cc]\s+{_ARG})*)\s+push\b")
_CD = re.compile(_START + rf"cd\s+({_ARG})")
_DASH_C = re.compile(rf"-C\s+({_ARG})")


def _join(base: Path, raw: str) -> Path:
    """``raw`` (possibly quoted, possibly a Git Bash /c/ path) resolved from ``base``."""
    text = os.path.expanduser(raw.strip("\"'"))
    if os.name == "nt":
        text = re.sub(r"^/([A-Za-z])(?=/|$)", r"\1:", text)
    return base / text


def push_directory(command: str, cwd: str) -> Path | None:
    """The directory ``command`` pushes from, or None if it does not push."""
    push = _PUSH.search(command)
    if not push:
        return None
    start = target = Path(cwd)
    for step in _CD.findall(command[: push.start()]) + _DASH_C.findall(push.group(1)):
        target = _join(target, step)
    # A path held in a shell variable cannot be resolved here.
    return target if target.is_dir() else start


def checkout_root(directory: Path) -> Path | None:
    proc = subprocess.run(
        ["git", "-C", str(directory), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True,
    )
    return Path(proc.stdout.strip()) if proc.returncode == 0 else None


def main() -> int:
    try:
        data = json.load(sys.stdin)
    except Exception:
        return 0
    cmd = (data.get("tool_input") or {}).get("command", "")
    if "SKIP_FAST_GATES=1" in cmd or "--delete" in cmd:
        return 0
    directory = push_directory(cmd, data.get("cwd") or os.getcwd())
    if directory is None:
        return 0
    root = checkout_root(directory)
    if root is None or not (root / "tools" / "fast_gates.py").is_file():
        return 0  # not a checkout of this project
    proc = subprocess.run(
        [sys.executable, "tools/fast_gates.py"], cwd=root, capture_output=True, text=True
    )
    if proc.returncode == 0:
        return 0
    tail = (proc.stdout + proc.stderr).strip().splitlines()[-40:]
    sys.stderr.write(
        f"Push blocked: local fast-gates failed in {root} (same checks as CI fast-gates).\n"
        "Fix the failures below, then push again.\n\n" + "\n".join(tail) + "\n"
    )
    return 2


if __name__ == "__main__":
    sys.exit(main())
