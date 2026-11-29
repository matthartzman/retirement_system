"""Registry-derived documentation freshness (system review 2026-11-28, section 8.3 items 1, 3 and 4; W1-07).

These replace the fixed-manifest marker tests: each check reads a registry (nav STEPS, argparse
subcommands, launcher folders, future/ Status lines, the living documents' `Last verified:` lines), so a
new feature, command or launcher is caught without anyone updating a list here.

Calendar rules are split: the structural part fails on every run; the age part is marked `nightly`
(the weekly/nightly scheduled check), so it never blocks a push.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "documentation"
sys.path.insert(0, str(ROOT / "tools"))

LIVING = [ROOT / "README.md"] + [DOCS / n for n in ("OPERATIONS_RUNBOOK.md", "CONTRIBUTING.md", "DESIGN.md",
                                                     "FINANCIAL_METHODS.md", "SECURITY_MODEL.md")]
USER_DOCS = [ROOT / "README.md", DOCS / "OPERATIONS_RUNBOOK.md"]
LAUNCHER_GLOBS = ["launchers/*.bat", "admin_app/launchers/*.bat", "tools/launchers/*.ps1",
                  "financial_trends_reporter/tools/launchers/*.ps1"]
CLI_MODULES = ["src/gateway/ops.py", "src/gateway/service.py", "src/gateway/cli.py", "src/identity/cli.py"]
# Subcommands no person runs by hand: the Windows service control manager calls `run`.
NOT_FOR_PEOPLE = {"run"}
LIVE_STATUS_DAYS = 60
VERIFIED_DAYS = 120
_VERIFIED = re.compile(r"^Last verified: (\d{4}-\d{2}-\d{2})", re.M)


def _tracked(*globs: str) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z", *globs], cwd=ROOT, capture_output=True, check=True)
    return sorted(p for p in out.stdout.decode("utf-8").split("\0") if p)


def _user_docs_text() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in USER_DOCS)


# ── 8.3 item 1: registry-derived coverage ───────────────────────────────────


def test_every_nav_step_is_in_the_feature_catalog():
    from generate_feature_catalog import load_steps

    catalog = (DOCS / "reference" / "FEATURE_CATALOG.md").read_text(encoding="utf-8")
    missing = [s["id"] for s in load_steps() if f"`{s['id']}`" not in catalog]
    assert missing == [], f"run python tools/generate_feature_catalog.py; missing steps: {missing}"


def test_every_launcher_is_named_in_the_readme_or_the_runbook():
    text = _user_docs_text()
    missing = [p for p in _tracked(*LAUNCHER_GLOBS) if Path(p).name not in text]
    assert missing == [], "name each launcher in README.md or OPERATIONS_RUNBOOK.md:\n" + "\n".join(missing)


def cli_subcommands() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for rel in CLI_MODULES:
        src = (ROOT / rel).read_text(encoding="utf-8")
        names = re.findall(r'add_parser\(\s*["\']([\w-]+)["\']', src)
        for group in re.findall(r"for \w+ in \(([^)]*)\)", src):
            names += re.findall(r'["\']([\w-]+)["\']', group)
        for group in re.findall(r"for \w+, \w+ in \[(.*?)\]:", src, re.S):
            names += re.findall(r'\(\s*["\']([\w-]+)["\']\s*,', group)
        found[rel] = sorted(set(names) - NOT_FOR_PEOPLE)
    return found


def test_cli_subcommand_scan_finds_the_known_commands():
    found = cli_subcommands()
    assert {"backup", "restore", "health"} <= set(found["src/gateway/ops.py"])
    assert {"install", "remove", "status", "debug"} <= set(found["src/gateway/service.py"])
    assert {"create-admin", "break-glass"} <= set(found["src/gateway/cli.py"])


def test_every_cli_subcommand_is_named_in_a_command_line_of_the_readme_or_runbook():
    lines = [l for l in _user_docs_text().splitlines() if " -m " in l]
    missing = [f"{rel}: {name}" for rel, names in cli_subcommands().items() for name in names
               if not any(re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", l) for l in lines)]
    assert missing == [], ("show each subcommand on a `-m` command line in README.md or "
                           "OPERATIONS_RUNBOOK.md (section 8 lists every entry point):\n" + "\n".join(missing))


def test_every_app_entry_point_is_named():
    text = _user_docs_text()
    for entry in ("main.py", "-m admin_app", "financial_trends_reporter/main.py", "-m src.gateway"):
        assert entry in text, entry


# ── 8.3 item 3: lifecycle of future/ ────────────────────────────────────────


def _status(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines()[:20]:
        if line.startswith("Status:"):
            return line[len("Status:"):].strip().strip("*").lower()
    return ""


def _future_docs() -> list[Path]:
    return [ROOT / p for p in _tracked("documentation/future") if p.endswith(".md")]


def test_future_holds_no_implemented_or_superseded_document():
    bad = [p.relative_to(DOCS).as_posix() for p in _future_docs()
           if _status(p).startswith(("implemented", "superseded"))]
    assert bad == [], "move these to documentation/archive/ with a merge reference:\n" + "\n".join(bad)


def _last_commit_date(path: Path) -> dt.date | None:
    out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(path.relative_to(ROOT))], cwd=ROOT,
                         capture_output=True, text=True, check=True).stdout.strip()
    return dt.date.fromisoformat(out) if out else None


@pytest.mark.nightly
def test_open_future_documents_were_touched_in_the_last_60_days():
    today = dt.date.today()
    stale = []
    for p in _future_docs():
        when = _last_commit_date(p)
        if _status(p).startswith(("draft", "approved", "planned")) and when and (today - when).days > LIVE_STATUS_DAYS:
            stale.append(f"{p.relative_to(DOCS).as_posix()} (last changed {when})")
    assert stale == [], "re-check and update the Status line, or archive:\n" + "\n".join(stale)


# ── 8.3 item 4: verified date on the living documents ──────────────────────


def _verified(path: Path) -> dt.date | None:
    m = _VERIFIED.search("\n".join(path.read_text(encoding="utf-8").splitlines()[:10]))
    return dt.date.fromisoformat(m.group(1)) if m else None


def test_every_living_document_carries_a_last_verified_date():
    missing = [p.name for p in LIVING if _verified(p) is None]
    assert missing == [], f"add 'Last verified: YYYY-MM-DD' in the first ten lines of: {missing}"


@pytest.mark.nightly
def test_living_documents_were_verified_in_the_last_120_days():
    today = dt.date.today()
    stale = [f"{p.name} ({_verified(p)})" for p in LIVING
             if _verified(p) and (today - _verified(p)).days > VERIFIED_DAYS]
    assert stale == [], "re-read each against the code and bump its Last verified date:\n" + "\n".join(stale)
