"""Field-help coverage ratchet (system review 2026-11-28, section 8.3 item 1, R1128-UX-01; W1-07 owns it,
W2-02 lowers it).

The field set is every label in ``reference_src/schema.csv`` (the full catalog, not the frozen fixture's
switched-on subset). A label is covered when it has a curated entry: a key of
``reference_src/field_help.json`` (person number dropped) or an explicit branch in ``fieldGuidance``.
Uncovered labels fall back to the schema description. The ceiling can only fall: when coverage improves,
lower ``CEILING`` to the new count in the same change.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend" / "js"
CEILING = 121


def uncovered_labels() -> list[str]:
    from src.field_help import field_help_entries, field_help_key

    curated = set(field_help_entries())
    curated |= set(re.findall(r'l === "(\w+)"', (JS / "dashboard_decomp_field_guidance.js").read_text(encoding="utf-8")))
    with open(ROOT / "reference_src" / "schema.csv", encoding="utf-8", newline="") as fh:
        labels = {r["label"].strip() for r in csv.DictReader(fh) if (r.get("label") or "").strip()}
    return sorted(l for l in labels if l.lower() not in curated and field_help_key(l) not in curated)


def test_field_help_gap_never_grows_and_the_ceiling_follows_it_down():
    gap = uncovered_labels()
    assert len(gap) <= CEILING, (f"{len(gap)} schema fields have no curated help (ceiling {CEILING}); "
                                 f"write entries for the new ones: {gap[:20]}")
    assert len(gap) == CEILING, f"coverage improved: lower CEILING from {CEILING} to {len(gap)}"
