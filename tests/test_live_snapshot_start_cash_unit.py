"""Year-start cash: the Planner's "Prior Year End Cash" becomes the Snapshot's Cash Start.

A cash lot is dated when its balance was read (after the start day), so without it Cash shows Start $0 and the
whole balance as money added since. With it, Start holds the year-start cash and "bought/sold since" only the
change. The gain does not move."""
from datetime import date

from financial_trends_reporter import live_snapshot as ls
from src import ytd_tracking

BASE = date(2025, 12, 31)
TODAY = date(2026, 12, 1)
PERIOD = (TODAY - BASE).days


def _cash(account="Member_1_IRA", current=2200.0, bought="2026-11-04"):
    d = (TODAY - date.fromisoformat(bought)).days
    return {"account": account, "symbol": "CASH", "tax": "pre_tax", "asset_class": "Cash", "subclass": None,
            "current": current, "start": 0.0, "new_money": current, "weighted": current * d / PERIOD,
            "purchase_date": bought, "shares": current, "sold": False}


def test_start_cash_moves_from_new_money_to_start_without_changing_gain():
    rows = [_cash()]
    gain_before = rows[0]["current"] - rows[0]["start"] - rows[0]["new_money"]
    ls.apply_start_cash(rows, {"Member_1_IRA": 5000.0}, BASE, TODAY)
    r = rows[0]
    assert r["start"] == 5000.0
    assert r["new_money"] == 2200.0 - 5000.0  # cash fell by 2,800: net money out
    assert r["current"] - r["start"] - r["new_money"] == gain_before == 0.0


def test_start_cash_time_weights_like_it_was_there_all_period():
    rows = [_cash()]
    before = rows[0]["weighted"]
    ls.apply_start_cash(rows, {"Member_1_IRA": 5000.0}, BASE, TODAY)
    days = (TODAY - date(2026, 11, 4)).days
    assert abs(rows[0]["weighted"] - (before - 5000.0 * days / PERIOD)) < 1e-9


def test_account_without_a_cash_lot_gets_a_zero_cash_row_carrying_its_start():
    rows = [_cash("Member_1_IRA")]
    ls.apply_start_cash(rows, {"Member_2_Roth": 300.0}, BASE, TODAY)
    added = rows[-1]
    assert added["account"] == "Member_2_Roth" and added["symbol"] == "CASH"
    assert (added["current"], added["start"], added["new_money"]) == (0.0, 300.0, -300.0)
    assert added["weighted"] == -300.0 * PERIOD / PERIOD


def test_blank_zero_and_other_accounts_change_nothing():
    rows = [_cash()]
    snapshot = dict(rows[0])
    ls.apply_start_cash(rows, {"Member_1_IRA": 0.0}, BASE, TODAY)
    ls.apply_start_cash(rows, None, BASE, TODAY)
    assert rows == [snapshot]


def test_only_unsold_cash_rows_are_touched():
    held, sold = _cash(), {**_cash(), "sold": True}
    ls.apply_start_cash([sold, held], {"Member_1_IRA": 100.0}, BASE, TODAY)
    assert held["start"] == 100.0 and sold["start"] == 0.0


def test_total_gain_is_unchanged_across_a_whole_snapshot_body():
    lots = [{"account": "Member_1_IRA", "symbol": "CASH", "shares": "2200", "purchase_date": "2026-11-04",
             "purchase_price": "1"}]
    args = dict(lots=lots, quotes={}, baseline={"baseline_date": BASE.isoformat(), "prices": {}, "missing": []},
                security_master={}, accounts=[], flows_daily={}, monarch={}, tax_rates={}, today=TODAY)
    plain = ls.compute(**args)["liquid"]
    with_start = ls.compute(**args, start_cash={"Member_1_IRA": 5000.0})["liquid"]
    assert plain["start"] == 0.0 and with_start["start"] == 5000.0
    assert plain["market_gain"] == with_start["market_gain"] == 0.0


def test_a_sale_in_the_account_does_not_eat_the_year_start_cash():
    """The Planner's Prior Year End Cash is the true start, so sale proceeds are not in it: the sold lot's Cash row
    (which takes proceeds out of a pre-baseline cash balance) must not cancel it, or the Cash group shows Start $0."""
    lots = [{"account": "Member_1_IRA", "symbol": "CASH", "shares": "2200", "purchase_date": "2026-11-04",
             "purchase_price": "1"}]
    sale = {"account": "Member_1_IRA", "symbol": "VTI", "shares": 10, "proceeds": 3000.0, "basis": 2000.0,
            "sale_date": "2026-06-15", "purchase_date": "2024-01-02", "sale_id": 1}
    args = dict(lots=lots, quotes={}, baseline={"baseline_date": BASE.isoformat(), "prices": {"VTI": {"price": 250.0}},
                                                "missing": []},
                security_master={}, accounts=[], flows_daily={}, monarch={}, tax_rates={}, today=TODAY, sales=[sale])
    plain = ls.compute(**args)["liquid"]
    with_start = ls.compute(**args, start_cash={"Member_1_IRA": 5000.0})["liquid"]
    cash_start = sum(p["start"] for p in with_start["positions"] if p["symbol"] == "CASH")
    assert cash_start == 5000.0
    assert with_start["market_gain"] == plain["market_gain"]
    assert with_start["start"] == plain["start"] + 5000.0


def test_setup_start_cash_reads_investment_rows_and_ignores_blanks(monkeypatch):
    rows = [{"Role": "Investment", "Mapped Investment Account": "Member_1_IRA", "Prior Year End Cash": "$5,000.00"},
            {"Role": "Investment", "Mapped Investment Account": "Member_2_IRA", "Prior Year End Cash": ""},
            {"Role": "Investment", "Mapped Investment Account": "Member_2_Roth", "Prior Year End Cash": "0"},
            {"Role": "Cash / spending", "Mapped Investment Account": "Family_Checking", "Prior Year End Cash": "9"}]
    monkeypatch.setattr(ytd_tracking, "read_account_setup", lambda _d: rows)
    assert ls.setup_start_cash("ignored") == {"Member_1_IRA": 5000.0, "Member_2_Roth": 0.0}


def test_setup_start_cash_is_empty_when_the_plan_cannot_be_read(monkeypatch):
    def boom(_d):
        raise OSError("no plan")
    monkeypatch.setattr(ytd_tracking, "read_account_setup", boom)
    assert ls.setup_start_cash("ignored") == {}


def test_account_setup_normalizes_the_column_for_investment_rows_only():
    inv = ytd_tracking.normalize_account_setup({"Account": "IRA", "Role": "Investment", "Prior Year End Cash": "5000"})
    other = ytd_tracking.normalize_account_setup({"Account": "Chk", "Role": "Cash / spending", "Prior Year End Cash": "5000"})
    blank = ytd_tracking.normalize_account_setup({"Account": "IRA2", "Role": "Investment"})
    assert inv["Prior Year End Cash"] == ytd_tracking.normalize_money("5000")
    assert other["Prior Year End Cash"] == "" and blank["Prior Year End Cash"] == ""


# ---- non-YTD scopes: Cash Start estimated from Monarch balances (Monarch total on the start day less holdings) ----

START = date(2026, 6, 30)   # a Time scope that starts mid-year: no Planner figure applies
SPAN = (TODAY - START).days


def _args(lots, sales=None, history=None, prices=None):
    return dict(lots=lots, quotes={}, baseline={"baseline_date": START.isoformat(), "prices": prices or {}, "missing": []},
                security_master={}, accounts=[], flows_daily={}, monarch={}, tax_rates={}, today=TODAY, sales=sales or [],
                balance_history=history)


CASH_LOT = {"account": "Member_1_IRA", "symbol": "CASH", "shares": "2200", "purchase_date": "2026-11-04", "purchase_price": "1"}
VTI_LOT = {"account": "Member_1_IRA", "symbol": "VTI", "shares": "10", "purchase_date": "2024-01-02", "purchase_price": "200"}
HIST = {"Member_1_IRA": {"IRA at Fidelity": [("2026-06-29", 9000.0), ("2026-06-30", 10000.0), ("2026-07-01", 99999.0)]}}


def _cash_rows(liquid):
    return [p for p in liquid["positions"] if p["symbol"] == "CASH"]


def test_non_ytd_start_is_the_monarch_balance_less_holdings_and_gain_is_unchanged():
    args = _args([CASH_LOT, VTI_LOT], prices={"VTI": {"price": 300.0}})
    plain = ls.compute(**args | {"balance_history": None})["liquid"]
    est = ls.compute(**(args | {"balance_history": HIST}))["liquid"]
    cash = _cash_rows(est)
    assert sum(p["start"] for p in cash) == 10000.0 - 10 * 300.0   # the 6/30 balance, not 7/1's, less VTI's 3,000
    assert sum(p["start_estimate"] for p in cash) == 7000.0
    assert est["start_cash_estimate"] == {"total": 7000.0, "accounts": 1}
    assert est["market_gain"] == plain["market_gain"] and est["start"] == plain["start"] + 7000.0
    assert plain["start_cash_estimate"] is None


def test_a_sale_in_the_window_counts_the_sold_lot_as_held_at_the_start():
    sale = {"account": "Member_1_IRA", "symbol": "SPY", "shares": 5, "proceeds": 3000.0, "basis": 2000.0,
            "sale_date": "2026-09-15", "purchase_date": "2024-01-02", "sale_id": 1}
    args = _args([CASH_LOT], sales=[sale], history=HIST, prices={"SPY": {"price": 400.0}})
    est = ls.compute(**args)["liquid"]
    plain = ls.compute(**(args | {"balance_history": None}))["liquid"]
    # SPY was worth 5 x 400 = 2,000 on the start day, so the cash then was 10,000 - 2,000.
    assert sum(p["start_estimate"] for p in _cash_rows(est)) == 8000.0
    assert est["market_gain"] == plain["market_gain"]


def test_an_unmapped_account_keeps_a_zero_cash_start():
    """No Monarch account is mapped to the lots' account (the history holds only mapped ones): Start stays $0."""
    est = ls.compute(**_args([CASH_LOT], history={}))["liquid"]
    assert est["start_cash_estimate"] is None
    assert [p["start"] for p in _cash_rows(est)] == [0.0]
    other = ls.compute(**_args([CASH_LOT], history={"Member_2_IRA": {"x": [("2026-06-30", 500.0)]}}))["liquid"]
    assert sorted((p["account"], p["start"]) for p in _cash_rows(other)) == [("Member_1_IRA", 0.0), ("Member_2_IRA", 500.0)]


def test_no_balance_on_or_before_the_start_day_keeps_a_zero_cash_start():
    late = {"Member_1_IRA": {"IRA at Fidelity": [("2026-07-01", 10000.0)]}}
    est = ls.compute(**_args([CASH_LOT], history=late))["liquid"]
    assert est["start_cash_estimate"] is None and [p["start"] for p in _cash_rows(est)] == [0.0]
    two = {"Member_1_IRA": {"a": [("2026-06-30", 100.0)], "b": [("2026-07-01", 100.0)]}}   # one mapped account too new
    assert ls.derived_start_cash(two, [], START) == {}


def test_holdings_worth_more_than_the_balance_never_make_cash_negative():
    history = {"Member_1_IRA": {"a": [("2026-06-30", 1000.0)]}}
    rows = [{"account": "Member_1_IRA", "symbol": "VTI", "start": 5000.0}]
    assert ls.derived_start_cash(history, rows, START) == {}


def test_several_monarch_accounts_for_one_holdings_account_are_summed():
    history = {"Member_1_IRA": {"a": [("2026-06-01", 100.0), ("2026-06-29", 400.0)], "b": [("2026-06-30", 50.0)]}}
    assert ls.derived_start_cash(history, [], START) == {"Member_1_IRA": 450.0}


def test_a_cash_lot_already_carrying_a_start_is_not_counted_twice():
    history = {"Member_1_IRA": {"a": [("2026-06-30", 1000.0)]}}
    assert ls.derived_start_cash(history, [], START, {"Member_1_IRA": 1000.0}) == {}
    assert ls.derived_start_cash(history, [], START, {"Member_1_IRA": 400.0}) == {"Member_1_IRA": 600.0}


def test_a_year_to_date_scope_keeps_the_planner_figure_and_makes_no_estimate():
    args = dict(lots=[CASH_LOT], quotes={}, baseline={"baseline_date": BASE.isoformat(), "prices": {}, "missing": []},
                security_master={}, accounts=[], flows_daily={}, monarch={}, tax_rates={}, today=TODAY,
                balance_history=HIST)
    out = ls.compute(**args, start_cash={"Member_1_IRA": 5000.0})["liquid"]
    assert out["start_cash_estimate"] is None and out["start"] == 5000.0
