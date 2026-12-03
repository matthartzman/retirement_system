"""Owner draw selection in optimize mode on the frozen sample plan (Task 3.2)."""
from __future__ import annotations

import copy
import time

import pytest

import src.planning_engines as pe
from src.module_catalog import set_feature
from src.owner_draw_optimizer import PRO_RATA, return_neutral, swapped_deaths


@pytest.fixture(scope='module')
def frozen():
    from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices
    from tests.test_frozen_sample_plan_golden_master_regression import _frozen_config
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        return _frozen_config()


def _optimize_cfg(frozen):
    c = copy.deepcopy(frozen)
    set_feature(c, 'owner_draw_selection', True)
    c['owner_draw_mode'] = 'optimize'
    c['owner_draw_policy'] = dict(PRO_RATA)
    return c


def test_return_neutral_equalizes_returns_within_each_tax_type(frozen):
    assert frozen.get('account_returns'), 'the frozen plan should carry per-account returns'
    n = return_neutral(frozen)
    by_type = {}
    for a in frozen['account_registry']:
        if a['id'] in n['account_returns']:
            by_type.setdefault(a['tax'], set()).add(round(n['account_returns'][a['id']], 12))
    assert by_type and all(len(v) == 1 for v in by_type.values())
    assert frozen['account_returns'] != n['account_returns']   # the input is not mutated


def test_swapped_deaths_exchanges_the_death_years(frozen):
    s = swapped_deaths(frozen)
    assert (s['h_death_yr'], s['w_death_yr']) == (frozen['w_death_yr'], frozen['h_death_yr'])


def test_pro_rata_mode_leaves_the_config_unchanged(frozen):
    c = copy.deepcopy(frozen)
    set_feature(c, 'owner_draw_selection', True)
    out = pe.optimize_owner_draw_policy(c)
    assert 'owner_draw_optimization' not in out
    assert [r['total_nw'] for r in pe.project(copy.deepcopy(out))] == [r['total_nw'] for r in pe.project(copy.deepcopy(frozen))]


def test_switch_off_skips_the_selector(frozen):
    c = _optimize_cfg(frozen)
    set_feature(c, 'owner_draw_selection', False)
    assert 'owner_draw_optimization' not in pe.optimize_owner_draw_policy(c)


def test_optimize_records_candidates_and_never_lowers_neutral_net_worth(frozen, monkeypatch):
    calls = []
    real_mc = pe.monte_carlo
    monkeypatch.setattr(pe, 'monte_carlo', lambda *a, **k: calls.append(1) or real_mc(*a, **k))
    c = pe.optimize_owner_draw_policy(_optimize_cfg(frozen))
    res = c['owner_draw_optimization']
    assert res['candidates'], 'no candidate was scored'
    assert {x['tax_type'] for x in res['candidates']} == {'pre_tax', 'taxable'}
    assert res['final']['after_tax_terminal_nw'] >= res['baseline']['after_tax_terminal_nw'] - 1e-6
    assert c['owner_draw_policy'] == res['policy']
    assert len(calls) <= 2, 'Monte Carlo ran more than twice for owner selection'
    # the selector never re-enters: its stored policy projects in one pass with mode optimize
    rows = pe.project(copy.deepcopy(c))
    assert rows


def test_single_member_household_skips_with_a_notice(frozen):
    c = _optimize_cfg(frozen)
    c['members'] = c['members'][:1]
    out = pe.optimize_owner_draw_policy(c)
    assert out['owner_draw_optimization'] == {'skipped': 'single-member household'}
    assert any('one member' in w for w in out['config_contract_warnings'])


@pytest.mark.slow
def test_optimize_adds_at_most_60_seconds(frozen):
    c = _optimize_cfg(frozen)
    t0 = time.perf_counter()
    pe.optimize_owner_draw_policy(c)
    assert time.perf_counter() - t0 < 60.0


def test_a_winner_gets_the_feasibility_check_and_at_most_two_monte_carlo_runs(frozen, monkeypatch):
    import src.owner_draw_optimizer as odo
    monkeypatch.setattr(odo, 'MIN_GAIN', 0.0)      # force a winner on a plan where none clears $5,000
    calls = []
    real_mc = pe.monte_carlo
    monkeypatch.setattr(pe, 'monte_carlo', lambda *a, **k: calls.append(1) or real_mc(*a, **k))
    c = _optimize_cfg(frozen)
    set_feature(c, 'market_luck_stress_test', True)
    out = pe.optimize_owner_draw_policy(c)
    res = out['owner_draw_optimization']
    assert any(x['status'] == 'selected' for x in res['candidates'])
    assert res['feasibility']['checked'] is True and len(calls) == 2
    if res['feasibility']['passed']:
        assert out['owner_draw_policy'] != PRO_RATA
        assert res['final']['after_tax_terminal_nw'] >= res['baseline']['after_tax_terminal_nw']
    assert res['roth_recheck']['ran'] is False      # the frozen plan's Roth policy is not optimized


def test_monte_carlo_off_labels_the_choice_unchecked(frozen, monkeypatch):
    import src.owner_draw_optimizer as odo
    monkeypatch.setattr(odo, 'MIN_GAIN', 0.0)
    c = _optimize_cfg(frozen)
    set_feature(c, 'market_luck_stress_test', False)
    res = pe.optimize_owner_draw_policy(c)['owner_draw_optimization']
    assert res['feasibility'] == {'checked': False, 'reason': 'Monte Carlo is off; the choice is unchecked'}


def test_roth_recheck_switches_once_to_the_better_candidate(frozen):
    c = _optimize_cfg(frozen)
    cands = [
        {'label': 'No conversions', 'policy': 'none', 'feasibility_gate_met': True},
        {'label': 'Fixed 40k', 'policy': 'fixed_dollar', 'fixed_amount': 40_000.0, 'feasibility_gate_met': True},
    ]
    base = copy.deepcopy(c)
    base['owner_draw_mode'] = 'rules'
    policy = {'pre_tax': 'member_2_first', 'taxable': 'pro_rata'}
    scores = {}
    for cand in cands:
        over = {'roth_policy': cand['policy'], 'owner_draw_policy': policy}
        if 'fixed_amount' in cand:
            over['roth_fixed_amount'] = cand['fixed_amount']
        c2, rows = pe.run_scenario(base, over)
        scores[cand['label']] = pe._roth_strategy_metrics(c2, rows)['score']
    best = max(scores, key=scores.get)
    worst = min(scores, key=scores.get)
    c['roth_optimization'] = {'auto_optimized': True, 'candidates': cands, 'selected_label': worst,
                              'selected_policy': 'x'}
    out = pe._owner_roth_recheck(c, base, policy)
    assert out['ran'] and out['selected'] == best and out['changed'] is True
    assert c['roth_optimization']['selected_label'] == best
    # a second call finds the winner already selected and changes nothing
    assert pe._owner_roth_recheck(c, base, policy)['changed'] is False
