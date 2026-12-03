"""Tiered splitter and rank-from-priority (owner draw selection, Task 1.1)."""
from __future__ import annotations

import pytest

from src.engine_kernels import _draw_pro_rata_accounts, draw_across_accounts
from src.owner_draw_policy import priority_rank

IDS = ['a', 'b', 'c']


def _bal():
    return {'a': 100.0, 'b': 200.0, 'c': 300.0}


def test_empty_rank_equals_pro_rata():
    out = draw_across_accounts(_bal(), IDS, 60, {})
    assert out == pytest.approx({'a': 10, 'b': 20, 'c': 30})
    assert out == _draw_pro_rata_accounts(_bal(), IDS, 60)


def test_none_rank_equals_pro_rata():
    assert draw_across_accounts(_bal(), IDS, 60) == _draw_pro_rata_accounts(_bal(), IDS, 60)


def test_lowest_tier_drains_first_then_spills():
    bal = _bal()
    out = draw_across_accounts(bal, IDS, 360, {'c': 1})
    assert out == pytest.approx({'c': 300, 'a': 20, 'b': 40})
    assert bal['c'] == pytest.approx(0.0)
    assert sum(out.values()) == pytest.approx(360)


def test_equal_ranks_share_pro_rata():
    out = draw_across_accounts(_bal(), IDS, 30, {'a': 1, 'b': 1})
    assert out == pytest.approx({'a': 10, 'b': 20})


def test_unknown_id_in_rank_is_ignored():
    out = draw_across_accounts(_bal(), IDS, 60, {'zz': 1})
    assert out == _draw_pro_rata_accounts(_bal(), IDS, 60)


def test_balances_are_reduced_by_the_draw():
    bal = _bal()
    draw_across_accounts(bal, IDS, 150, {'b': 1})
    assert bal == pytest.approx({'a': 100, 'b': 50, 'c': 300})


def test_total_equals_proportional_total_when_short():
    out = draw_across_accounts(_bal(), IDS, 10_000, {'b': 1, 'a': 2})
    assert sum(out.values()) == pytest.approx(600)


def test_priority_rank_only_ids_of_the_tax_type():
    c = {
        'account_registry': [
            {'id': 'P1', 'tax': 'pre_tax', 'owner_idx': 0},
            {'id': 'P2', 'tax': 'pre_tax', 'owner_idx': 1},
            {'id': 'T1', 'tax': 'taxable', 'owner_idx': 0},
        ],
        'account_draw_priority': {'P2': 1, 'T1': 2, 'gone': 3},
    }
    assert priority_rank(c, 'pre_tax') == {'P2': 1}
    assert priority_rank(c, 'taxable') == {'T1': 2}
    assert priority_rank(c, 'roth') == {}


def test_priority_rank_empty_without_priority():
    c = {'account_registry': [{'id': 'P1', 'tax': 'pre_tax', 'owner_idx': 0}]}
    assert priority_rank(c, 'pre_tax') == {}
    assert priority_rank({}, 'pre_tax') == {}
