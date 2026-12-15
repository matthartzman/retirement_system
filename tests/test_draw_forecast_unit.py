"""Unit tests for src/draw_forecast.py (Draw Forecast design sections 8.1 and 13.2)."""
import copy

import pytest

from src.draw_forecast import assert_matches_engine, build_draw_forecast, readiness

AS_OF = "2026-12-02"


def _rows():
    spec = {2026: (1000.0, 500.0), 2027: (24000.0, 12000.0), 2028: (30000.0, 6000.0),
            2029: (20000.0, 10000.0), 2030: (20000.0, 10000.0)}
    rows = []
    for i, (y, (j, ira)) in enumerate(spec.items()):
        g = 1.05 ** i
        rows.append({"year": y, "_account_withdrawals": {"Joint": j, "IRA": ira},
                     "_rmd_by_account": {}, "_account_opening": {"Joint": 100000.0 * g, "IRA": 80000.0 * g}})
    return rows


HOLDINGS = {
    "Joint": {"name": "Joint brokerage", "type": "taxable", "member": "h", "lot_coverage": 1.0,
              "classes": {"US Equity": {"VTI": 80000.0}, "Bonds": {"BND": 20000.0}}},
    "IRA": {"name": "Husband IRA", "type": "pretax", "member": "h",
            "classes": {"Cash": {"MMF": 5000.0}, "US Equity": {"VTI": 50000.0}, "Bonds": {"BND": 25000.0}}},
}
EVENTS = [
    {"year": 2027, "acct": "Joint", "symbol": "VTI", "purchase_date": "2015-02-02", "amount": 20000.0,
     "basis": 8000.0, "gain": 12000.0, "long_term": True, "reason": "withdrawal"},
    {"year": 2027, "acct": "Joint", "symbol": "BND", "purchase_date": "2016-03-03", "amount": 4000.0,
     "basis": 3500.0, "gain": 500.0, "long_term": True, "reason": "withdrawal"},
    {"year": 2028, "acct": "Joint", "symbol": "VTI", "purchase_date": "2015-02-02", "amount": 30000.0,
     "basis": 12000.0, "gain": 18000.0, "long_term": True, "reason": "withdrawal"},
]
TARGETS = {"US Equity": 0.5, "Bonds": 0.5}
MEMBERS = {"h": "1960-05-05"}
FEATURES = {"account_import": True, "qcd_giving": True}
SETTINGS = {"window_months": 24, "cover_months": 3, "floor": 2000.0}
CASH = {"balance": 3000.0}


def _build(**over):
    kw = dict(rows=_rows(), lot_events=EVENTS, holdings=HOLDINGS, targets=TARGETS, cash=CASH, ytd=None,
              members=MEMBERS, features=FEATURES, settings=SETTINGS, as_of=AS_OF)
    kw.update(over)
    return build_draw_forecast(**kw)


def test_result_shape():
    r = _build()
    assert r["schema"] == "draw_forecast_v1" and r["as_of"] == AS_OF
    assert set(r) >= {"snapshot", "settings", "readiness", "months", "years", "current_year", "notices",
                      "limitations"}
    assert r["settings"] == {"window_months": 24, "cover_months": 3, "floor": 2000.0}
    assert r["snapshot"]["first_year"] == 2026
    assert r["readiness"]["ready"] is True
    m = r["months"][0]
    assert set(m) >= {"month", "cash_start", "need", "draws", "cash_end"}


def test_window_is_24_months_from_the_as_of_month_and_crosses_three_years():
    r = _build()
    months = [m["month"] for m in r["months"]]
    assert months[0] == "2026-12" and months[-1] == "2028-11" and len(months) == 24
    assert {m[:4] for m in months} == {"2026", "2027", "2028"}


@pytest.mark.parametrize("n", [6, 36])
def test_window_settings(n):
    r = _build(settings={**SETTINGS, "window_months": n})
    assert len(r["months"]) == n


def test_invariant_scheduled_draws_equal_engine_per_year_and_account():
    r = _build()
    assert_matches_engine(r, _rows())
    by_year = {y["year"]: y["by_account"] for y in r["years"]}
    assert by_year[2027]["Joint brokerage"] == pytest.approx(24000.0, abs=0.01)
    assert by_year[2027]["Husband IRA"] == pytest.approx(12000.0, abs=0.01)
    assert sorted(by_year) == [2026, 2027, 2028, 2029, 2030]


def test_invariant_check_catches_a_changed_amount():
    r = _build()
    bad = copy.deepcopy(r)
    bad["years"][1]["by_account_id"]["Joint"] += 0.05
    with pytest.raises(AssertionError):
        assert_matches_engine(bad, _rows())
    rows = _rows()
    rows[1]["_account_withdrawals"]["IRA"] += 1.0
    with pytest.raises(AssertionError):
        assert_matches_engine(r, rows)


def test_invariant_holds_with_year_to_date_and_every_window_setting():
    for n in (6, 12, 24, 36):
        r = _build(ytd={"Joint": 400.0, "IRA": 100.0}, settings={**SETTINGS, "window_months": n})
        assert_matches_engine(r, _rows())


def test_current_year_planned_withdrawn_remaining():
    r = _build(ytd={"Joint": 400.0, "IRA": 100.0})
    cy = r["current_year"]
    assert cy["planned"] == {"Joint brokerage": 1000.0, "Husband IRA": 500.0}
    assert cy["withdrawn_ytd"] == {"Joint brokerage": 400.0, "Husband IRA": 100.0}
    assert cy["remaining"] == {"Joint brokerage": 600.0, "Husband IRA": 400.0}


def test_current_year_without_ytd_shows_planned_only_and_a_notice():
    r = _build(ytd=None, features={**FEATURES, "account_import": False})
    assert r["current_year"]["withdrawn_ytd"] is None and r["current_year"]["remaining"] is None
    assert any("year-to-date" in n.lower() for n in r["notices"])


def test_draws_carry_the_engines_reason_and_trigger_and_taxable_lots():
    r = _build()
    draws = [d for m in r["months"] for d in m["draws"]]
    assert draws
    taxable = [d for m in r["months"] if m["month"].startswith("2027") for d in m["draws"]
               if d["type"] == "taxable"]
    assert taxable
    d = taxable[0]
    assert d["rule"] in ("cascade_priority", "year_end_remainder")
    assert "reason" in d and d["reason"]
    assert d["assets"] and {"symbol", "purchase_date", "amount", "est_gain", "long_term"} <= set(d["assets"][0])
    # HIFO long-term first: the engine's first lot (VTI) comes first.
    assert d["assets"][0]["symbol"] == "VTI"


def test_lot_amounts_per_account_and_year_add_up_to_the_draws():
    r = _build()
    total = 0.0
    for m in r["months"]:
        if not m["month"].startswith("2027"):
            continue
        for d in m["draws"]:
            if d["type"] == "taxable":
                total += sum(a["amount"] for a in d["assets"])
    assert total == pytest.approx(24000.0, abs=0.02)


def test_realized_gain_by_year_for_taxable_accounts():
    r = _build()
    y27 = next(y for y in r["years"] if y["year"] == 2027)
    assert y27["realized_gain"] == pytest.approx(12500.0)
    assert y27["estimate"] is False
    assert next(y for y in r["years"] if y["year"] == 2030)["estimate"] is True


def test_tax_advantaged_draw_sells_cash_first_then_overweight_class():
    r = _build()
    ira = [d for m in r["months"] if m["month"].startswith("2027") for d in m["draws"] if d["type"] == "pretax"]
    assert ira
    first = ira[0]["assets"][0]
    assert first["asset_class"] == "Cash"


def test_later_years_are_shown_by_asset_class_not_symbol():
    r = _build()
    y29 = next(y for y in r["years"] if y["year"] == 2029)
    assert y29["by_asset_class"]
    assert sum(y29["by_asset_class"].values()) == pytest.approx(
        y29["by_account"]["Husband IRA"], abs=0.01)


def test_no_lot_events_falls_back_to_asset_classes_and_says_so():
    r = _build(lot_events=[])
    assert any(d["key"] == "lot_events" for d in r["readiness"]["degraded"])
    d = next(d for m in r["months"] for d in m["draws"] if d["type"] == "taxable")
    assert d["assets"] and "asset_class" in d["assets"][0]
    assert_matches_engine(r, _rows())


def test_no_targets_degrades_and_splits_pro_rata():
    r = _build(targets=None)
    assert any(d["key"] == "targets" for d in r["readiness"]["degraded"])
    assert_matches_engine(r, _rows())


def test_missing_cash_balance_starts_at_zero_with_a_notice():
    r = _build(cash={"balance": None})
    assert r["months"][0]["cash_start"] == 0.0
    assert any(d["key"] == "cash" for d in r["readiness"]["degraded"])
    assert any("cash balance" in n.lower() for n in r["notices"])


def test_big_april_estimated_tax_pulls_a_draw_into_march():
    rows = _rows()
    r = _build(rows=rows, cash={"balance": 20000.0}, settings={**SETTINGS, "floor": 0.0, "cover_months": 2},
               plan_facts={"dated_outflows": {2027: {4: 20000.0}}})
    mar = next(m for m in r["months"] if m["month"] == "2027-03")
    assert mar["draws"] and any(d["trigger"] == "look_ahead" for d in mar["draws"])


def test_owner_split_and_engine_reason_notices_present_and_no_priority_setting_relied_on():
    r = _build()
    text = " ".join(r["notices"]).lower()
    assert "pro-rata by balance" in text
    assert "rmd" in text and "cascade" in text


def test_limitations_listed():
    assert _build()["limitations"] == ["L1", "L2", "L3", "L4", "L5"]


def test_limitation_text_is_carried_and_l1_follows_lot_growth():
    from src.draw_forecast import LIMITATION_L1_FLAT, LIMITATION_TEXT
    assert _build()["limitation_text"] == LIMITATION_TEXT
    flat = _build(settings={**SETTINGS, "lot_growth": "flat"})["limitation_text"]
    assert flat["L1"] == LIMITATION_L1_FLAT and "understated" in flat["L1"]
    assert "appreciate alike" not in flat["L1"]
    assert {k: v for k, v in flat.items() if k != "L1"} == {k: v for k, v in LIMITATION_TEXT.items() if k != "L1"}


def test_inputs_are_not_mutated_and_output_is_deterministic():
    rows, ev, hold = _rows(), copy.deepcopy(EVENTS), copy.deepcopy(HOLDINGS)
    a = build_draw_forecast(rows, ev, hold, TARGETS, CASH, None, MEMBERS, FEATURES, SETTINGS, AS_OF)
    b = build_draw_forecast(rows, ev, hold, TARGETS, CASH, None, MEMBERS, FEATURES, SETTINGS, AS_OF)
    assert a == b and rows == _rows() and ev == EVENTS and hold == HOLDINGS


def test_all_dollars_are_rounded_to_cents():
    r = _build()
    for m in r["months"]:
        for k in ("cash_start", "need", "cash_end"):
            assert m[k] == round(m[k], 2)
        for d in m["draws"]:
            assert d["amount"] == round(d["amount"], 2)


# ---- readiness -----------------------------------------------------------------------

def _ready(**over):
    kw = dict(rows=_rows(), lot_events=EVENTS, holdings=HOLDINGS, targets=TARGETS, cash=CASH,
              members=MEMBERS, features=FEATURES)
    kw.update(over)
    return readiness(**kw)


def _keys(lst):
    return {d["key"] for d in lst}


def test_readiness_all_present():
    assert _ready() == {"ready": True, "missing": [], "degraded": []}


def test_readiness_no_build_blocks_with_the_page_message():
    out = _ready(rows=[])
    assert out["ready"] is False and "build" in _keys(out["missing"])
    assert "Build the plan to see the draw forecast." in [d["message"] for d in out["missing"]]


def test_readiness_member_birth_dates_block():
    out = _ready(members={})
    assert out["ready"] is False and "birth_dates" in _keys(out["missing"])


def test_readiness_degrades_listed_individually():
    out = _ready(lot_events=[], targets=None, cash={"balance": None},
                 features={"account_import": False, "qcd_giving": False})
    assert out["ready"] is True
    assert _keys(out["degraded"]) >= {"lot_events", "targets", "cash", "account_import", "qcd_giving"}
    msg = {d["key"]: d["message"] for d in out["degraded"]}
    assert msg["lot_events"] == "Build again to see which lots to sell."


def test_readiness_thin_lot_coverage_degrades():
    hold = copy.deepcopy(HOLDINGS)
    hold["Joint"]["lot_coverage"] = 0.05
    assert "holdings_lots" in _keys(_ready(holdings=hold)["degraded"])


def test_lot_events_not_degraded_when_there_are_no_taxable_draws():
    rows = _rows()
    for r in rows:
        r["_account_withdrawals"].pop("Joint")
    assert "lot_events" not in _keys(_ready(rows=rows, lot_events=[])["degraded"])
