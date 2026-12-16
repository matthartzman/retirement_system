"""W3-07 / V-F7 (system review 2026-12-14, FIN-07): Financial Insight prices the tax on gains realized this year as the
tax with the gains minus the tax without them, after the standard and senior deductions, with taxable Social Security
recomputed. Before, the gains were stacked on gross income with no deduction.

All cases: married filing jointly, both aged 66, tax year 2026, federal bands at the plan's values (2026 standard
deduction $32,200 + 2 x $1,650 = $35,500, senior deduction 2 x $6,000 below $150,000 of MAGI, 0% long-term band to $98,900)."""
from __future__ import annotations

from datetime import date

import pytest

from financial_trends_reporter import realized_tax_line as rtl
from src.realized_income_stack import n_over_65, plan_income_stack
from src.realized_tax import incremental_gain_tax, net_realized_year, realized_gain_tax
from tests.test_realized_income_stack_unit import RETIRED

C = {"state": "Texas", "brk_inf": 0.02, "filing_status": "MFJ", "model_niit": True, "ltcg_0_top": 98900, "ltcg_15_top": 613700}


def _lt(gain):
    return net_realized_year(0.0, gain)


def _tax(gain, other, ss=0.0):
    return incremental_gain_tax(C, _lt(gain), year=2026, other_income=other, social_security=ss, n_over_65=2)


def test_pension_90k_with_50k_of_long_term_gains_owes_no_federal_tax_on_them():
    # AGI 140,000 - 47,500 of deductions = 92,500 taxable: 42,500 ordinary, then all 50,000 of gains under the 0% top.
    assert _tax(50000.0, 90000.0)["total"] == 0.0
    # The old pricing stacked the gains on 90,000 of gross income: 41,100 of them over the 0% top at 15%.
    assert realized_gain_tax(C, _lt(50000.0), year=2026, ordinary_income=90000.0, magi=90000.0)["total"] == pytest.approx(6165.0)


def test_pension_60k_with_40k_of_gains_owes_nothing_either():
    assert _tax(40000.0, 60000.0)["total"] == 0.0
    assert realized_gain_tax(C, _lt(40000.0), year=2026, ordinary_income=60000.0, magi=60000.0)["total"] == pytest.approx(165.0)


def test_social_security_torpedo_charges_the_benefit_the_gains_make_taxable():
    # Without the gains: provisional income 60,000, taxable SS 19,600, AGI 59,600, taxable 12,100 -> 1,210.
    # With 30,000 of gains: taxable SS rises to the 34,000 cap, AGI 104,000, taxable 56,500 of which 26,500 ordinary
    # (2,480 + 1,700 x 12% = 2,684) and 30,000 of gains at 0%. The gains themselves are untaxed; the benefit is not.
    t = _tax(30000.0, 40000.0, ss=40000.0)
    assert t["ltcg_tax"] == 0.0 and t["ordinary_tax"] == pytest.approx(1474.0) and t["total"] == pytest.approx(1474.0)


def test_gains_that_phase_out_the_senior_deduction_pay_for_it():
    # 150,000 of pension leaves the full 12,000 senior deduction; 50,000 of gains phase out 6% x 50,000 = 3,000 of it,
    # so 3,000 more of the ordinary income is taxed at 22% on top of the gains' own 15%.
    base = _tax(50000.0, 150000.0)
    no_bonus = incremental_gain_tax(C, _lt(50000.0), year=2029, other_income=150000.0, n_over_65=2)   # deduction ended
    assert base["ordinary_tax"] == pytest.approx(3000.0 * 0.22) and no_bonus["ordinary_tax"] == pytest.approx(0.0, abs=0.01)


def test_a_deducted_loss_is_a_saving_after_the_deduction_too():
    t = incremental_gain_tax(C, net_realized_year(-5000.0, 0.0), year=2026, other_income=120000.0, n_over_65=2)
    assert t["ordinary_tax"] == pytest.approx(-3000.0 * 0.12) and t["total"] == t["ordinary_tax"]


def test_age_count_follows_birth_years_and_deaths():
    c = {"h_dob_yr": 1960, "w_dob_yr": 1962}
    assert (n_over_65(c, 2024), n_over_65(c, 2026), n_over_65(c, 2027)) == (0, 1, 2)
    assert n_over_65(c, 2027, h_alive=False) == 1 and n_over_65({}, 2026) == 0


def test_the_trends_line_prices_the_plan_stack_after_deductions():
    cfg = {**RETIRED, "w_dob_yr": 1960}
    stack = plan_income_stack(cfg, 2026)
    assert (stack["other_income"], stack["n_over_65"]) == (60000.0, 2)
    sale = {"sale_date": "2026-09-01", "tax_class": "taxable", "gain": 30000.0, "holding_period": "long", "status": "confirmed"}
    out = rtl.line(cfg, [sale], [], date(2026, 10, 27), ordinary_income=10000.0)
    want = incremental_gain_tax(cfg, _lt(30000.0), year=2026, other_income=60000.0, social_security=36000.0, n_over_65=2)
    assert out["method"] == "planner" and out["total"] == round(want["total"], 2) and out["ordinary_income"] == 90600.0
    old = realized_gain_tax(cfg, _lt(30000.0), year=2026, ordinary_income=90600.0, magi=90600.0)
    assert out["total"] < old["total"]
    assert "after the standard and senior deductions" in out["income_note"]
