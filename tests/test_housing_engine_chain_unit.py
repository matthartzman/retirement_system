"""The housing-engine chain: "Where to live" feeds "When to move".

Design: documentation/archive/superpowers/specs/2026-12-17-housing-engine-chain-design.md.

Engine-free. The sweep's scorer and ``run_scenario`` are replaced with rigged
stand-ins, the same technique test_housing_comparison_coarse_descent_unit.py
uses, so the hooks, the rules and the response block are observable without a
projection. The engine-backed check is in test_housing_engine_chain_functional.py.
"""
from __future__ import annotations

import pytest

import src.housing.chain as chain
import src.housing_comparison as hc
from src.housing.chain import (
    ChainRequest,
    _chain_rules,
    candidate_from_trajectory,
    chain_schedule_search,
    trajectory_from_candidate,
)
from src.housing.models import (
    FamilyPresence,
    HousingCandidate,
    Location,
    Move,
    OriginalHome,
    ScoredCandidate,
)
from src.housing_comparison import Trajectory, _coarse_descent

TX = Location(state='Texas', population_size=150000, zip_code='78701', city='Austin')
FL = Location(state='Florida', population_size=300000, zip_code='33101', city='Miami')


def _cand(disposition='sell', sale_year=2030, m1=('buy', 2030), m2=None, m2_mode='sequential'):
    moves = [Move(index=1, acquisition_year=m1[1], action=m1[0], location=TX)]
    if m2 is not None:
        moves.append(Move(index=2, acquisition_year=m2[1], action=m2[0], location=FL, mode=m2_mode))
    return HousingCandidate(original_home=OriginalHome(disposition=disposition, sale_year=sale_year),
                            moves=tuple(moves))


def _req(**kw):
    base = dict(dispositions=('sell', 'keep'))
    base.update(kw)
    return ChainRequest(**base)


# ---- the trajectory <-> candidate round trip --------------------------------

def test_a_candidate_reads_as_the_sweeps_trajectory():
    traj = trajectory_from_candidate(_cand(m2=('rent', 2036)))
    assert traj == Trajectory(sale_year=2030, step1=('purchase', 2030), step2=('rent', 2036))


def test_a_kept_home_reads_as_the_never_sell_sentinel():
    assert trajectory_from_candidate(_cand('keep', None, m1=('rent', 2030))).sale_year == hc.NEVER_SELL


def test_round_trip_keeps_locations_and_move2_mode():
    pick = _cand(m2=('buy', 2036), m2_mode='concurrent')
    back = candidate_from_trajectory(pick, Trajectory(2031, ('rent', 2031), ('purchase', 2038)))
    assert back.original_home == OriginalHome('sell', 2031)
    assert [(m.action, m.acquisition_year, m.location, m.mode) for m in back.moves] == [
        ('rent', 2031, TX, 'sequential'), ('buy', 2038, FL, 'concurrent')]


def test_sale_year_zero_becomes_keep_and_a_year_becomes_sell():
    pick = _cand()
    assert candidate_from_trajectory(pick, Trajectory(0, ('rent', 2030), None)).original_home \
        == OriginalHome('keep', None)
    pick_keep = _cand('keep', None, m1=('rent', 2030))
    assert candidate_from_trajectory(pick_keep, Trajectory(2029, ('rent', 2030), None)).original_home \
        == OriginalHome('sell', 2029)


def test_a_rental_disposition_keeps_its_own_name():
    pick = _cand('rent_out', None, m1=('rent', 2030))
    assert candidate_from_trajectory(pick, Trajectory(0, ('rent', 2031), None)).original_home \
        == OriginalHome('rent_out', None)


# ---- the rules the sweep must obey (design section 3.2) -----------------------

def test_a_sequential_move2_must_come_after_move1():
    allowed = _chain_rules(_cand(m1=('rent', 2030), m2=('rent', 2034)), _req())
    assert allowed(Trajectory(2030, ('rent', 2030), ('rent', 2031)))
    assert not allowed(Trajectory(2030, ('rent', 2031), ('rent', 2031)))


def test_a_concurrent_move2_is_not_held_to_move_order():
    allowed = _chain_rules(_cand(m1=('rent', 2030), m2=('rent', 2034), m2_mode='concurrent'), _req())
    assert allowed(Trajectory(2030, ('rent', 2031), ('rent', 2030)))


def test_a_gap_year_between_sale_and_move1_is_refused():
    allowed = _chain_rules(_cand(m1=('rent', 2030)), _req())
    assert allowed(Trajectory(2030, ('rent', 2031), None))
    assert not allowed(Trajectory(2030, ('rent', 2032), None))


def test_dual_ownership_is_refused_only_when_the_box_is_on():
    pick = _cand(m1=('buy', 2030))
    owns_two = Trajectory(2031, ('purchase', 2030), None)  # buys before the sale
    assert not _chain_rules(pick, _req())(owns_two)
    assert _chain_rules(pick, _req(no_dual_ownership=False))(owns_two)


def test_a_buy_or_rent_flip_needs_the_action_left_on_auto():
    pick = _cand(m1=('rent', 2030))
    flip = Trajectory(2030, ('purchase', 2030), None)
    assert _chain_rules(pick, _req(move1_action='auto'))(flip)
    assert not _chain_rules(pick, _req(move1_action='rent'))(flip)


def test_sell_or_keep_only_among_the_dispositions_the_search_used():
    pick = _cand(m1=('rent', 2030))
    keep = Trajectory(0, ('rent', 2030), None)
    assert _chain_rules(pick, _req(dispositions=('sell', 'keep')))(keep)
    assert not _chain_rules(pick, _req(dispositions=('sell',)))(keep)
    pick_keep = _cand('keep', None, m1=('rent', 2030))
    assert not _chain_rules(pick_keep, _req(dispositions=('keep',)))(Trajectory(2030, ('rent', 2030), None))


def test_a_rental_disposition_holds_its_sale_year():
    pick = _cand('rent_then_sell', 2034, m1=('rent', 2030))
    allowed = _chain_rules(pick, _req(dispositions=('rent_then_sell',)))
    assert allowed(Trajectory(2034, ('rent', 2031), None))
    assert not allowed(Trajectory(2035, ('rent', 2030), None))


def test_family_presence_is_enforced():
    presence = FamilyPresence(zip_code='78701', radius_miles=25, from_year=2030, through_year=2040)
    coords = {'78701': (30.27, -97.74), '33101': (25.77, -80.19)}
    pick = _cand(m1=('rent', 2030), m2=('rent', 2045))
    allowed = _chain_rules(pick, _req(family_presence=presence, family_coords=coords))
    assert allowed(Trajectory(2030, ('rent', 2030), ('rent', 2044)))
    # Moving to Miami inside the presence window leaves the 25-mile radius.
    assert not allowed(Trajectory(2030, ('rent', 2030), ('rent', 2038)))


# ---- the sweep's two hooks --------------------------------------------------

def _synthetic_config():
    def _step(typ, year):
        return {'type': typ, 'start_year': year, 'end_year': 0, 'state': 'TX',
                'purchase_price': 400000.0, 'monthly_rent': 0.0}
    return {'plan_start': 2026, 'plan_end': 2060, 'home_sale_yr': 2030,
            'next_housing_steps': [_step('purchase', 2030)]}


def _rig_scorer(monkeypatch, peak, seen):
    def fake(c, traj, base_lcv, *, skip_mc, mc_sims, apply_trajectory=None):
        seen.append((traj, skip_mc, apply_trajectory))
        # Separable, so coordinate descent climbs to ``peak`` from anywhere.
        value = 1.0 if peak is None else 100.0 - abs(traj.sale_year - peak.sale_year) \
            - abs(traj.step1[1] - peak.step1[1]) - (traj.step1[0] != peak.step1[0])
        return {'objective_value': value, 'lcv_score': value, 'mc_success_rate': None if skip_mc else 0.9,
                'feasibility_probability': 0.0 if skip_mc else 0.99,
                'feasibility_gate_met': not skip_mc, 'scored_with_monte_carlo': not skip_mc}
    monkeypatch.setattr(hc, '_score_trajectory', fake)
    monkeypatch.setattr(hc, 'compute_baseline_lcv_and_eltr', lambda c, rows: {'lcv': 0.0})


def test_without_hooks_the_sweep_takes_its_own_path(monkeypatch):
    """Sheet 38's call: no apply hook reaches the scorer, and every axis point is tried."""
    seen = []
    peak = Trajectory(2032, ('purchase', 2032), None)
    _rig_scorer(monkeypatch, peak, seen)
    out = hc.sweep_housing_trajectories(_synthetic_config(), [])
    assert all(apply is None for _t, _m, apply in seen)
    assert out['recommended']['trajectory'] == peak
    assert out['configured_objective_value'] == 96.0


def test_is_allowed_keeps_a_refused_peak_out_of_both_passes(monkeypatch):
    seen = []
    peak = Trajectory(2032, ('purchase', 2032), None)
    _rig_scorer(monkeypatch, peak, seen)
    out = hc.sweep_housing_trajectories(
        _synthetic_config(), [], is_allowed=lambda t: t.step1[1] != 2032 and t.sale_year != 2032)
    scored = {t for t, _m, _a in seen}
    assert peak not in scored
    assert all(t.step1[1] != 2032 and t.sale_year != 2032 for t in scored)
    assert out['recommended']['trajectory'] != peak


def test_the_apply_hook_reaches_every_scored_point(monkeypatch):
    seen = []
    _rig_scorer(monkeypatch, None, seen)
    hook = lambda c2, traj: None  # noqa: E731
    hc.sweep_housing_trajectories(_synthetic_config(), [], apply_trajectory=hook)
    assert seen and all(apply is hook for _t, _m, apply in seen)


def test_coarse_descent_filters_an_axis_but_keeps_the_running_best():
    start = Trajectory(2030, ('purchase', 2030), None)
    axes = {'sale_year': [0, 2029, 2030, 2031], 'step1': [('purchase', 2030)], 'step2': [None]}
    best, cands = _coarse_descent(axes, ('sale_year', 'step1', 'step2'), start,
                                  lambda t: {'objective_value': float(t.sale_year)},
                                  is_allowed=lambda t: t.sale_year != 2031)
    assert sorted(c['value'] for c in cands['sale_year']) == [0, 2029, 2030]
    assert best.sale_year == 2030


# ---- the response block --------------------------------------------------------

def test_no_candidate_reports_why_instead_of_running(monkeypatch):
    monkeypatch.setattr(chain._pe, 'run_scenario', lambda *a, **k: pytest.fail('engine ran'))
    out = chain_schedule_search({}, None, _req())
    assert out == {'ran': False, 'reason': out['reason']} and 'no candidate' in out['reason']


def test_the_block_reports_the_pick_the_recommendation_and_the_change(monkeypatch):
    pick = ScoredCandidate(candidate=_cand(m1=('rent', 2030)), net_worth=1.0, lifetime_cost=1.0,
                           mc_success_rate=None, sec121_exclusion_lost=[False])
    start = trajectory_from_candidate(pick.candidate)
    better = Trajectory(2031, ('rent', 2031), None)
    monkeypatch.setattr(chain._pe, 'run_scenario', lambda c0, mutate=None: ({'x': 1}, [{'year': 2026}]))
    captured = {}

    def fake_sweep(c, rows, *, apply_trajectory, is_allowed):
        captured['allowed'] = is_allowed
        ranked = [
            {'trajectory': better, 'lcv_score': 120.0, 'objective_value': 120.0, 'mc_success_rate': 0.91,
             'feasibility_gate_met': True, 'rank_score': 100},
            {'trajectory': start, 'lcv_score': 100.0, 'objective_value': 100.0, 'mc_success_rate': 0.9,
             'feasibility_gate_met': True, 'rank_score': 0},
        ]
        return {'configured': start, 'recommended': ranked[0], 'refine_candidates': ranked,
                'configured_objective_value': 100.0, 'all_infeasible': False,
                'deterministic_calls': 7, 'mc_calls': 2}

    monkeypatch.setattr(chain._hc, 'sweep_housing_trajectories', fake_sweep)
    out = chain_schedule_search({}, pick, _req())
    assert out['ran'] and out['objective'] == 'lcv' and out['timing_changed']
    assert out['from']['label'] == 'Sale: 2030 · Move 1: Rent / 2030'
    assert out['recommended']['step1'] == {'type': 'rent', 'year': 2031, 'label': 'Rent / 2031'}
    assert out['lcv_change'] == pytest.approx(20.0)
    assert [c['is_location_pick'] for c in out['candidates']] == [False, True]
    assert out['locations'] == [{'move': 1, 'zip_code': '78701', 'city': 'Austin', 'state': 'Texas'}]
    assert (out['deterministic_calls'], out['mc_calls']) == (7, 2)
    assert captured['allowed'](start)


# ---- optimize_housing: off by default ----------------------------------------

def test_optimize_housing_without_the_flag_never_reaches_the_chain(monkeypatch):
    import src.housing.optimizer as opt
    from src.housing.models import MoveWindow, SaleWindow

    monkeypatch.setattr(opt, '_run_engine', lambda *a, **k: ({}, []))  # every candidate unscored
    monkeypatch.setattr(chain, 'chain_schedule_search', lambda *a, **k: pytest.fail('chain ran'))
    out = opt.optimize_housing({}, locations1=[TX], sale_window=SaleWindow(2030, 2030),
                               move1_window=MoveWindow(2030, 2030))
    assert 'schedule_search' not in out


def test_optimize_housing_with_the_flag_and_no_candidate_says_so(monkeypatch):
    import src.housing.optimizer as opt
    from src.housing.models import MoveWindow, SaleWindow

    monkeypatch.setattr(opt, '_run_engine', lambda *a, **k: ({}, []))
    out = opt.optimize_housing({}, locations1=[TX], sale_window=SaleWindow(2030, 2030),
                               move1_window=MoveWindow(2030, 2030), chain_schedule_search=True)
    assert out['schedule_search']['ran'] is False
