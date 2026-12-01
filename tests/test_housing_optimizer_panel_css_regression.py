"""Housing optimizer panel stylesheet rules (design 2026-09-16 Sec 9.2, Task 14 Step 3).

Purely CSS: these rules size the panel's fields and mark result rows. There is no behaviour to run, so
the file is listed in tests/fixtures/frontend_source_grep_baseline.json. The panel's rendered markup and
help wiring are run in tests/test_housing_optimizer_panel_functional.py and tests/frontend/.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "frontend" / "css" / "dashboard.css").read_text(encoding="utf-8")


def test_no_inline_helper_text_under_fields():
    """Inline helper text widens every field and forces the row to wrap."""
    assert "housing-opt-hint" not in CSS


def test_selects_are_sized_to_their_longest_option():
    rule = re.search(r"\.housing-opt-field select\s*\{[^}]*\}", CSS)
    assert rule and "width:auto" in rule.group(0).replace(" ", "")


def test_year_inputs_are_narrow():
    rule = re.search(r"\.housing-opt-field input\.year\s*\{[^}]*\}", CSS)
    assert rule and "5em" in rule.group(0)


def test_zip_inputs_are_narrow():
    rule = re.search(r"\.housing-opt-field input\.zip\s*\{[^}]*\}", CSS)
    assert rule and "5em" in rule.group(0)


def test_money_and_count_inputs_are_wider():
    rule = re.search(r"\.housing-opt-field input\.money,\.housing-opt-field input\.count\s*\{[^}]*\}", CSS)
    assert rule and "8em" in rule.group(0)

def test_results_use_shading_and_a_rank_badge_together():
    for selector in [
        ".housing-opt-result-odd",
        ".housing-opt-result-even",
        ".housing-opt-rank",
    ]:
        assert selector in CSS, f"{selector} missing"


def test_a_result_boundary_is_ruled():
    rule = re.search(r"\.housing-opt-result\s*\+\s*\.housing-opt-result\s*\{[^}]*\}", CSS)
    assert rule and "border-top" in rule.group(0)


def test_rank_one_gets_its_own_accent():
    assert ".housing-opt-result-top .housing-opt-rank" in CSS


def test_row_and_field_layout_rules_exist():
    assert ".housing-opt-row{" in CSS.replace(" ", "")
    assert ".housing-opt-row-label{" in CSS.replace(" ", "")
    assert ".housing-opt-row-fields{" in CSS.replace(" ", "")
    assert ".housing-opt-field{" in CSS.replace(" ", "")
