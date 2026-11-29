"""System-review finding and work-item IDs are date-prefixed (R1128-CODE-04).

The schema in the system-review skill is the rule; the 2026-11-28 report is the first report that
follows it, so its IDs must all match the schema's patterns.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / ".claude" / "skills" / "system-review" / "schemas" / "findings.schema.json"
REPORT = ROOT / "documentation" / "archive" / "reports" / "SYSTEM_REVIEW_2026-11-28.md"

# A finding heading in the report: **R1128-ARC-03 — Title** · Severity · Status
FINDING_HEADING = re.compile(r"^\*\*([A-Z0-9]+(?:-[A-Z0-9]+)+) — ", re.MULTILINE)
# A work-item row in the implementation-wave tables: | W4-06 | ...
WORK_ITEM_ROW = re.compile(r"^\| (W\d+-\d+) \|", re.MULTILINE)


def _schema_patterns() -> tuple[re.Pattern[str], re.Pattern[str]]:
    props = json.loads(SCHEMA.read_text(encoding="utf-8-sig"))["items"]["properties"]
    finding = re.compile(props["id"]["pattern"])
    work_item = re.compile(props["linked_implementation_items"]["items"]["pattern"])
    return finding, work_item


def test_schema_requires_date_prefixed_ids() -> None:
    finding, work_item = _schema_patterns()
    assert finding.match("R1128-ARC-03")
    assert finding.match("R0925-CODE-12")
    # The short, reusable form of earlier reviews is rejected.
    assert not finding.match("ARC-004")
    assert not finding.match("R11-ARC-03")
    assert not finding.match("R1128-ARC-3")
    assert work_item.match("W4-06")
    assert work_item.match("R1128-W4-06")
    assert not work_item.match("W4-6")
    assert not work_item.match("11-10 W4-05")


def test_report_finding_ids_match_schema() -> None:
    finding, _ = _schema_patterns()
    text = REPORT.read_text(encoding="utf-8")
    ids = FINDING_HEADING.findall(text)
    assert len(ids) >= 25, f"expected the report's finding headings, found {len(ids)}"
    bad = [i for i in ids if not finding.match(i)]
    assert not bad, f"finding IDs not matching {finding.pattern}: {bad}"
    assert len(ids) == len(set(ids)), "a finding ID is used for two findings"
    assert all(i.startswith("R1128-") for i in ids), "every finding carries the review's MMDD"


def test_report_work_item_ids_match_schema() -> None:
    _, work_item = _schema_patterns()
    text = REPORT.read_text(encoding="utf-8")
    ids = WORK_ITEM_ROW.findall(text)
    assert ids, "expected the implementation-wave tables"
    bad = [i for i in ids if not work_item.match(i)]
    assert not bad, f"work-item IDs not matching {work_item.pattern}: {bad}"
    assert len(ids) == len(set(ids)), "a work-item ID is used for two items"
