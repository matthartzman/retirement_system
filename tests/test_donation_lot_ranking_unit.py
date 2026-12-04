"""Charitable lot selection ranks by gain per dollar gifted, not cost per share.

Cost per share is not comparable across symbols: a $9 basis on a $10 stock carries far less embedded gain than a
$50 basis on a $100 stock. The sale path already ranks by basis / market value (PR 580); the in-kind gift path
must do the same, and the account ranking in ``donate_taxable_in_kind`` must follow the gain a gift actually
avoids rather than the account's total embedded gain.
"""
from __future__ import annotations

import pytest

from src.core import LotEngine, TaxLot
from src.engine_kernels import donate_taxable_in_kind

YEAR = 2026


def _engine(lots, prices):
    return LotEngine(lots, prices, fallback_gain_fraction=0.5, method="HIFO")


def test_donation_takes_the_lot_with_the_lowest_basis_fraction_first_across_symbols():
    lots = {"t": {"BIG": [TaxLot("BIG", 10.0, 500.0, "2020-01-01")],    # $50/share on a $100 stock: 50% basis
                  "SML": [TaxLot("SML", 100.0, 900.0, "2020-01-01")]}}   # $9/share on a $10 stock: 90% basis
    e = _engine(lots, {"BIG": 100.0, "SML": 10.0})
    gifted, gain_avoided, consumed = e.donate_lots("t", 500.0, current_year=YEAR, mutate=False)
    assert [sym for sym, _mv, _g in consumed] == ["BIG"]            # cost per share would have picked SML
    assert gifted == pytest.approx(500.0) and gain_avoided == pytest.approx(250.0)


def test_the_same_symbol_still_gifts_the_lowest_basis_lot_first():
    lots = {"t": {"X": [TaxLot("X", 10.0, 900.0, "2020-01-01"), TaxLot("X", 10.0, 500.0, "2021-01-01")]}}
    _g, gain, consumed = _engine(lots, {"X": 100.0}).donate_lots("t", 1000.0, current_year=YEAR, mutate=False)
    assert gain == pytest.approx(500.0) and len(consumed) == 1


def test_embedded_long_term_gain_does_not_depend_on_the_ranking():
    lots = {"t": {"BIG": [TaxLot("BIG", 10.0, 500.0, "2020-01-01")], "SML": [TaxLot("SML", 100.0, 900.0, "2020-01-01")]}}
    e = _engine(lots, {"BIG": 100.0, "SML": 10.0})
    assert e.embedded_long_term_gain("t", YEAR) == pytest.approx(500.0 + 100.0)


def _inkind(accounts, amount):
    lots = {aid: {sym: [TaxLot(sym, qty, basis, "2020-01-01")] for sym, (qty, basis) in syms.items()}
            for aid, syms in accounts.items()}
    prices = {sym: 100.0 for syms in accounts.values() for sym in syms}
    prices.update({"CHEAP": 10.0})
    c = {"lot_engine": _engine(lots, prices), "account_registry": [
        {"id": aid, "tax": "taxable", "owner": 0, "type": "brokerage"} for aid in accounts]}
    bal = {aid: sum(q * prices[s] for s, (q, _b) in syms.items()) for aid, syms in accounts.items()}
    return c, bal


def test_account_ranking_follows_the_gain_a_gift_avoids_not_the_total_embedded_gain():
    # A: $1,000,000 at a 10% gain ($100,000 embedded).  B: $100,000 at an 80% gain ($80,000 embedded).
    # A $50,000 gift avoids $5,000 from A and $40,000 from B: B first, though A holds more total gain.
    c, bal = _inkind({"A": {"S1": (10_000.0, 900_000.0)}, "B": {"S2": (1_000.0, 20_000.0)}}, 50_000.0)
    res = donate_taxable_in_kind(c, bal, YEAR, 50_000.0, 0.0)
    assert res["by_account"] == {"B": pytest.approx(50_000.0)}
    assert res["gain_avoided"] == pytest.approx(40_000.0)
