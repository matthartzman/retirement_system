"""Run the CI `fast-gates` job locally, before pushing.

Mirrors .github/workflows/ci.yml `fast-gates` step for step, plus the two
`test`-job checks that repeatedly failed there (architecture-diagram freshness
and the frontend size ratchet are already in the static set; the docs-status
check is too). Review of 40 failed CI runs (2026-10-22..11-05) found the same
cheap checks failing again and again, each discovered only after a CI round trip:

  * test_design_documents_declare_a_status      (new doc without `Status:` line)
  * test_system_architecture_diagram_freshness  (structural change, diagram not regenerated)
  * test_frontend_size_ratchet                  (frontend/js grew past the ceiling)
  * test_freeze_frontend_source_grep            (new test asserting on frontend source text)
  * test_no_data_file_io_enforcing              (new data-file I/O outside the allowlist)
  * test_text_hygiene                           (literal backspace from a non-raw regex string, mixed/CRLF line endings)

The gates must leave the working tree as they found it: a final check compares
`git status` (tracked and untracked, ignored files excluded) before and after,
and fails if any gate created or rewrote a file (CODE-07, W1-00).

Usage:  python tools/fast_gates.py            # all gates, stops on first failure
        python tools/fast_gates.py --keep-going
Exit code 0 = safe to push.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERSONAL_DATA_CEILING = 3
_ENGINE_IMPORT = re.compile(r"^\s*(import|from)\s+(src|numpy|openpyxl|scipy|matplotlib)", re.M)

# Always run, even if the import heuristic would classify them as non-static:
# these are the files that fail CI most often.
ALWAYS = [
    "tests/test_documentation_status_and_layout_regression.py",
    "tests/test_system_architecture_diagram_freshness_regression.py",
    "tests/test_frontend_size_ratchet.py",
    "tests/test_freeze_frontend_source_grep.py",
    "tests/test_no_data_file_io_enforcing_regression.py",
    "tests/test_text_hygiene_regression.py",
]


def static_test_files() -> list[str]:
    files = []
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        if not _ENGINE_IMPORT.search(f.read_text(encoding="utf-8", errors="replace")):
            files.append(f.relative_to(ROOT).as_posix())
    for f in ALWAYS:
        if f not in files and (ROOT / f).exists():
            files.append(f)
    return files


def tree_snapshot(root: Path = ROOT) -> dict[str, str]:
    """Map each changed or untracked path (per `git status`) to a content hash."""
    out = subprocess.run(
        ["git", "status", "--porcelain=v1", "-z", "--untracked-files=all"],
        cwd=root, capture_output=True, check=True,
    ).stdout.decode("utf-8", errors="replace")
    snap: dict[str, str] = {}
    entries = out.split("\0")
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if len(entry) < 4:
            continue
        status, path = entry[:2], entry[3:]
        if "R" in status or "C" in status:
            i += 1  # skip the rename/copy source path
        f = root / path
        snap[path] = hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else f"<{status.strip()}>"
    return snap


def tree_changes(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Paths whose git status or content differs between two snapshots."""
    return sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))


def run(label: str, cmd: list[str]) -> bool:
    print(f"\n=== {label}\n$ {' '.join(cmd[:6])}{' ...' if len(cmd) > 6 else ''}", flush=True)
    return subprocess.run(cmd, cwd=ROOT).returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--keep-going", action="store_true", help="run every gate even after a failure")
    args = ap.parse_args()

    py = sys.executable
    gates = [
        ("Account-number scan", [py, "tools/check_no_account_numbers.py"]),
        # Falling ceiling: lower it whenever the scan reports fewer hits (W1-10). The 3 known hits need the
        # owner's local list: the package author and two guard tests that assert the surname never leaks.
        ("Personal-data scan", [py, "tools/check_personal_data.py", "--max", str(PERSONAL_DATA_CEILING)]),
        ("Text hygiene (control chars, line endings)", [py, "tools/check_text_hygiene.py"]),
        ("ruff", [py, "-m", "ruff", "check", "src/", "tests/"]),
        (
            "Static source-text tests",
            [py, "-m", "pytest", *static_test_files(), "-m", "not slow and not nightly", "--tb=short", "-q", "-rfE"],
        ),
        ("Static regression checks", [py, "tools/run_regression.py"]),
    ]
    failed = []
    # The docs-impact check compares the branch with origin/main; refresh that ref first. Offline is
    # fine: the check then uses the last fetched ref (and skips if there is none).
    subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT, capture_output=True, timeout=60, check=False)
    before = tree_snapshot()
    for label, cmd in gates:
        if not run(label, cmd):
            failed.append(label)
            if not args.keep_going:
                break
    changed = tree_changes(before, tree_snapshot())
    print("\n=== Clean tree after gates", flush=True)
    if changed:
        print("These files were created or rewritten by a gate run (restore them with "
              "`git checkout -- <path>` or delete them, and fix the gate that wrote them):")
        for path in changed:
            print(f"  {path}")
        failed.append("Clean tree after gates")
    else:
        print("No tracked or untracked file changed.")
    if failed:
        print(f"\nFAST GATES FAILED: {', '.join(failed)}\n"
              "Fix these before pushing -- they are the same checks CI's fast-gates job runs.")
        return 1
    print("\nFast gates passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
