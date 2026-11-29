"""Field-help coverage ratchet (system review 2026-11-28, section 8.3 item 1, R1128-UX-01; W1-07 owns it,
W2-02 lowers it).

The field set is every label in ``reference_src/schema.csv`` (the full catalog, not the frozen fixture's
switched-on subset). A label is covered when it has a curated entry: a key of ``FIELD_GUIDANCE_OVERRIDES``
(``frontend/js/dashboard.js``), an explicit branch in ``fieldGuidance`` or a ``HELP_FIELDS`` key (person
number dropped). Uncovered labels fall back to generic text. The ceiling is the measured gap on
2026-11-28 and can only fall: when coverage improves, lower ``CEILING`` to the new count in the same change.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JS = ROOT / "frontend" / "js"
CEILING = 121


def _object_keys(text: str, opener: str) -> set[str]:
    start = text.index(opener)
    return set(re.findall(r'^  "?(\w+)"?: \{', text[start:text.index("\n};", start)], re.M))


def uncovered_labels() -> list[str]:
    from tests._decomp_dashboard import dashboard_js_text

    curated = _object_keys(dashboard_js_text(), "const FIELD_GUIDANCE_OVERRIDES = {")
    curated |= set(re.findall(r'l === "(\w+)"', (JS / "dashboard_decomp_field_guidance.js").read_text(encoding="utf-8")))
    help_fields = _object_keys((JS / "help_registry.js").read_text(encoding="utf-8"), "export const HELP_FIELDS = {")
    with open(ROOT / "reference_src" / "schema.csv", encoding="utf-8", newline="") as fh:
        labels = {r["label"].strip() for r in csv.DictReader(fh) if (r.get("label") or "").strip()}
    return sorted(l for l in labels
                  if l.lower() not in curated and re.sub(r"_\d+_", "_", l.lower()) not in help_fields)


def test_field_help_gap_never_grows_and_the_ceiling_follows_it_down():
    gap = uncovered_labels()
    assert len(gap) <= CEILING, (f"{len(gap)} schema fields have no curated help (ceiling {CEILING}); "
                                 f"write entries for the new ones: {gap[:20]}")
    assert len(gap) == CEILING, f"coverage improved: lower CEILING from {CEILING} to {len(gap)}"
