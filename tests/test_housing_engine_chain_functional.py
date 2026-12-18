"""The housing-engine chain against the real engine, on the frozen sample plan.

Design: documentation/archive/superpowers/specs/2026-12-17-housing-engine-chain-design.md.
The rules and the response shape are covered engine-free in
test_housing_engine_chain_unit.py; this file checks the two promises that only
a real run can: the chain leaves the location search's own answer exactly as
it was, and the sweep's points really are priced by the location search's
writer (so the chosen ZIP's price reaches the sweep).
"""
from __future__ import annotations

import json

import pytest

import src.housing_optimizer as ho
from src.housing import chain
from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices
from tests.plan_fixture import plan_config
from src.plan_config import ensure_engine_config

pytestmark = [pytest.mark.integration, pytest.mark.slow]

# Austin, with a ZIP price the state estimate would never produce.
TX = ho.Location(state='Texas', population_size=150000, zip_code='78701', city='Austin',
                 est_price=987_000.0)


def _config():
    c = plan_config()
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        c = ensure_engine_config(dict(c), source='test')
    # Keep the refine pass cheap; the sweep never spends more paths than the plan.
    c['mc_sims'] = 40
    return c


def _run(c0, **extra):
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        return ho.optimize_housing(
            c0, locations1=[TX], sale_window=ho.SaleWindow(2027, 2028),
            move1_window=ho.MoveWindow(2027, 2028), dispositions=('sell',),
            move1_action='buy', mortgage_rate_pct=0.065, **extra)


@pytest.fixture(scope='module')
def runs():
    c0 = _config()
    prices = []
    real_apply = chain._apply_candidate

    def spy(c2, cand, **kw):
        real_apply(c2, cand, **kw)
        prices.append(float(c2['next_housing_steps'][0]['purchase_price']))

    off = _run(c0)
    mp = pytest.MonkeyPatch()
    mp.setattr(chain, '_apply_candidate', spy)
    try:
        on = _run(c0, chain_schedule_search=True)
    finally:
        mp.undo()
    return off, on, prices


def test_the_chain_leaves_the_location_answer_untouched(runs):
    off, on, _prices = runs
    assert 'schedule_search' not in off
    rest = {k: v for k, v in on.items() if k != 'schedule_search'}
    assert json.dumps(rest, sort_keys=True, default=str) == json.dumps(off, sort_keys=True, default=str)


def test_the_sweep_starts_from_the_location_pick_and_keeps_its_rules(runs):
    off, on, _prices = runs
    block = on['schedule_search']
    assert block['ran'] is True
    rec = off['candidates'][0]
    assert block['from']['sale_year'] == rec['original_home']['sale_year']
    assert block['from']['step1'] == {
        'type': 'purchase', 'year': rec['moves'][0]['acquisition_year'],
        'label': f"Purchase / {rec['moves'][0]['acquisition_year']}"}
    assert any(c['is_location_pick'] for c in block['candidates']) or block['timing_changed']
    for c in block['candidates']:
        # move1_action='buy': no rent flip; dispositions=('sell',): never Keep;
        # no gap year between the sale and the move.
        assert c['step1']['type'] == 'purchase'
        assert c['sale_year'] != 0
        assert c['step1']['year'] <= c['sale_year'] + 1
        # Never own two homes at once (on by default): no buy before the sale.
        assert c['step1']['year'] >= c['sale_year']
    assert block['mc_calls'] >= 1 and block['deterministic_calls'] >= 1


def test_every_sweep_point_carries_the_zip_price(runs):
    _off, _on, prices = runs
    assert prices
    # The ZIP estimate is escalated to the move year, never replaced by the
    # state-level repricing Sheet 38 uses on its own.
    assert all(p >= 987_000.0 for p in prices)
