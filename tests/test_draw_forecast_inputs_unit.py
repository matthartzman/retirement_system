"""Draw Forecast rule inputs (design sections 6.1 to 6.3): the facts derived from engine rows and plan data, and
the rules they drive."""
import pytest

from src.draw_forecast import assert_matches_engine, build_draw_forecast
from src.draw_plan_facts import derive_plan_facts
from src.draw_timing import schedule_year, simulate_floor_trigger, year_needs

HOLDINGS = {
    "Joint": {"name": "Joint brokerage", "type": "taxable", "member": "member_1", "acct_type": "trust",
              "classes": {"US Equity": {"VTI": 500000.0}}},
    "IRA": {"name": "IRA", "type": "pretax", "member": "member_1", "acct_type": "traditional_ira",
            "classes": {"Bonds": {"BND": 500000.0}}},
    "K": {"name": "401k", "type": "pretax", "member": "member_1", "acct_type": "401k",
          "classes": {"Bonds": {"BND": 100000.0}}},
    "IRA2": {"name": "IRA two", "type": "pretax", "member": "member_2", "acct_type": "traditional_ira",
             "classes": {"Bonds": {"BND": 100000.0}}},
    "Roth": {"name": "Roth", "type": "roth", "member": "member_1", "acct_type": "roth_ira",
             "classes": {"US Equity": {"VTI": 100000.0}}},
}


def _row(year, wd, **kw):
    return {"year": year, "_account_withdrawals": wd, **kw}


def _facts(rows, lot_events=(), **kw):
    return derive_plan_facts(rows, list(lot_events), HOLDINGS, **kw)


# ---- estimated tax payments --------------------------------------------------------

def test_estimated_tax_is_the_total_tax_less_payroll_irmaa_and_wage_withholding():
    rows = [_row(2027, {"Joint": 90000.0}, total_tax=46000.0, payroll_tax=4000.0, irmaa=2000.0,
                 earned=50000.0, gross_income=200000.0)]
    # 40,000 of income tax, a quarter of it withheld from wages: 30,000 estimated, 7,500 a quarter.
    assert _facts(rows)["dated_outflows"][2027] == {1: 7500.0, 4: 7500.0, 6: 7500.0, 9: 7500.0}


def test_january_payment_belongs_to_the_prior_year():
    rows = [_row(2027, {}, total_tax=40000.0), _row(2028, {}, total_tax=8000.0)]
    out = _facts(rows)["dated_outflows"]
    assert out[2028] == {1: 10000.0, 4: 2000.0, 6: 2000.0, 9: 2000.0}


def test_pension_withholding_reduces_the_estimate_only_while_the_stream_pays():
    rows = [_row(2027, {}, total_tax=24000.0, pension=0.0), _row(2028, {}, total_tax=24000.0, pension=30000.0)]
    out = _facts(rows, withholding=[{"first_yr": 2028, "monthly": 500.0}])["dated_outflows"]
    assert out[2027][4] == 6000.0
    assert out[2028][4] == 4500.0


def test_no_estimated_tax_means_no_dated_outflows():
    assert 2027 not in _facts([_row(2027, {}, total_tax=0.0)])["dated_outflows"]


def test_dated_outflows_before_the_first_need_month_are_dropped():
    needs = year_needs(_row(2027, {"Joint": 12000.0}), first_month=7, dated={4: 6000.0, 9: 3000.0})
    assert needs[:6] == [0.0] * 6
    assert needs[8] == pytest.approx(4500.0) and sum(needs) == pytest.approx(12000.0)


# ---- QCD ---------------------------------------------------------------------------

def test_qcd_is_split_over_the_member_accounts_that_owe_the_rmd():
    rows = [_row(2027, {"IRA": 30000.0, "K": 10000.0, "IRA2": 5000.0},
                 _rmd_by_account={"IRA": 30000.0, "K": 10000.0, "IRA2": 5000.0}, h_qcd_yr=8000.0, w_qcd_yr=1000.0)]
    assert _facts(rows)["qcd"][2027] == {"IRA": 8000.0, "IRA2": 1000.0}  # a 401(k) cannot make a QCD


def test_qcd_does_not_count_as_cash_and_does_not_fill_a_trigger():
    budgets = [{"account": "IRA", "type": "pretax", "budget": 8000.0, "rmd": 8000.0}]
    out = schedule_year([{"month": "2027-02", "amount": 5000.0, "reason": "cash_floor"}], budgets,
                        {"year": 2027, "qcd": {"IRA": 3000.0}})
    assert [(d["month"], d["rule"], d["amount"]) for d in out] == [
        ("2027-02", "qcd", 3000.0), ("2027-02", "rmd", 5000.0)]


def test_qcd_is_left_out_of_the_monthly_cash_need():
    rows = [_row(2027, {"IRA": 20000.0}, _rmd_by_account={"IRA": 20000.0}, h_qcd_yr=8000.0)]
    r = _build(rows, as_of="2027-01-05", plan_facts=_facts(rows), settings={"window_months": 12})
    assert sum(m["need"] for m in r["months"]) == pytest.approx(12000.0)
    assert r["months"][-1]["cash_end"] == pytest.approx(0.0, abs=0.01)
    assert_matches_engine(r, rows)


# ---- first RMD ---------------------------------------------------------------------

def test_first_rmd_is_flagged_only_in_the_first_rmd_year():
    rows = [_row(y, {"IRA": 9000.0}, _rmd_by_account={"IRA": 9000.0}) for y in (2027, 2028)]
    facts = _facts(rows, first_rmd_year={"member_1": 2027})
    r = _build(rows, as_of="2027-01-05", plan_facts=facts)
    flagged = {m["month"][:4] for m in r["months"] for d in m["draws"] if any("April 1" in f for f in d["flags"])}
    assert flagged == {"2027"}


# ---- Roth ordering -----------------------------------------------------------------

def test_roth_contributions_used_in_earlier_years_are_not_counted_twice():
    rows = [_row(2027, {"Roth": 6000.0}), _row(2028, {"Roth": 6000.0})]
    holdings = {**HOLDINGS, "Roth": {**HOLDINGS["Roth"], "contributions": 6000.0, "five_year_date": "2031-01-01"}}
    r = _build(rows, as_of="2027-01-05", holdings=holdings)
    flagged = {m["month"][:4] for m in r["months"] for d in m["draws"] if any("earnings" in f for f in d["flags"])}
    assert flagged == {"2028"}


def test_roth_with_a_five_year_date_but_no_basis_asks_for_the_basis():
    budgets = [{"account": "Roth", "type": "roth", "budget": 1000.0, "contributions": None,
                "five_year_date": "2030-01-01"}]
    out = schedule_year([{"month": "2027-03", "amount": 1000.0}], budgets, {"year": 2027})
    assert out[0]["flags"] == ["before the 5-year date (2030-01-01): enter the contribution basis "
                               "to see whether earnings are drawn"]


# ---- early-withdrawal exemptions ---------------------------------------------------

def test_rule_of_55_exempts_employer_plans_only_from_the_separation_year():
    rows = [_row(y, {"IRA": 1000.0, "K": 1000.0}) for y in (2026, 2027)]
    out = _facts(rows, exceptions={"member_1": {"separation_year": 2027}}, birth_years={"member_1": 1970})
    assert out["early_exempt"] == {2027: ["K"]}


def test_rule_of_55_needs_separation_at_55_or_later():
    rows = [_row(2027, {"K": 1000.0})]
    out = _facts(rows, exceptions={"member_1": {"separation_year": 2027}}, birth_years={"member_1": 1975})
    assert out["early_exempt"] == {}


def test_disability_and_sepp_exemptions():
    rows = [_row(2027, {"IRA": 1000.0, "IRA2": 5000.0})]
    ex = {"member_1": {"disability_year": 2027}, "member_2": {"sepp_year": 2027, "sepp_amount": 4000.0}}
    assert _facts(rows, exceptions=ex)["early_exempt"] == {2027: ["IRA"]}
    ex["member_2"]["sepp_amount"] = 5000.0
    assert _facts(rows, exceptions=ex)["early_exempt"] == {2027: ["IRA", "IRA2"]}


def test_an_exempt_account_is_neither_moved_nor_flagged_before_59_half():
    budgets = [{"account": "K", "type": "pretax", "budget": 1000.0, "member": "m", "early_exempt": True}]
    out = schedule_year([{"month": "2027-01", "amount": 1000.0}], budgets,
                        {"year": 2027, "birth_dates": {"m": "1967-09-10"}})
    assert out[0]["month"] == "2027-01" and not out[0]["flags"]


# ---- harvests ----------------------------------------------------------------------

def test_harvest_amounts_come_from_the_lot_sales_by_account():
    events = [{"year": 2027, "acct": "Joint", "amount": 3000.0, "gain": 900.0, "reason": "gain_harvest"},
              {"year": 2027, "acct": "Joint", "amount": 2000.0, "gain": -400.0, "reason": "tlh"}]
    out = _facts([_row(2027, {}, gain_harvest_realized=900.0, tlh_harvested_loss=400.0)], events)
    assert out["gain_harvest"] == {2027: {"Joint": 3000.0}}
    assert out["tlh"] == {2027: {"Joint": 2000.0}}
    assert out["harvest_basis"] == {}


def test_without_lot_sales_harvest_totals_come_from_the_row():
    out = _facts([_row(2027, {}, gain_harvest_realized=900.0, tlh_harvested_loss=400.0)])
    assert out["gain_harvest"] == {2027: {"": 900.0}}
    assert out["tlh"] == {2027: {"": 400.0}}
    assert out["harvest_basis"] == {2027: ["gain_harvest", "tlh"]}


def test_harvests_reach_the_months_and_the_years():
    rows = [_row(2027, {"Joint": 6000.0}, gain_harvest_realized=900.0, tlh_harvested_loss=400.0)]
    r = _build(rows, as_of="2027-01-05", plan_facts=_facts(rows))
    dec = next(m for m in r["months"] if m["month"] == "2027-12")
    gh = next(o for o in dec["other"] if o["rule"] == "gain_harvest")
    assert gh["account"] is None and gh["amount"] == 900.0
    assert any("gain realized" in f for f in gh["flags"])
    assert {o["rule"] for o in r["years"][0]["other"]} == {"gain_harvest", "tlh"}


def test_a_roth_conversion_names_its_source_accounts():
    rows = [_row(2027, {"Joint": 6000.0}, roth_conv=5000.0, roth_conv_src="IRA $5,000 to Roth",
                 _conversion_by_source={"IRA": 3000.0, "K": 2000.0})]
    r = _build(rows, as_of="2027-01-05")
    assert [o["account"] for o in r["years"][0]["other"]] == ["IRA and 401k"]


# ---- cover months ------------------------------------------------------------------

def test_cover_of_one_month_draws_only_that_months_need():
    months = [f"2027-{m:02d}" for m in range(1, 7)]
    one = simulate_floor_trigger([1000.0] * 7, 0.0, 0.0, 1, months=months)
    two = simulate_floor_trigger([1000.0] * 7, 0.0, 0.0, 2, months=months)
    assert [t["amount"] for t in one] == [1000.0] * 6
    assert two[0]["amount"] == 2000.0
    assert one[0]["reason"] == "this_month" and two[0]["reason"] == "look_ahead"


# ---- unfunded draws ----------------------------------------------------------------

def test_a_draw_with_no_budget_left_is_reported():
    rows = [_row(2027, {"Joint": 12000.0})]
    r = _build(rows, as_of="2027-01-05", settings={"window_months": 12, "floor": 6000.0})
    jan = r["months"][0]
    assert sum(d["amount"] for d in jan["draws"]) == pytest.approx(9000.0)
    short = [u for m in r["months"] for u in m["unfunded"]]
    assert short and all(u["flags"] == ["plan has no more draws budgeted this year"] for u in short)
    assert r["years"][0]["unfunded"] == pytest.approx(sum(u["amount"] for u in short))
    assert any("no more draws budgeted" in n for n in r["notices"])
    assert_matches_engine(r, rows)


def test_a_shortfall_that_is_only_rounding_is_not_reported():
    budgets = [{"account": "A", "type": "taxable", "budget": 1900.0}]
    out = schedule_year([{"month": "2027-02", "amount": 2000.0}], budgets, {"year": 2027})
    assert all(d["type"] != "unfunded" for d in out)


# ---- birth day ---------------------------------------------------------------------

@pytest.mark.parametrize("birth, month, day", [("1967-09-10", "2027-03", "2027-03-10"),
                                                ("1967-08-31", "2027-03", "2027-03-01"),
                                                ("1967-08-28", "2027-02", "2027-02-28")])
def test_59_half_uses_the_real_birth_day(birth, month, day):
    budgets = [{"account": "IRA", "type": "pretax", "budget": 1000.0, "member": "m"}]
    out = schedule_year([{"month": "2027-01", "amount": 1000.0}], budgets,
                        {"year": 2027, "birth_dates": {"m": birth}})
    assert out[0]["month"] == month and any(day in f for f in out[0]["flags"])


def test_a_draw_already_in_the_59_half_month_says_which_day():
    budgets = [{"account": "IRA", "type": "pretax", "budget": 1000.0, "member": "m"}]
    out = schedule_year([{"month": "2027-03", "amount": 1000.0}], budgets,
                        {"year": 2027, "birth_dates": {"m": "1967-09-10"}})
    assert out[0]["flags"] == ["take it on or after 2027-03-10, when the member reaches 59½"]


def _build(rows, as_of, holdings=None, plan_facts=None, settings=None):
    return build_draw_forecast(rows, [], holdings or HOLDINGS, None, {"balance": 0.0}, None,
                               {"member_1": "1950-01-01", "member_2": "1950-01-01"},
                               {"account_import": True, "qcd_giving": True},
                               {"window_months": 24, "cover_months": 3, "floor": 0.0, **(settings or {})},
                               as_of, plan_facts=plan_facts)

# --- income and retirement start months (design 6.1) -----------------------------------------

def test_a_stream_starting_mid_year_leaves_more_need_before_it_starts():
    from src.draw_timing import year_needs
    row = {"_account_withdrawals": {"a": 12000.0}}
    needs = year_needs(row, starts=[{"amount": 6000.0, "month": 7}])
    assert needs == [1500.0] * 6 + [500.0] * 6


def test_a_large_late_stream_never_makes_a_month_negative_and_the_total_holds():
    from src.draw_timing import year_needs
    row = {"_account_withdrawals": {"a": 1200.0}}
    needs = year_needs(row, starts=[{"amount": 24000.0, "month": 7}])
    assert min(needs) >= 0.0 and needs[6:] == [0.0] * 6
    assert round(sum(needs), 2) == 1200.0


def test_monthly_need_reads_the_start_months_for_each_year():
    from src.draw_timing import monthly_need
    rows = {2027: {"_account_withdrawals": {"a": 12000.0}}}
    needs = monthly_need(rows, {"income_starts": {2027: [{"amount": 6000.0, "month": 7}]}}, ["2027-06", "2027-07"])
    assert needs[:2] == [1500.0, 500.0]


def test_facts_date_each_stream_from_the_rows_first_year_amount():
    from src.draw_plan_facts import derive_plan_facts
    rows = [{"year": 2027, "h_ss": 9000.0, "h_single_ann": 7000.0, "h_qlac_ann": 1000.0},
            {"year": 2028, "h_ss": 18000.0}]
    streams = [{"key": "h_ss", "year": 2027, "month": 7}, {"key": "h_single_ann", "year": 2027, "month": 4,
                                                          "less": "h_qlac_ann"},
               {"key": "w_ss", "year": 2027, "month": 3}, {"key": "h_ss", "year": 2028, "month": 13}]
    facts = derive_plan_facts(rows, [], {}, streams=streams)
    assert facts["income_starts"] == {2027: [{"amount": 9000.0, "month": 7}, {"amount": 6000.0, "month": 4}]}


def test_facts_start_the_retirement_year_need_in_the_retirement_month():
    from src.draw_plan_facts import derive_plan_facts
    rows = [{"year": 2027, "earned": 90000.0}, {"year": 2028}]
    assert derive_plan_facts(rows, [], {}, retirement=(2027, 7))["first_need_month"] == {2027: 7}
    assert derive_plan_facts(rows, [], {}, retirement=(2027, 1))["first_need_month"] == {}
    assert derive_plan_facts(rows, [], {}, retirement=(2028, 7))["first_need_month"] == {}   # no salary that year

# --- a shortfall is not assumed away at the year boundary ------------------------------------

def test_next_years_first_draw_starts_from_the_cash_really_left():
    rows = [_row(2027, {"IRA": 1200.0}), _row(2028, {"IRA": 60000.0})]
    r = _build(rows, as_of="2027-01-05", settings={"window_months": 24, "floor": 5000.0, "cover_months": 3})
    months = {m["month"]: m for m in r["months"]}
    assert months["2027-01"]["unfunded"]                          # 2027 cannot reach the floor
    assert months["2027-12"]["cash_end"] == pytest.approx(0.0, abs=0.01)
    january = months["2028-01"]
    assert sum(d["amount"] for d in january["draws"]) >= 5000.0   # refills the floor from real cash
    assert january["cash_end"] >= 5000.0
    assert_matches_engine(r, rows)
