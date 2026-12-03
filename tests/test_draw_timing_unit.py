"""Unit tests for src/draw_timing.py (Draw Forecast design section 6)."""
import pytest

from src.draw_timing import monthly_need, schedule_year, simulate_floor_trigger, year_needs


def _row(gap, **extra):
    r = {"_account_withdrawals": {"Joint": gap}}
    r.update(extra)
    return r


def _months(start_year, start_month, n):
    out, y, m = [], start_year, start_month
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


# ---- monthly_need ---------------------------------------------------------------

def test_year_needs_sum_to_the_rows_gap_to_the_cent():
    needs = year_needs(_row(24000.01), first_month=1, dated={4: 6000.0})
    assert len(needs) == 12
    assert round(sum(needs), 2) == 24000.01
    assert needs[3] > needs[2]  # April carries the dated estimated-tax payment


def test_year_needs_start_at_first_need_month():
    needs = year_needs(_row(6000.0), first_month=7)
    assert needs[:6] == [0.0] * 6
    assert needs[6:] == [1000.0] * 6


def test_year_needs_dated_outflows_larger_than_gap_are_scaled_down():
    needs = year_needs(_row(1000.0), first_month=1, dated={4: 5000.0})
    assert round(sum(needs), 2) == 1000.0
    assert needs[3] == pytest.approx(1000.0)


def test_year_needs_zero_gap_is_all_zero():
    assert year_needs(_row(0.0), first_month=1, dated={4: 500.0}) == [0.0] * 12


def test_monthly_need_window_crosses_three_calendar_years_and_each_year_sums():
    rows = {2026: _row(12000.0), 2027: _row(24000.0), 2028: _row(36000.0)}
    months = _months(2026, 12, 24)  # Dec 2026 .. Nov 2028
    needs = monthly_need(rows, {}, months)
    assert len(needs) == 25  # one extra: the look-ahead month
    assert needs[0] == pytest.approx(1000.0)               # Dec 2026
    assert sum(needs[1:13]) == pytest.approx(24000.0)      # all of 2027
    assert sum(needs[13:24]) == pytest.approx(33000.0)     # Jan..Nov 2028
    assert needs[24] == pytest.approx(3000.0)              # look-ahead: Dec 2028


def test_monthly_need_lookahead_reads_next_years_row_past_the_window():
    rows = {2026: _row(12000.0), 2027: _row(0.0)}
    months = _months(2026, 7, 6)  # Jul..Dec 2026
    needs = monthly_need(rows, {"first_need_month": {2027: 3}}, months)
    assert len(needs) == 7 and needs[6] == 0.0
    rows[2027] = _row(12000.0)
    needs = monthly_need(rows, {"first_need_month": {2027: 1}}, months)
    assert needs[6] == pytest.approx(1000.0)


def test_monthly_need_uses_plan_facts_for_the_right_year_only():
    rows = {2027: _row(12000.0), 2028: _row(12000.0)}
    facts = {"dated_outflows": {2027: {4: 3000.0}}}
    needs = monthly_need(rows, facts, _months(2027, 1, 24))
    assert needs[3] > needs[15]
    assert round(sum(needs[:12]), 2) == 12000.0 and round(sum(needs[12:24]), 2) == 12000.0


def test_monthly_need_missing_year_is_zero():
    assert monthly_need({2027: _row(1200.0)}, {}, _months(2027, 12, 2)) == [100.0, 0.0, 0.0]


# ---- simulate_floor_trigger -----------------------------------------------------

def test_no_trigger_when_neither_condition_holds():
    needs = [1000.0] * 7
    assert simulate_floor_trigger(needs, 50000.0, 5000.0, 3) == []


def test_trigger_when_cash_below_floor_now():
    out = simulate_floor_trigger([1000.0] * 4, 2000.0, 5000.0, 3, months=_months(2027, 1, 3))
    assert out[0]["month"] == "2027-01" and out[0]["reason"] == "cash_floor"


def test_trigger_one_month_early_on_april_estimated_tax():
    needs = [1000, 1000, 1000, 9000, 1000, 1000, 1000]  # Jan..Jun + look-ahead
    months = _months(2027, 1, 6)
    out = simulate_floor_trigger(needs, 6000.0, 0.0, 2, months=months)
    # Jan 6000 -> Feb 5000 -> Mar 4000. In March: 4000 - 1000 - 9000 < 0, so draw in March.
    assert [t["month"] for t in out][0] == "2027-03"
    assert out[0]["reason"] == "look_ahead"
    assert out[0]["amount"] % 500 == 0 and out[0]["amount"] >= 6000.0


def test_size_covers_cover_months_rounded_up_to_500():
    needs = [1100.0] * 13
    out = simulate_floor_trigger(needs, 1000.0, 2000.0, 3, months=_months(2027, 1, 12))
    t = out[0]
    # shortfall = floor - (cash - 3 months of need) = 2000 - (1000 - 3300) = 4300 -> 4500
    assert t["amount"] == 4500.0 and t["cash_start"] == 1000.0


def test_cash_after_draw_carries_into_next_month():
    needs = [1000.0] * 13
    out = simulate_floor_trigger(needs, 1000.0, 1000.0, 2, months=_months(2027, 1, 12))
    assert out[0]["cash_end"] == pytest.approx(out[0]["cash_start"] + out[0]["amount"] - needs[0])
    assert out[1]["cash_start"] > 0


@pytest.mark.parametrize("window", [6, 36])
def test_window_settings_6_and_36(window):
    needs = [1000.0] * (window + 1)
    months = _months(2027, 1, window)
    out = simulate_floor_trigger(needs, 0.0, 0.0, 3, months=months)
    assert out and all(t["month"] in months for t in out)
    # Monthly spend of 1000 is fully funded: end cash never negative.
    assert all(t["cash_end"] >= -0.005 for t in out)


def test_lookahead_need_beyond_window_end_can_trigger_last_month():
    needs = [100.0, 100.0, 100.0, 5000.0]  # 3 window months + look-ahead
    out = simulate_floor_trigger(needs, 1000.0, 0.0, 2, months=_months(2027, 1, 3))
    assert out and out[-1]["month"] == "2027-03"


def test_trigger_never_has_zero_size():
    out = simulate_floor_trigger([1000.0] * 7, 2500.0, 0.0, 1, months=_months(2027, 1, 6))
    assert all(t["amount"] > 0 for t in out)


# ---- schedule_year ----------------------------------------------------------------

def _trig(*pairs):
    return [{"month": m, "amount": a, "reason": "cash_floor"} for m, a in pairs]


def _by_account(draws):
    out = {}
    for d in draws:
        if d.get("type") in ("transfer", "harvest", "undated") or d.get("account") is None:
            continue
        out[d["account"]] = round(out.get(d["account"], 0.0) + d["amount"], 2)
    return out


def _budget(account, typ, budget, **kw):
    return dict(account=account, type=typ, budget=budget, **kw)


def _check_invariant(draws, budgets):
    got = _by_account(draws)
    for b in budgets:
        assert got.get(b["account"], 0.0) == pytest.approx(b["budget"], abs=0.01), b["account"]


def test_cascade_order_followed_and_months_add_up():
    budgets = [_budget("A", "taxable", 5000.0), _budget("B", "pretax", 5000.0)]
    out = schedule_year(_trig(("2027-03", 6000.0)), budgets, {"year": 2027})
    mar = {d["account"]: d["amount"] for d in out if d["month"] == "2027-03"}
    assert mar == {"A": 5000.0, "B": 1000.0}
    assert all(d["rule"] in ("cascade_priority", "year_end_remainder") for d in out)
    _check_invariant(out, budgets)


def test_rmd_first_funds_earliest_draws():
    budgets = [_budget("Taxable", "taxable", 10000.0), _budget("IRA", "pretax", 12000.0, rmd=6000.0)]
    out = schedule_year(_trig(("2027-01", 8000.0), ("2027-03", 8000.0)), budgets, {"year": 2027})
    jan = {(d["account"], d["rule"]): d["amount"] for d in out if d["month"] == "2027-01"}
    assert jan[("IRA", "rmd")] == 6000.0 and jan[("Taxable", "cascade_priority")] == 2000.0
    _check_invariant(out, budgets)


def test_unused_rmd_is_scheduled_in_december():
    budgets = [_budget("IRA", "pretax", 9000.0, rmd=9000.0)]
    out = schedule_year(_trig(("2027-02", 2000.0)), budgets, {"year": 2027})
    dec = [d for d in out if d["month"] == "2027-12"]
    assert len(dec) == 1 and dec[0]["amount"] == 7000.0 and dec[0]["rule"] == "rmd"
    _check_invariant(out, budgets)


def test_qcd_scheduled_before_rmd_cash_draw():
    budgets = [_budget("IRA", "pretax", 8000.0, rmd=8000.0)]
    out = schedule_year(_trig(("2027-02", 5000.0)), budgets, {"year": 2027, "qcd": {"IRA": 3000.0}})
    rules = [d["rule"] for d in out]
    assert rules.index("qcd") < rules.index("rmd")
    qcd = next(d for d in out if d["rule"] == "qcd")
    first_rmd = next(d for d in out if d["rule"] == "rmd")
    assert qcd["amount"] == 3000.0 and qcd["month"] <= first_rmd["month"]
    assert first_rmd["amount"] == 5000.0  # the QCD goes to charity, so the whole trigger is cash
    _check_invariant(out, budgets)


def test_first_rmd_is_flagged_with_april_first_option_and_stays_in_engine_year():
    budgets = [_budget("IRA", "pretax", 9000.0, rmd=9000.0, first_rmd=True)]
    out = schedule_year(_trig(), budgets, {"year": 2027})
    rmd = [d for d in out if d["rule"] == "rmd"]
    assert rmd and rmd[0]["month"] == "2027-12"
    assert any("April 1" in f for f in rmd[0]["flags"])
    _check_invariant(out, budgets)


def test_roth_conversion_is_a_december_transfer_and_not_a_draw():
    budgets = [_budget("Taxable", "taxable", 1000.0)]
    ctx = {"year": 2027, "roth_conversion": {"amount": 20000.0, "from": "IRA", "to": "Roth"}}
    out = schedule_year(_trig(("2027-02", 1000.0)), budgets, ctx)
    conv = [d for d in out if d["rule"] == "roth_conversion"]
    assert len(conv) == 1 and conv[0]["type"] == "transfer" and conv[0]["month"] == "2027-12"
    assert any("January 15" in f for f in conv[0]["flags"])
    _check_invariant(out, budgets)


def test_gain_harvest_is_scheduled_in_december_and_is_not_a_draw():
    budgets = [_budget("Brokerage", "taxable", 1000.0)]
    out = schedule_year(_trig(("2027-02", 1000.0)), budgets,
                        {"year": 2027, "gain_harvest": {"Brokerage": 4000.0}})
    gh = [d for d in out if d["rule"] == "gain_harvest"]
    assert len(gh) == 1 and gh[0]["month"] == "2027-12" and gh[0]["type"] == "harvest"
    _check_invariant(out, budgets)


def test_tlh_is_undated():
    budgets = [_budget("Brokerage", "taxable", 1000.0)]
    out = schedule_year(_trig(("2027-02", 1000.0)), budgets,
                        {"year": 2027, "tlh": {"Brokerage": 800.0}})
    tlh = [d for d in out if d["rule"] == "tlh"]
    assert len(tlh) == 1 and tlh[0]["month"] is None and tlh[0]["type"] == "undated"
    assert any("below basis" in f for f in tlh[0]["flags"])
    _check_invariant(out, budgets)


def test_short_term_lots_are_held_until_long_term_and_other_budget_used_first():
    budgets = [_budget("Taxable", "taxable", 10000.0, young={"amount": 6000.0, "after": "2027-06-15"}),
               _budget("IRA", "pretax", 10000.0)]
    out = schedule_year(_trig(("2027-03", 7000.0), ("2027-09", 7000.0)), budgets, {"year": 2027})
    mar = {d["account"]: d["amount"] for d in out if d["month"] == "2027-03"}
    sep = {d["account"]: d["amount"] for d in out if d["month"] == "2027-09"}
    assert mar == {"Taxable": 4000.0, "IRA": 3000.0}
    assert sep["Taxable"] == 6000.0
    assert not any(d["flags"] for d in out if d["account"] == "Taxable")
    _check_invariant(out, budgets)


def test_young_lot_used_and_flagged_when_nothing_else_can_cover():
    budgets = [_budget("Taxable", "taxable", 10000.0, young={"amount": 6000.0, "after": "2027-06-15"})]
    out = schedule_year(_trig(("2027-03", 9000.0)), budgets, {"year": 2027})
    mar = [d for d in out if d["month"] == "2027-03"]
    assert sum(d["amount"] for d in mar) == 9000.0
    flagged = [d for d in mar if any("sell after 2027-06-15" in f for f in d["flags"])]
    assert flagged and flagged[0]["amount"] == 5000.0
    _check_invariant(out, budgets)


def test_age_59_half_moves_pretax_draw_to_that_month():
    budgets = [_budget("IRA", "pretax", 5000.0, member="h")]
    ctx = {"year": 2027, "birth_dates": {"h": "1967-09-10"}}  # 59.5 on 2027-03-10
    out = schedule_year(_trig(("2027-01", 5000.0)), budgets, ctx)
    d = out[0]
    assert d["month"] == "2027-03" and any("59" in f for f in d["flags"])
    _check_invariant(out, budgets)


def test_age_59_half_boundary_month_itself_is_allowed():
    budgets = [_budget("IRA", "pretax", 5000.0, member="h")]
    ctx = {"year": 2027, "birth_dates": {"h": "1967-09-10"}}
    out_before = schedule_year(_trig(("2027-02", 5000.0)), budgets, ctx)
    out_on = schedule_year(_trig(("2027-03", 5000.0)), budgets, ctx)
    out_after = schedule_year(_trig(("2027-04", 5000.0)), budgets, ctx)
    assert out_before[0]["month"] == "2027-03"
    assert out_on[0]["month"] == "2027-03"
    assert out_on[0]["flags"] == ["take it on or after 2027-03-10, when the member reaches 59½"]
    assert out_after[0]["month"] == "2027-04" and not out_after[0]["flags"]


def test_age_59_half_not_reached_in_year_is_flagged_not_moved():
    budgets = [_budget("IRA", "pretax", 5000.0, member="h")]
    ctx = {"year": 2027, "birth_dates": {"h": "1968-09-10"}}
    out = schedule_year(_trig(("2027-05", 5000.0)), budgets, ctx)
    assert out[0]["month"] == "2027-05"
    assert any("early-withdrawal penalty" in f for f in out[0]["flags"])
    ctx["early_exempt"] = ["h"]
    out = schedule_year(_trig(("2027-05", 5000.0)), budgets, ctx)
    assert not out[0]["flags"]


def test_rmd_dollars_are_never_flagged_as_early():
    budgets = [_budget("IRA", "pretax", 5000.0, rmd=5000.0, member="h")]
    out = schedule_year(_trig(("2027-05", 5000.0)), budgets,
                        {"year": 2027, "birth_dates": {"h": "1968-09-10"}})
    assert not out[0]["flags"] or all("penalty" not in f for f in out[0]["flags"])


def test_hsa_draws_in_any_month():
    budgets = [_budget("HSA", "hsa", 2000.0)]
    out = schedule_year(_trig(("2027-02", 2000.0)), budgets, {"year": 2027})
    assert out[0]["month"] == "2027-02" and out[0]["rule"] == "hsa_reimbursement"


def test_roth_is_last_even_when_listed_first():
    budgets = [_budget("Roth", "roth", 5000.0), _budget("Taxable", "taxable", 5000.0)]
    out = schedule_year(_trig(("2027-03", 6000.0)), budgets, {"year": 2027})
    mar = {d["account"]: d["amount"] for d in out if d["month"] == "2027-03"}
    assert mar == {"Taxable": 5000.0, "Roth": 1000.0}


def test_roth_earnings_before_five_year_date_flagged_contributions_are_not():
    ctx = {"year": 2027}
    budgets = [_budget("Roth", "roth", 1000.0, contributions=500.0, five_year_date="2030-01-01")]
    out = schedule_year(_trig(("2027-03", 1000.0)), budgets, ctx)
    assert any("earnings" in f for f in out[0]["flags"])
    budgets = [_budget("Roth", "roth", 400.0, contributions=500.0, five_year_date="2030-01-01")]
    out = schedule_year(_trig(("2027-03", 400.0)), budgets, ctx)
    assert not out[0]["flags"]
    budgets = [_budget("Roth", "roth", 1000.0, contributions=500.0, five_year_date="2026-01-01")]
    out = schedule_year(_trig(("2027-03", 1000.0)), budgets, ctx)
    assert not out[0]["flags"]


def test_trigger_with_no_budget_left_is_flagged():
    budgets = [_budget("Taxable", "taxable", 1000.0)]
    out = schedule_year(_trig(("2027-02", 3000.0), ("2027-05", 500.0)), budgets, {"year": 2027})
    unfunded = [d for d in out if d["account"] is None]
    assert len(unfunded) == 2
    assert unfunded[0]["amount"] == 0.0 and unfunded[0]["unfunded"] == 2000.0
    assert "plan has no more draws budgeted this year" in unfunded[0]["flags"]
    _check_invariant(out, budgets)


def test_no_triggers_still_schedules_the_whole_budget_in_december():
    budgets = [_budget("Taxable", "taxable", 4000.0)]
    out = schedule_year([], budgets, {"year": 2027})
    assert [(d["month"], d["amount"], d["rule"]) for d in out] == [("2027-12", 4000.0, "year_end_remainder")]


def test_trigger_amounts_are_never_exceeded_by_cascade_draws():
    budgets = [_budget("A", "taxable", 100000.0)]
    out = schedule_year(_trig(("2027-02", 3000.0), ("2027-05", 2500.0)), budgets, {"year": 2027})
    assert sum(d["amount"] for d in out if d["month"] == "2027-02") == 3000.0
    assert sum(d["amount"] for d in out if d["month"] == "2027-05") == 2500.0
    _check_invariant(out, budgets)


def test_zero_budget_accounts_produce_no_draws():
    budgets = [_budget("A", "taxable", 0.0), _budget("B", "pretax", 1000.0)]
    out = schedule_year(_trig(("2027-02", 500.0)), budgets, {"year": 2027})
    assert all(d["account"] != "A" for d in out)
