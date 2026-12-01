"""Scenario templates and saved named scenario sets: the record format is documented.

What the templates and sets do is run against the real frontend functions in
tests/frontend/scenario_templates_sets.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CHANGELOG = ROOT / "documentation" / "reference" / "GOLDEN_MASTER_CHANGELOG.md"


def test_scenario_set_record_is_documented():
    assert "scenario_set_v1" in CHANGELOG.read_text(encoding="utf-8")
