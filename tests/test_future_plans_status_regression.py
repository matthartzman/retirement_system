"""Outflow rule (R1214 W1-12 / DOC-04): a plan stays in documentation/future/ only while its work is unbuilt.

The inflow rule (test_backlog_intake_docs_check_regression) makes an unbuilt plan have a BACKLOG row. This is the other
direction: a Status line that says the work is built, merged, shipped or implemented, with nothing still open, means the
document belongs in documentation/archive/superpowers/plans/ and its BACKLOG row should be gone.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FUTURE = ROOT / "documentation" / "future"

STATUS_LINE = re.compile(r"\s*\**Status\**\s*:", re.IGNORECASE)
SHIPPED = re.compile(r"\bimplemented\b|\bshipped\b|\bbuilt in\b|\bmerged\b|awaiting review", re.IGNORECASE)
STILL_OPEN = re.compile(r"not built|deferred|\bawaits?\b|awaiting a\b|owner task|not approved|not yet run|will not be built|\bplanned\b", re.IGNORECASE)


def shipped_status_docs(folder: Path = FUTURE):
    for path in sorted(folder.rglob("*.md")):
        for line in path.read_text(encoding="utf-8").splitlines()[:20]:
            if STATUS_LINE.match(line):
                if SHIPPED.search(line) and not STILL_OPEN.search(line):
                    yield path
                break


def test_no_future_plan_claims_to_be_built():
    stale = [p.name for p in shipped_status_docs()]
    assert not stale, (
        f"{stale}: the Status line says the work is built or merged, so move the file to "
        "documentation/archive/superpowers/plans/, set Status to implemented, and delete its BACKLOG.md row."
    )


def test_the_check_fails_on_a_planted_stale_status(tmp_path):
    (tmp_path / "a.md").write_text("# A\n\nStatus: approved; built in a pull request awaiting review\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# B\n\nStatus: planned\n", encoding="utf-8")
    (tmp_path / "c.md").write_text("# C\n\nStatus: Phases 0 to 3 merged; Phase 4 awaits a decision\n", encoding="utf-8")
    assert [p.name for p in shipped_status_docs(tmp_path)] == ["a.md"]
