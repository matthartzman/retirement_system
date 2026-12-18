"""Stress-remediation optimizer (src/stress_remediation.py): suggests the smallest change per
lever that makes a failing deterministic stress test pass, and never changes the plan."""
from __future__ import annotations

import copy
import pickle

import pytest

from src.plan_config import ensure_engine_config
from src.planning_engines import _funding_success, run_scenario
from src.stress_remediation import (
    DEFAULT_LEVERS,
    NOT_APPLIED_NOTE,
    SPEND_CUT_STEP,
    Lever,
    StressCase,
    suggest_for_failing,
    suggest_remediations,
)
from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices
from tests.plan_fixture import plan_config


@pytest.fixture(scope="module")
def config():
    c = plan_config()
    c["roth_policy"] = "none"
    c = ensure_engine_config(c, source="test")
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        yield c


def _ltc_case(c, annual, years, onset_age, name="LTC"):
    older = min(c["h_dob_yr"], c["w_dob_yr"])
    cost = {older + onset_age + k: annual * (1 + c["med_inf"]) ** k for k in range(years)}

    def _mutate(c2):
        shocks = dict(c2.get("wellness_shock_by_year") or {})
        for yr, amount in cost.items():
            shocks[yr] = shocks.get(yr, 0.0) + amount
        c2["wellness_shock_by_year"] = shocks

    return StressCase(name, mutate=_mutate)


def _passes(c, case, changes):
    def _mutate(c2):
        case.mutate(c2)
        for lever, value in changes:
            lever.apply(c2, value)

    _c2, rows = run_scenario(c, mutate=_mutate)
    return _funding_success(rows, float(c.get("mc_success_liquid_floor", 0.0) or 0.0))


def _lever(key):
    return next(lv for lv in DEFAULT_LEVERS if lv.key == key)


@pytest.fixture(scope="module")
def facility(config):
    case = _ltc_case(config, 110000, 5, 85, "Facility")
    snapshot = pickle.dumps(config)
    result = suggest_remediations(config, case)
    return case, result, snapshot


def test_failing_stress_gets_a_verified_minimal_spending_cut(config, facility):
    case, result, _ = facility
    assert result["fails"] is True
    by_lever = {s["lever"]: s for s in result["suggestions"]}
    assert "spend_cut" in by_lever, result
    cut = by_lever["spend_cut"]
    assert cut["exact"] is True
    # The suggested cut passes, and half a percent less does not: it is the smallest on the grid.
    assert _passes(config, case, [(_lever("spend_cut"), cut["value"])])
    smaller = round(cut["value"] - SPEND_CUT_STEP, 6)
    if smaller > 0:
        assert not _passes(config, case, [(_lever("spend_cut"), smaller)])
    assert "Cut base spending by" in cut["text"]


def test_every_suggestion_passes_when_rerun(config, facility):
    case, result, _ = facility
    for s in result["suggestions"]:
        assert _passes(config, case, [(_lever(s["lever"]), s["value"])]), s


def test_suggestions_are_ordered_smallest_change_first(facility):
    _, result, _ = facility
    sizes = [s["size"] for s in result["suggestions"]]
    assert sizes == sorted(sizes)


def test_the_plan_is_never_changed(config, facility):
    _, result, snapshot = facility
    assert pickle.dumps(config) == snapshot
    assert result["note"] == NOT_APPLIED_NOTE


def test_a_passing_stress_needs_one_run_and_no_suggestions(config):
    result = suggest_remediations(config, StressCase("No stress"))
    assert result == {**result, "fails": False, "suggestions": [], "runs": 1}


def test_any_lever_and_any_case_can_be_plugged_in(config):
    """A lever that cannot help is reported as not enough, and the combined check runs."""
    case = _ltc_case(config, 400000, 10, 75, "Huge")
    noop = Lever("noop", "Do nothing", lambda c: (True, ""), lambda c: [1, 2], lambda c2, v: None,
                 lambda c, v: f"Nothing {v}.")
    noop2 = Lever("noop2", "Still nothing", lambda c: (True, ""), lambda c: [1], lambda c2, v: None,
                  lambda c, v: "Nothing.")
    off = Lever("off", "Not here", lambda c: (False, "Does not apply."), lambda c: [1],
                lambda c2, v: None, lambda c, v: "")
    result = suggest_remediations(config, case, levers=[noop, noop2, off])
    assert result["suggestions"] == []
    reasons = {u["lever"]: u["reason"] for u in result["unavailable"]}
    assert reasons["off"] == "Does not apply."
    assert reasons["noop"].startswith("Not enough on its own")
    assert result["combined"] == {"passes": False, "text": "Nothing 2. Nothing."}
    # base run + one max run per searchable lever + the combined run
    assert result["runs"] == 4


def test_run_budget_bounds_the_search(config):
    case = _ltc_case(config, 110000, 5, 85, "Facility")
    result = suggest_remediations(config, case, levers=[_lever("spend_cut")], max_runs=4)
    assert result["runs"] <= 4
    (cut,) = result["suggestions"]
    assert cut["exact"] is False
    assert _passes(config, case, [(_lever("spend_cut"), cut["value"])])


def test_retire_later_is_offered_only_with_earned_income(config):
    lever = _lever("retire_later")
    assert lever.available(config)[0] is (float(config.get("earned") or 0) > 0)
    retired = copy.copy(config)
    retired["earned"] = 0.0
    assert lever.available(retired) == (
        False, "No earned income in the plan, so there is no retirement date to move.")


def test_social_security_delay_stops_at_seventy(config):
    lever = _lever("delay_social_security")
    c = copy.copy(config)
    c["h_ss_claim_age"], c["w_ss_claim_age"] = 68, 70
    assert lever.candidates(c) == [1, 2]
    c2 = dict(c)
    lever.apply(c2, 2)
    assert (c2["h_ss_claim_age"], c2["w_ss_claim_age"]) == (70, 70)
    c["h_ss_claim_age"] = 70
    assert lever.available(c)[0] is False


def test_suggest_for_failing_caps_the_cases(config):
    cases = [StressCase("A"), StressCase("B"), StressCase("C")]
    out = suggest_for_failing(config, cases, max_cases=2)
    assert [r["stress"] for r in out["results"]] == ["A", "B"]
    assert out["skipped"] == ["C"]


def test_ltc_sheet_shows_suggested_fixes_for_failing_scenarios(config):
    from openpyxl import Workbook

    from src.reporting.sheets_stress import build_sheet_ltc_stress
    from src.planning_engines import project

    rows = project(config)
    ws = Workbook().active
    build_sheet_ltc_stress(ws, config, rows)
    texts = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value is not None]
    assert "Suggested Fixes for Failing Scenarios (not applied to the plan)" in texts
    assert NOT_APPLIED_NOTE in texts
    assert any(t.startswith("Cut base spending by") for t in texts)


def test_divorce_sheet_shows_suggested_fixes_when_the_split_fails(config):
    from openpyxl import Workbook

    from src.planning_engines import project
    from src.reporting.sheets_stress import build_sheet_divorce_qdro_stress

    c = dict(config)
    c["scen_divorce_yr"] = int(project(config)[0]["year"]) + 1
    c["scen_divorce_split_pct"] = 0.95
    ws = Workbook().active
    build_sheet_divorce_qdro_stress(ws, c, project(c))
    texts = [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value is not None]
    assert "NO" in texts, "the 95% split should fail the plan for this test to mean anything"
    assert "Suggested Fixes for Failing Scenarios (not applied to the plan)" in texts
    assert NOT_APPLIED_NOTE in texts
    assert any(t.startswith("Asset Split Detail") for t in texts)
