"""Unit tests for src/draw_asset_selection.py (Draw Forecast design section 7)."""
import pytest

from src.draw_asset_selection import scale_holdings, select_rebalancing_sales, split_taxable_lots


def _sales(result):
    return {(cls, sym): amt for cls, sym, amt in result}


def _total(result):
    return round(sum(a for _, _, a in result), 2)


# ---- select_rebalancing_sales -------------------------------------------------

HOLD = {
    "Cash": {"MMF": 1000.0},
    "US Equity": {"VTI": 6000.0, "VOO": 2000.0},
    "Bonds": {"BND": 1000.0},
}  # total 10000: equity 80%, bonds 10%, cash 10%


def test_cash_first():
    out = select_rebalancing_sales(HOLD, {"US Equity": 0.5, "Bonds": 0.5}, 600.0)
    assert out == [("Cash", "MMF", 600.0)]


def test_cash_exhausted_then_most_overweight_class():
    out = select_rebalancing_sales(HOLD, {"US Equity": 0.5, "Bonds": 0.5}, 1500.0)
    s = _sales(out)
    assert s[("Cash", "MMF")] == 1000.0
    assert s[("US Equity", "VTI")] == 500.0  # largest position first within the class
    assert ("Bonds", "BND") not in s
    assert _total(out) == 1500.0


def test_greedy_fill_brings_overweight_down_to_next_then_both():
    hold = {"A": {"a": 5000.0}, "B": {"b": 3000.0}, "C": {"c": 2000.0}}
    targets = {"A": 0.34, "B": 0.33, "C": 0.33}  # over target by 1600, -300, -1300
    # excess: A +1600, B -300 ... only A is over; sell 1000 all from A
    out = select_rebalancing_sales(hold, targets, 1000.0)
    assert _sales(out) == {("A", "a"): 1000.0}
    # Make A and B both over target: A leads B by 500, so first 500 from A, then split.
    hold = {"A": {"a": 4500.0}, "B": {"b": 4000.0}, "C": {"c": 1500.0}}
    targets = {"A": 0.3, "B": 0.3, "C": 0.4}  # excess A 1500, B 1000
    out = select_rebalancing_sales(hold, targets, 2000.0)
    s = _sales(out)
    # 500 from A levels A with B, then 1500 split evenly (750 each).
    assert s[("A", "a")] == pytest.approx(1250.0)
    assert s[("B", "b")] == pytest.approx(750.0)
    assert _total(out) == 2000.0


def test_ties_split_evenly_and_deterministically():
    hold = {"A": {"a": 3000.0}, "B": {"b": 3000.0}, "C": {"c": 4000.0}}
    targets = {"A": 0.25, "B": 0.25, "C": 0.5}
    out1 = select_rebalancing_sales(hold, targets, 1000.0)
    out2 = select_rebalancing_sales(hold, targets, 1000.0)
    assert out1 == out2
    s = _sales(out1)
    assert s[("A", "a")] == pytest.approx(500.0)
    assert s[("B", "b")] == pytest.approx(500.0)


def test_amount_larger_than_account_sells_everything_and_never_oversells():
    out = select_rebalancing_sales(HOLD, {"US Equity": 0.5, "Bonds": 0.5}, 99999.0)
    assert _total(out) == 10000.0
    for (cls, sym), amt in _sales(out).items():
        assert amt <= HOLD[cls][sym] + 0.005


def test_after_excess_exhausted_remainder_is_pro_rata():
    hold = {"A": {"a": 6000.0}, "B": {"b": 4000.0}}
    targets = {"A": 0.5, "B": 0.5}  # only A over by 1000
    out = select_rebalancing_sales(hold, targets, 3000.0)
    assert _total(out) == 3000.0
    s = _sales(out)
    assert s[("A", "a")] > s[("B", "b")]


def test_no_targets_is_pro_rata_by_holding_with_largest_position_first_listing():
    out = select_rebalancing_sales(HOLD, None, 5000.0)
    assert _total(out) == 5000.0
    s = _sales(out)
    # cash is still used first? No: with no targets the whole account is split pro rata.
    assert s[("US Equity", "VTI")] == pytest.approx(3000.0)
    assert s[("US Equity", "VOO")] == pytest.approx(1000.0)
    assert s[("Bonds", "BND")] == pytest.approx(500.0)
    assert s[("Cash", "MMF")] == pytest.approx(500.0)


def test_empty_or_zero_inputs():
    assert select_rebalancing_sales({}, None, 100.0) == []
    assert select_rebalancing_sales(HOLD, None, 0.0) == []


def test_cents_always_sum_exactly():
    hold = {"A": {"a": 3333.33}, "B": {"b": 3333.33}, "C": {"c": 3333.34}}
    out = select_rebalancing_sales(hold, None, 1000.01)
    assert _total(out) == 1000.01


# ---- scale_holdings -------------------------------------------------------------

def test_scale_holdings_by_ratio():
    out = scale_holdings(HOLD, 1.5)
    assert out["US Equity"]["VTI"] == 9000.0
    assert HOLD["US Equity"]["VTI"] == 6000.0  # input not mutated


def test_scale_holdings_rejects_negative_ratio_to_zero():
    out = scale_holdings(HOLD, -1)
    assert all(v == 0.0 for pos in out.values() for v in pos.values())


# ---- split_taxable_lots ---------------------------------------------------------

def _ev(**kw):
    base = dict(year=2027, acct="Joint", symbol="VTI", purchase_date="2019-03-11",
                amount=1000.0, basis=600.0, gain=400.0, long_term=True, reason="withdrawal")
    base.update(kw)
    return base


def test_split_lots_follow_event_order_across_draws():
    events = [_ev(symbol="A", amount=1000.0, gain=400.0), _ev(symbol="B", amount=500.0, gain=100.0)]
    draws = [{"id": "d1", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 1200.0},
             {"id": "d2", "account": "Joint", "year": 2027, "month": "2027-09", "amount": 300.0}]
    out = split_taxable_lots(events, draws, as_of="2026-12-02")
    d1 = out["d1"]
    assert [(x["symbol"], x["amount"]) for x in d1] == [("A", 1000.0), ("B", 200.0)]
    assert d1[0]["est_gain"] == 400.0
    assert d1[1]["est_gain"] == pytest.approx(40.0)  # 200/500 of 100
    assert [(x["symbol"], x["amount"]) for x in out["d2"]] == [("B", 300.0)]


def test_split_lots_only_uses_matching_year_and_account():
    events = [_ev(year=2028), _ev(acct="IRA")]
    draws = [{"id": "d", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 500.0}]
    assert split_taxable_lots(events, draws, as_of="2026-12-02")["d"] == []


def test_split_lots_ignores_non_withdrawal_reasons():
    events = [_ev(reason="tlh"), _ev(symbol="W", reason="withdrawal")]
    draws = [{"id": "d", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 400.0}]
    out = split_taxable_lots(events, draws, as_of="2026-12-02")["d"]
    assert [x["symbol"] for x in out] == ["W"]


def test_split_lots_defers_short_term_lot_until_it_turns_long_term_and_flags_when_forced():
    # Purchased 2026-06-15: long-term from 2027-06-16 (month after anniversary is 2027-07).
    st_lot = _ev(symbol="NEW", purchase_date="2026-06-15", amount=500.0, gain=50.0, long_term=True)
    other = _ev(symbol="OLD", purchase_date="2015-01-01", amount=500.0, gain=300.0)
    draws = [{"id": "d1", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 400.0}]
    out = split_taxable_lots([st_lot, other], draws, as_of="2026-12-02")["d1"]
    # Other budget is used first; the short-term lot is untouched.
    assert [(x["symbol"], x["amount"]) for x in out] == [("OLD", 400.0)]
    # Draw bigger than all other budget forces the young lot and flags it.
    draws = [{"id": "d1", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 800.0}]
    out = split_taxable_lots([st_lot, other], draws, as_of="2026-12-02")["d1"]
    young = [x for x in out if x["symbol"] == "NEW"][0]
    assert young["amount"] == pytest.approx(300.0)
    assert "sell after 2027-06-15" in young["flag"]
    assert young["long_term"] is False


def test_split_lots_young_lot_used_when_draw_month_is_after_anniversary():
    st_lot = _ev(symbol="NEW", purchase_date="2026-06-15", amount=500.0)
    draws = [{"id": "d", "account": "Joint", "year": 2027, "month": "2027-09", "amount": 500.0}]
    out = split_taxable_lots([st_lot], draws, as_of="2026-12-02")["d"]
    assert out[0]["long_term"] is True and not out[0].get("flag")


def test_split_lots_est_shares_first_year_only_with_prices():
    ev = _ev(amount=1000.0)
    draws = [{"id": "d", "account": "Joint", "year": 2026, "month": "2026-12", "amount": 500.0}]
    out = split_taxable_lots([_ev(year=2026)], draws, as_of="2026-12-02", prices={"VTI": 250.0},
                             first_year=2026)["d"]
    assert out[0]["est_shares"] == pytest.approx(2.0)
    draws[0]["year"] = 2027
    out = split_taxable_lots([ev], draws, as_of="2026-12-02", prices={"VTI": 250.0}, first_year=2026)["d"]
    assert out[0]["est_shares"] is None
    assert out[0]["fraction_of_lot"] == pytest.approx(0.5)


def test_split_lots_no_events_returns_empty_lists():
    draws = [{"id": "d", "account": "Joint", "year": 2027, "month": "2027-03", "amount": 400.0}]
    assert split_taxable_lots([], draws, as_of="2026-12-02") == {"d": []}
