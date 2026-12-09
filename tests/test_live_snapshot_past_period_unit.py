"""The Snapshot's date arrows: the liquid table for a period that ended before today (live_snapshot.build_past)."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from financial_trends_reporter import live_snapshot as ls

NOW = datetime(2026, 12, 9, 18, 0, tzinfo=timezone.utc)
START, PREV, END = "2026-11-24", "2026-12-01", "2026-12-02"
CLOSES = {START: {"AAA": 10.0, "BBB": 20.0}, PREV: {"AAA": 11.0, "BBB": 21.0}, END: {"AAA": 12.0, "BBB": 22.0}}
ACCOUNT = "Member_1_Trust"


def _lot(symbol, shares, bought, price, **extra):
    return {"account": ACCOUNT, "symbol": symbol, "shares": shares, "purchase_date": bought, "purchase_price": price, **extra}


def _sale(symbol, shares, sold, proceeds, bought="2025-01-02", basis=None):
    return {"sale_id": 1, "account": ACCOUNT, "symbol": symbol, "shares": shares, "sale_date": sold,
            "proceeds": proceeds, "purchase_date": bought, "basis": basis if basis is not None else shares * 5}


def _build(lots, sales=(), history=None):
    inputs = {"lots": list(lots), "sales": list(sales), "security_master": {}, "people": {}, "balance_history": history or {}}
    return ls.build_past(inputs=inputs, now=NOW, start_from="2026-11-25", end_to=END,
                         close_lookup=lambda symbols, day: {s: CLOSES[day.isoformat()][s] for s in symbols})


def _row(body, symbol):
    rows = [p for p in body["liquid"]["positions"] if p["symbol"] == symbol]
    return {k: sum(r[k] for r in rows) for k in ("start", "new_money", "current")}


def test_header_names_the_window():
    body = _build([_lot("AAA", 10, "2025-01-02", 5)])
    assert (body["historical"], body["baseline_date"], body["end_date"]) == (True, START, END)
    assert body["days"] == (date.fromisoformat(END) - date.fromisoformat(START)).days


def test_a_lot_held_throughout_is_valued_at_both_closes_and_the_end_day():
    body = _build([_lot("AAA", 10, "2025-01-02", 5)])
    assert _row(body, "AAA") == {"start": 100.0, "new_money": 0.0, "current": 120.0}
    assert body["liquid"]["market_gain"] == pytest.approx(20.0)
    assert body["liquid"]["day"] == pytest.approx(10.0)


def test_a_lot_bought_after_the_end_is_not_there():
    body = _build([_lot("AAA", 10, "2025-01-02", 5), _lot("BBB", 3, "2026-12-05", 22)])
    # The money that bought it later was still cash on the end date.
    assert [p["symbol"] for p in body["liquid"]["positions"]] == ["AAA", "CASH"]
    assert _row(body, "CASH")["current"] == pytest.approx(66.0)


def test_a_lot_sold_after_the_end_is_still_held():
    body = _build([], sales=[_sale("AAA", 10, "2026-12-07", 130)])
    assert _row(body, "AAA") == {"start": 100.0, "new_money": 0.0, "current": 120.0}


def test_a_sale_inside_the_window_counts_its_gain_and_leaves_the_total_balanced():
    # Today's cash is the proceeds, so rolled back it holds them at the end and nothing at the start.
    body = _build([_lot("CASH", 115, "2026-11-30", 1)], sales=[_sale("AAA", 10, "2026-11-30", 115)])
    assert body["liquid"]["current"] == pytest.approx(115.0)
    assert body["liquid"]["start"] == pytest.approx(100.0)
    assert body["liquid"]["market_gain"] == pytest.approx(15.0)


def test_cash_comes_from_imported_balances_when_the_account_is_mapped():
    history = {ACCOUNT: {"Brokerage": [(START, 150.0), (END, 170.0)]}}
    body = _build([_lot("AAA", 10, "2025-01-02", 5), _lot("CASH", 999, "2026-12-08", 1)], history=history)
    assert _row(body, "CASH") == {"start": 50.0, "new_money": 0.0, "current": 50.0}
    assert body["liquid"]["market_gain"] == pytest.approx(20.0)


def test_without_imported_balances_cash_is_rolled_back_from_today():
    lots = [_lot("CASH", 100, "2026-12-08", 1), _lot("BBB", 2, "2026-12-05", 22)]
    body = _build(lots, sales=[_sale("AAA", 1, "2026-12-07", 30)])
    # 100 today, less the 30 that arrived after the window, plus the 44 spent after it.
    assert _row(body, "CASH")["current"] == pytest.approx(114.0)


def test_an_end_that_is_not_in_the_past_is_refused():
    inputs = {"lots": [], "sales": [], "security_master": {}}
    body = ls.build_past(inputs=inputs, now=NOW, start_from="2026-12-01", end_to="2026-12-09", close_lookup=lambda s, d: {})
    assert "error" in body


def test_a_percent_viewer_gets_no_dollar_figures():
    from financial_trends_reporter import percent_view

    history = {ACCOUNT: {"Brokerage": [(START, 15000.0), (END, 17000.0)]}}
    body = _build([_lot("AAA", 1000, "2025-01-02", 5)], sales=[_sale("BBB", 500, "2026-11-30", 11000)], history=history)
    assert percent_view.find_money_leaks(percent_view.percent_body("/api/live-snapshot", body, 5_000_000.0)) == []
