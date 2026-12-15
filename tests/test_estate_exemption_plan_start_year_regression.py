"""A blank federal estate exemption is the plan_start year's row, not the latest
row in the dataset (next year's rows are added in late November).

Uses a fixture dataset so the case stays reproducible after the live data moves.
"""
from __future__ import annotations

from pathlib import Path

import pytest

from src import tax_law
from src.core import indexed_federal_estate_exemption
from src.data_io import build_plan_from_json  # first: parsing imports from data_io
from src.limitation_notices import _one_member_with_couple_exemption
from src.parsing.estate_planning import parse_estate_planning
from tests.synthetic_plans import base_plan


def _row(year, value):
    return tax_law.TaxLawValue("US", "MFJ", "federal_estate_basic_exclusion", float(value), year)


@pytest.fixture
def dataset(monkeypatch):
    ds = tax_law.TaxLawDataset("s", "v", "test",
                               (_row(2026, 15_000_000), _row(2027, 15_480_000)))
    monkeypatch.setattr(tax_law, "_DEFAULT_DATASET_CACHE", [ds])


@pytest.mark.parametrize("plan_start,size,expected", [
    (2026, 2, 30_000_000),
    (2026, 1, 15_000_000),
    (2027, 2, 30_960_000),
    # no 2028 row: the 2027 row indexed one year, never understated
    (2028, 2, 2 * 15_480_000 * 1.02),
])
def test_blank_exemption_uses_the_plan_start_year(dataset, plan_start, size, expected):
    got = parse_estate_planning({}, household_size=size, plan_start=plan_start, brk_inf=0.02)
    assert got["fed_exempt"] == pytest.approx(expected, abs=2)


def test_terminal_year_exemption_indexes_from_the_plan_start_row(dataset):
    base = parse_estate_planning({}, household_size=2, plan_start=2026, brk_inf=0.02)["fed_exempt"]
    assert indexed_federal_estate_exemption(base, 2026, 2046, 0.02) == pytest.approx(30_000_000 * 1.02 ** 20)


def test_explicit_exemption_is_kept(dataset):
    data = {"Estate Planning": {"Federal": {"exemption_mfj": "28000000"}}}
    assert parse_estate_planning(data, household_size=2, plan_start=2026)["fed_exempt"] == 28_000_000


def test_n6_compares_against_the_plan_start_year(dataset):
    plan = {"members": [{}], "plan_start": 2026, "brk_inf": 0.02}
    assert not _one_member_with_couple_exemption({**plan, "fed_exempt": 15_000_000}, [])
    assert _one_member_with_couple_exemption({**plan, "fed_exempt": 15_200_000}, [])
    # a derived default for a year with no dated row is not a couple-sized value
    assert not _one_member_with_couple_exemption(
        {**plan, "plan_start": 2028, "fed_exempt": 15_480_000 * 1.02}, [])


def test_plan_dict_path_uses_the_plan_start_year(dataset):
    plan = base_plan()
    plan["plan_start"] = 2026
    plan.pop("estate_federal_exemption", None)
    c = build_plan_from_json(plan, "")
    per_person = 1 if c["household_size"] == 1 else 2
    assert c["fed_exempt"] == 15_000_000 * per_person


@pytest.mark.parametrize("path", [
    "frontend/js/dashboard_decomp_field_render.js",   # next to the input
    "frontend/js/dashboard_decomp_build_history.js",  # "federal portability: ..."
])
def test_portability_setting_is_shown_with_the_always_assumed_notice(path):
    text = (Path(__file__).resolve().parents[1] / path).read_text(encoding="utf-8").lower()
    assert "portability is always assumed" in text
