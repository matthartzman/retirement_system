"""LotEngine.gain_on_withdrawal_detail: rich per-lot sale records.

The detail method runs the same lot selection as gain_on_withdrawal; the legacy
method is a thin wrapper, so its return value must not change.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.core import LotEngine, TaxLot  # noqa: E402


def _engine(method='HIFO'):
    lots = {'A': {'X': [
        TaxLot('X', 10, 500.0, '2020-01-01'),    # basis 50/sh, long-term
        TaxLot('X', 10, 900.0, '2021-03-01'),    # basis 90/sh, long-term
        TaxLot('X', 10, 990.0, '2026-02-01'),    # basis 99/sh, short-term in 2026
    ]}}
    return LotEngine(lots, {'X': 100.0}, fallback_gain_fraction=0.5, method=method)


def test_detail_and_wrapper_agree():
    d_eng, w_eng = _engine(), _engine()
    recs = d_eng.gain_on_withdrawal_detail('A', 1500.0, current_year=2026)
    gain, consumed = w_eng.gain_on_withdrawal('A', 1500.0, current_year=2026)
    assert gain == pytest.approx(sum(r['gain'] for r in recs))
    assert consumed == [(r['symbol'], r['amount'], r['gain']) for r in recs]


def test_hifo_sells_long_term_first_even_if_short_term_basis_is_higher():
    recs = _engine().gain_on_withdrawal_detail('A', 1500.0, current_year=2026)
    assert [r['purchase_date'] for r in recs] == ['2021-03-01', '2020-01-01']
    assert all(r['long_term'] for r in recs)
    assert recs[0]['amount'] == pytest.approx(1000.0) and recs[0]['basis'] == pytest.approx(900.0)
    assert recs[0]['gain'] == pytest.approx(100.0)
    assert recs[1]['amount'] == pytest.approx(500.0) and recs[1]['basis'] == pytest.approx(250.0)
    assert recs[1]['gain'] == pytest.approx(250.0)


def test_short_term_lot_flagged_when_reached():
    recs = _engine().gain_on_withdrawal_detail('A', 3000.0, current_year=2026)
    assert recs[-1]['purchase_date'] == '2026-02-01' and recs[-1]['long_term'] is False


def test_preview_does_not_mutate_and_real_call_does():
    eng = _engine()
    lot = eng.lots['A']['X'][1]
    before = (lot.qty, lot.cost_basis)
    eng.gain_on_withdrawal_detail('A', 500.0, current_year=2026, mutate=False)
    assert (lot.qty, lot.cost_basis) == before
    eng.gain_on_withdrawal_detail('A', 500.0, current_year=2026, mutate=True)
    assert lot.qty == pytest.approx(5.0) and lot.cost_basis == pytest.approx(450.0)


def test_no_lots_fallback_returns_no_records_and_wrapper_keeps_flat_fraction():
    eng = LotEngine({}, {}, fallback_gain_fraction=0.4)
    assert eng.use_lots is False
    assert eng.gain_on_withdrawal_detail('A', 1000.0, current_year=2026) == []
    assert eng.gain_on_withdrawal('A', 1000.0, current_year=2026) == (pytest.approx(400.0), [])
    eng2 = LotEngine({'A': {}}, {'X': 100.0}, fallback_gain_fraction=0.4)
    assert eng2.gain_on_withdrawal('B', 1000.0) == (pytest.approx(400.0), [])
