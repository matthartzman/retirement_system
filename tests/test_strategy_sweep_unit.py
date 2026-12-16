"""Unit tests for src/strategy_sweep.py's run_sweep() (item 2.3, finding A4).

Exercises the shared enumerate/evaluate/rank/gate shape directly, isolated
from either real sweep's own scoring formula -- see planning_engines.py's
optimize_roth_conversion_strategy and reporting/sheets_strategy.py's SS
claim-age grid for the real call sites, both validated against the golden
master when this module was adopted.
"""
from __future__ import annotations

from src.strategy_sweep import run_sweep


def test_ranks_candidates_by_sort_key_descending():
    specs = [{'id': 'a'}, {'id': 'b'}, {'id': 'c'}]
    scores = {'a': 1.0, 'b': 3.0, 'c': 2.0}

    result = run_sweep(
        specs,
        lambda spec: {'score': scores[spec['id']], 'feasibility_gate_met': True},
        sort_key=lambda x: x['score'],
    )

    assert [c['id'] for c in result.candidates] == ['b', 'c', 'a']
    assert result.best['id'] == 'b'
    assert result.all_infeasible is False


def test_selects_best_from_feasible_subset_only():
    specs = [{'id': 'a'}, {'id': 'b'}]
    # 'a' scores higher but fails feasibility; 'b' must win despite scoring lower.
    metrics = {
        'a': {'score': 10.0, 'feasibility_gate_met': False},
        'b': {'score': 1.0, 'feasibility_gate_met': True},
    }

    result = run_sweep(
        specs,
        lambda spec: metrics[spec['id']],
        sort_key=lambda x: x['score'],
    )

    assert result.best['id'] == 'b'
    assert result.all_infeasible is False
    # Both candidates still appear, ranked, for disclosure -- feasibility only
    # restricts selection, not visibility.
    assert [c['id'] for c in result.candidates] == ['a', 'b']


def test_falls_back_to_full_ranked_set_when_everything_fails_the_gate():
    specs = [{'id': 'a'}, {'id': 'b'}]
    metrics = {
        'a': {'score': 1.0, 'feasibility_gate_met': False},
        'b': {'score': 2.0, 'feasibility_gate_met': False},
    }

    result = run_sweep(
        specs,
        lambda spec: metrics[spec['id']],
        sort_key=lambda x: x['score'],
    )

    assert result.all_infeasible is True
    assert result.best['id'] == 'b'  # top of the full set, not excluded


def test_empty_specs_returns_fallback_best():
    result = run_sweep(
        [],
        lambda spec: {},
        sort_key=lambda x: 0,
        fallback_best={'policy': 'none', 'label': 'No voluntary conversions'},
    )

    assert result.candidates == []
    assert result.all_infeasible is False
    assert result.best == {'policy': 'none', 'label': 'No voluntary conversions'}


def test_empty_specs_with_no_fallback_returns_empty_best():
    result = run_sweep([], lambda spec: {}, sort_key=lambda x: 0)

    assert result.best == {}


def test_merges_spec_fields_with_evaluate_fn_metrics():
    specs = [{'label': 'candidate-1', 'target_rate': 0.24}]

    result = run_sweep(
        specs,
        lambda spec: {'score': 5.0, 'feasibility_gate_met': True},
        sort_key=lambda x: x['score'],
    )

    assert result.candidates[0]['label'] == 'candidate-1'
    assert result.candidates[0]['target_rate'] == 0.24
    assert result.candidates[0]['score'] == 5.0


def test_custom_feasibility_key():
    specs = [{'id': 'a'}, {'id': 'b'}]
    metrics = {
        'a': {'score': 5.0, 'passes': False},
        'b': {'score': 1.0, 'passes': True},
    }

    result = run_sweep(
        specs,
        lambda spec: metrics[spec['id']],
        sort_key=lambda x: x['score'],
        feasibility_key='passes',
    )

    assert result.best['id'] == 'b'


def _three_feasible():
    specs = [{'id': 'a'}, {'id': 'b'}, {'id': 'c'}]
    scores = {'a': 3.0, 'b': 2.0, 'c': 1.0}
    return specs, (lambda spec: {'score': scores[spec['id']], 'feasibility_gate_met': True})


def test_exact_recheck_moves_to_the_next_pick_when_the_fast_pick_fails():
    specs, evaluate = _three_feasible()
    exact = {'a': 0.90, 'b': 0.97, 'c': 0.99}
    result = run_sweep(specs, evaluate, sort_key=lambda x: x['score'],
                       exact_recheck=lambda cand: exact[cand['id']], exact_threshold=0.95)
    assert result.best['id'] == 'b'
    assert result.exact_recheck == {'ran': True, 'checked': 2, 'gate_met': True, 'threshold': 0.95,
                                    'fast_pick_kept': False}
    assert result.candidates[0]['exact_feasibility_probability'] == 0.90
    assert 'exact_feasibility_probability' not in result.candidates[2]


def test_exact_recheck_keeps_the_fast_pick_and_says_so_when_none_pass():
    specs, evaluate = _three_feasible()
    result = run_sweep(specs, evaluate, sort_key=lambda x: x['score'],
                       exact_recheck=lambda cand: 0.5, exact_threshold=0.95, exact_recheck_top=2)
    assert result.best['id'] == 'a'
    assert result.exact_recheck['gate_met'] is False
    assert result.exact_recheck['checked'] == 2


def test_no_exact_recheck_unless_asked():
    specs, evaluate = _three_feasible()
    result = run_sweep(specs, evaluate, sort_key=lambda x: x['score'])
    assert result.exact_recheck == {}
