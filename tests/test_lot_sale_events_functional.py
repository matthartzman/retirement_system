"""Projection engine records the tax lots it sells as EvLotSale events (draw forecast, Phase 2).

Events are opt-in (``_record_lot_sales``), are not row keys, and never change a projected number.
"""
from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from plan_fixture import plan_config  # noqa: E402
from src.core import LotEngine  # noqa: E402
from src.plan_config import ensure_engine_config  # noqa: E402
from src.planning_engines import project  # noqa: E402


def _cfg(record: bool, **extra):
    c = ensure_engine_config(plan_config(), source='test')
    c['roth_policy'] = 'none'
    c['mc_paths'] = 5
    c['mc_sensitivity_sims'] = 1
    if record:
        c['_record_lot_sales'] = True
    c.update(extra)
    return ensure_engine_config(c, source='test')


def _run(record: bool, **extra):
    c = _cfg(record, **extra)
    rows = project(c)
    return c, rows


@pytest.fixture
def spy(monkeypatch):
    """Record every mutating lot-engine selection as (year, acct, requested, sold)."""
    calls = []
    orig = LotEngine.gain_on_withdrawal_detail

    def wrapper(self, account, amount, current_year=None, mutate=True):
        recs = orig(self, account, amount, current_year=current_year, mutate=mutate)
        if mutate and recs:
            calls.append((current_year, account, amount, sum(r['amount'] for r in recs)))
        return recs

    monkeypatch.setattr(LotEngine, 'gain_on_withdrawal_detail', wrapper)
    return calls


def test_withdrawal_events_equal_taxable_draw_realized_through_lot_engine(spy):
    c, _ = _run(True)
    events = c['_lot_sale_events']
    expected = defaultdict(float)
    for year, acct, _req, sold in spy:
        expected[(year, acct)] += sold
    assert expected, 'sample plan realizes no lot-engine draws; the test would be vacuous'
    got = defaultdict(float)
    for e in events:
        if e['reason'] == 'withdrawal':
            got[(e['year'], e['acct'])] += e['amount']
    assert set(got) == set(expected)
    for k, v in expected.items():
        assert got[k] == pytest.approx(v)
    for e in events:
        assert set(e) == {'year', 'acct', 'symbol', 'purchase_date', 'amount', 'basis', 'gain', 'long_term', 'reason'}


def test_no_events_without_flag():
    c, rows = _run(False)
    assert '_lot_sale_events' not in c
    assert rows


def test_flag_does_not_change_projected_rows():
    _, on = _run(True)
    _, off = _run(False)
    assert on == off


def test_tlh_and_gain_harvest_reasons_appear():
    from src.core import TaxLot
    c = _cfg(True, tlh_policy='apply', gain_harvest_policy='apply',
             tlh_min_loss_dollars=1.0, tlh_min_loss_pct=0.0, gain_harvest_min_gain_dollars=1.0)
    acct = next(iter(c['taxable_ids']))
    price = 100.0
    prices = dict(c['lot_engine'].prices)
    prices['ZZLOSS'] = price
    prices['ZZGAIN'] = price
    lots = c['lots_by_account']
    lots[acct] = {
        'ZZLOSS': [TaxLot('ZZLOSS', 1000.0, 150_000.0, '2020-01-01')],   # basis 150 vs price 100: loss
        'ZZGAIN': [TaxLot('ZZGAIN', 1000.0, 20_000.0, '2020-01-01')],    # basis 20 vs 100: gain
    }
    c['lot_engine'] = LotEngine(lots, prices, fallback_gain_fraction=c.get('trust_gain_fraction', 0.5), method='HIFO')
    project(c)
    reasons = {e['reason'] for e in c['_lot_sale_events']}
    assert 'tlh' in reasons and 'gain_harvest' in reasons
    tlh = next(e for e in c['_lot_sale_events'] if e['reason'] == 'tlh')
    assert tlh['gain'] < 0 and tlh['symbol'] == 'ZZLOSS'
    gh = next(e for e in c['_lot_sale_events'] if e['reason'] == 'gain_harvest')
    assert gh['gain'] > 0 and gh['long_term'] is True


def test_no_lot_events_when_lots_not_in_use():
    c = _cfg(True)
    c['lot_engine'] = LotEngine({}, {}, fallback_gain_fraction=0.5)
    project(c)
    assert c['_lot_sale_events'] == []
