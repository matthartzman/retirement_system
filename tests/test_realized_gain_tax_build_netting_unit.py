"""W3-07 Option B / V-F7 netting case (system review 2026-12-14, FIN-07, D9): with a current build, Financial Insight
prices this year's realized gains on the build's row for the year, with the ledger gains the build itself seeded
taken out, and the plan's projected sales for the year counted against the sales already made (owner's choice,
2026-12-16: "count sales against the plan").

Same household as the Option A cases: married filing jointly, both 66, 2026, Texas (no state tax)."""
from __future__ import annotations

from datetime import date

import pytest

from financial_trends_reporter import projections, realized_tax_line as rtl
from src.realized_tax import incremental_gain_tax, net_realized_year
from src.reporting.projection_tables import gain_basis_by_year, gain_basis_row, projection_tables_doc
from tests.test_realized_income_stack_unit import RETIRED

CFG = {**RETIRED, "w_dob_yr": 1960}
TODAY = date(2026, 10, 27)


def _sale(gain, term="long"):
    return {"sale_date": "2026-06-05", "tax_class": "taxable", "status": "confirmed", "holding_period": term, "gain": gain}


def _row(*, ira=40000.0, pension=60000.0, ss=36000.0, ss_taxable=30600.0, seed_st=0.0, seed_lt=0.0, home=0.0,
         lot_gain=0.0, stacked=0.0):
    """An engine row as the year loop leaves it: ``agi_ordinary`` holds the seeded short-term gain, the long-term
    line (``sale_cap_gain_in_agi``) holds the seeded long-term gain and any home sale gain, and the cascade's gain
    line (``ltcg_gain``) starts from that sale gain and adds its own lot sales."""
    agi_ord = pension + ira + ss_taxable + seed_st
    sale = home + seed_lt
    row = {"year": 2026, "agi": agi_ord + sale + stacked, "ss_taxable": ss_taxable, "h_ss": ss / 2, "w_ss": ss / 2,
           "ltcg_gain": sale + lot_gain}
    if sale or stacked:
        row["agi_ordinary"] = agi_ord
    if sale:
        row["sale_cap_gain_in_agi"] = sale
    if seed_st:
        row["realized_ledger_ordinary_gain"] = seed_st
    if seed_lt:
        row["realized_ledger_ltcg_gain"] = seed_lt
    return row


def test_the_basis_takes_out_the_seeded_ledger_gains_and_keeps_everything_else():
    b = gain_basis_row(_row(seed_st=4000.0, seed_lt=10000.0, home=25000.0, lot_gain=12000.0, stacked=3000.0))
    assert b == {"ordinary_other": 103000.0,          # pension + IRA draws + the stacked Other Asset gain
                 "social_security": 36000.0, "ltcg_other": 25000.0, "projected_sale_gain": 12000.0,
                 "ledger_ordinary_seeded": 4000.0, "ledger_ltcg_seeded": 10000.0}
    assert gain_basis_by_year([_row(), {"year": None}]) == {"2026": gain_basis_row(_row())}


def test_netting_a_build_that_seeded_the_same_ledger_gains_changes_nothing():
    sales = [_sale(4000.0, "short"), _sale(10000.0, "long")]
    before = gain_basis_row(_row())                                   # built before the sales
    after = gain_basis_row(_row(seed_st=4000.0, seed_lt=10000.0))     # rebuilt after them
    a = rtl.line(CFG, sales, [], TODAY, build_basis=before)
    b = rtl.line(CFG, sales, [], TODAY, build_basis=after)
    assert a["method"] == b["method"] == "planner_build"
    assert a["total"] == b["total"] and a["total"] > 0


def test_the_build_includes_ira_draws_that_the_option_a_stack_leaves_out():
    sales = [_sale(30000.0)]
    a = rtl.line(CFG, sales, [], TODAY)
    b = rtl.line(CFG, sales, [], TODAY, build_basis=gain_basis_row(_row(ira=40000.0)))
    want = incremental_gain_tax(CFG, net_realized_year(0.0, 30000.0), year=2026, other_income=100000.0,
                                social_security=36000.0, n_over_65=2)
    assert a["method"] == "planner" and b["method"] == "planner_build"
    assert b["total"] == round(want["total"], 2) and b["total"] > a["total"]
    assert b["income_components"] is None and "latest build" in b["income_note"]


def test_projected_sales_count_against_the_sales_already_made():
    basis = gain_basis_row(_row(ira=0.0, ss=0.0, ss_taxable=0.0, pension=90000.0, lot_gain=50000.0))
    early = rtl.line(CFG, [_sale(10000.0)], [], TODAY, build_basis=basis)
    want = incremental_gain_tax(CFG, net_realized_year(0.0, 10000.0), year=2026, other_income=90000.0, n_over_65=2,
                                base_ltcg=40000.0)
    assert early["build_basis"]["projected_sale_gain_remaining"] == 40000.0
    assert early["total"] == round(want["total"], 2)
    # Once the sales reach the projection none of it is left below them: 50,000 sold is priced as Option A prices it.
    late = rtl.line(CFG, [_sale(50000.0)], [], TODAY, build_basis=basis)
    assert late["build_basis"]["projected_sale_gain_remaining"] == 0.0 and late["total"] == 0.0
    # Sales beyond the plan's pay for the band the plan's own sales would have used.
    over = rtl.line(CFG, [_sale(80000.0)], [], TODAY, build_basis=basis)
    assert over["build_basis"]["projected_sale_gain_remaining"] == 0.0 and over["total"] > 0


def test_base_gains_sit_under_the_new_gains_in_the_bands():
    # 90,000 pension, 47,500 of deductions: 42,500 ordinary taxable, and 50,000 of base gain at 0% up to 92,500.
    # With 20,000 more: MAGI 160,000 phases out 6% x 10,000 = 600 of the senior deduction, so ordinary taxable is
    # 43,100 (600 more at 12% = 72) and the 70,000 of gain runs to 113,100: 14,200 over the 0% top at 15% = 2,130.
    t = incremental_gain_tax(CFG, net_realized_year(0.0, 20000.0), year=2026, other_income=90000.0, n_over_65=2,
                             base_ltcg=50000.0)
    assert t["ltcg_tax"] == pytest.approx(14200.0 * 0.15) and t["ordinary_tax"] == pytest.approx(600.0 * 0.12)
    assert incremental_gain_tax(CFG, net_realized_year(0.0, 20000.0), year=2026, other_income=90000.0,
                                n_over_65=2)["total"] == 0.0


def test_a_malformed_basis_falls_back_to_the_plan_stack():
    out = rtl.line(CFG, [_sale(30000.0)], [], TODAY, build_basis={"ordinary_other": "x"})
    assert out["method"] == "planner" and out["build_basis"] is None


def test_the_reporter_uses_the_basis_only_from_a_current_build(monkeypatch, tmp_path):
    doc = projection_tables_doc({}, {}, build_id="b", built_at="t", owners=[], gain_basis={"2026": gain_basis_row(_row())})
    monkeypatch.setattr(projections, "load", lambda _d: {**doc, "plan_changed": False})
    assert projections.gain_basis_by_year(tmp_path)["2026"]["ordinary_other"] == 100000.0
    monkeypatch.setattr(projections, "load", lambda _d: {**doc, "plan_changed": True})
    assert projections.gain_basis_by_year(tmp_path) is None
    monkeypatch.setattr(projections, "load", lambda _d: {"missing": True})
    assert projections.gain_basis_by_year(tmp_path) is None
    assert "gain_basis" not in projection_tables_doc({}, {}, build_id="b", built_at="t", owners=[])


def test_a_real_build_seeded_with_the_ledger_nets_back_to_the_unseeded_one():
    """The engine end to end: a build run after the sales seeded them, and one run before, give the same basis."""
    import os

    os.environ.setdefault("RETIREMENT_SYSTEM_DISABLE_LIVE_PRICE_PROVIDERS", "1")
    from tests.test_realized_seed_engine_unit import run, seed

    plain, seeded = gain_basis_row(run(with_key=False)[0]), gain_basis_row(run(seed(og=4000.0, lg=10000.0))[0])
    assert (seeded["ledger_ordinary_seeded"], seeded["ledger_ltcg_seeded"]) == (4000.0, 10000.0)
    keep = ("ordinary_other", "social_security", "ltcg_other", "projected_sale_gain")
    assert {k: seeded[k] for k in keep} == {k: plain[k] for k in keep}
