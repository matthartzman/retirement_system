"""The lot growth index (design 2026-12-03): lot values follow the account's price return, basis does not."""
from __future__ import annotations

import copy

import pytest

from src.core import LotEngine, TaxLot
from src.lot_growth import is_cash_symbol


def _engine(lots=None):
    lots = lots if lots is not None else {"t": {"AAA": [TaxLot("AAA", 100.0, 600.0, "2020-01-01")]}}
    return LotEngine(lots, {"AAA": 10.0, "CASH": 1.0, "SPAXX": 1.0})


def test_price_is_todays_until_a_year_has_been_recorded():
    e = _engine()
    assert e.price_for("t", "AAA", 2026) == pytest.approx(10.0)
    assert e.price_for("t", "AAA", None) == pytest.approx(10.0)


def test_price_compounds_the_recorded_price_returns():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08)
    e.record_year_end("t", 2027, price_return=-0.50)
    assert e.price_for("t", "AAA", 2026) == pytest.approx(10.0)
    assert e.price_for("t", "AAA", 2027) == pytest.approx(10.8)
    assert e.price_for("t", "AAA", 2028) == pytest.approx(5.4)
    assert e.price_for("t", "AAA", 2040) == pytest.approx(5.4)      # past the last record: last index
    assert e.price_for("t", "AAA", None) == pytest.approx(10.0)     # no year: today
    assert e.price_for("other", "AAA", 2028) == pytest.approx(10.0)  # one index per account
    assert e.prices["AAA"] == 10.0                                   # today's prices are never changed


def test_a_loss_of_more_than_everything_floors_the_price_at_zero():
    e = _engine()
    e.record_year_end("t", 2026, price_return=-1.5)
    assert e.price_for("t", "AAA", 2027) == 0.0
    assert e.gain_on_withdrawal("t", 100.0, current_year=2027) == (0, [("AAA", 0.0, 0)])


def test_a_later_sale_takes_less_of_the_lot_and_more_gain():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08)
    rec = e.gain_on_withdrawal_detail("t", 540.0, current_year=2027)[0]
    assert rec["basis"] == pytest.approx(300.0)   # half of a 1,080 lot
    assert rec["gain"] == pytest.approx(240.0)
    lot = e.lots["t"]["AAA"][0]
    assert (lot.qty, lot.cost_basis) == (pytest.approx(50.0), pytest.approx(300.0))


def test_gift_and_embedded_gain_use_the_years_price():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08)
    assert e.donatable_value("t", 2027) == pytest.approx(1080.0)
    assert e.embedded_long_term_gain("t", 2027) == pytest.approx(480.0)
    gifted, avoided, _ = e.donate_lots("t", 540.0, current_year=2027)
    assert (gifted, avoided) == (pytest.approx(540.0), pytest.approx(240.0))


@pytest.mark.parametrize("symbol,cash", [("CASH", True), ("CASH_SWEEP", True), ("SPAXX", True), ("vmfxx", True),
                                         ("SGOV", True), ("BIL", True), ("AAA", False), ("EXXON", False)])
def test_cash_symbols(symbol, cash):
    assert is_cash_symbol(symbol) is cash


def test_cash_lots_keep_their_price():
    e = _engine({"t": {"SPAXX": [TaxLot("SPAXX", 500.0, 500.0, "2020-01-01")]}})
    e.record_year_end("t", 2026, price_return=0.08, deposited=100.0)
    assert e.price_for("t", "SPAXX", 2027) == 1.0
    assert len(e.lots["t"]["SPAXX"]) == 1     # an account with no non-cash holding buys no lot


def test_money_entering_the_account_becomes_a_lot_at_cost():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08, deposited=100.0, reinvested=20.0)
    new = e.lots["t"]["AAA"][1:]
    assert [lot.cost_basis for lot in new] == [pytest.approx(100.0), pytest.approx(20.0)]
    assert [lot.purchase_date for lot in new] == ["2026-01-01", "2026-01-01"]
    price = e.price_for("t", "AAA", 2027)
    assert new[0].qty * price == pytest.approx(108.0)   # a deposit earns the year's price return
    assert new[1].qty * price == pytest.approx(20.0)    # reinvested at the year-end price


def test_new_lots_take_the_largest_non_cash_holding():
    e = LotEngine({"t": {"CASH": [TaxLot("CASH", 9000.0, 9000.0)], "SML": [TaxLot("SML", 1.0, 5.0)],
                         "BIG": [TaxLot("BIG", 10.0, 50.0)]}}, {"CASH": 1.0, "SML": 10.0, "BIG": 10.0})
    e.record_year_end("t", 2026, price_return=0.0, deposited=100.0)
    assert len(e.lots["t"]["BIG"]) == 2


def test_an_account_without_lots_is_left_alone():
    e = _engine()
    e.record_year_end("nolots", 2026, price_return=0.08, deposited=100.0)
    assert "nolots" not in e.lots


def test_begin_run_forgets_the_index_and_the_created_lots():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08, deposited=100.0)
    e.begin_run()
    assert e.price_for("t", "AAA", 2027) == pytest.approx(10.0)
    assert len(e.lots["t"]["AAA"]) == 1


def test_a_copy_carries_its_own_index_and_lots():
    e = _engine()
    e.record_year_end("t", 2026, price_return=0.08, deposited=100.0)
    twin = copy.deepcopy(e)
    twin.begin_run()
    assert len(twin.lots["t"]["AAA"]) == 1
    assert len(e.lots["t"]["AAA"]) == 2
    assert e.price_for("t", "AAA", 2027) == pytest.approx(10.8)
