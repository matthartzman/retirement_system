"""Named owner draw policies and the once-a-year rank (owner draw selection, Task 2.1)."""
from __future__ import annotations

import pytest

from src.module_catalog import set_feature
from src.owner_draw_policy import POLICIES, draw_rank, year_rank


class _FakeLots:
    """Preview-only lot engine: gain is a fixed fraction of the sale; counts mutations."""
    use_lots = True
    fallback = 0.5

    def __init__(self, fractions):
        self.fractions = fractions
        self.mutations = 0

    def _has_lots(self, aid):
        return True

    def gain_on_withdrawal(self, aid, amount, current_year=None, mutate=True):
        if mutate:
            self.mutations += 1
        return amount * self.fractions[aid], []


def _cfg(tax='pre_tax', *, mode='rules', policy='member_2_first', extra=None):
    reg = [{'id': f'{tax}_{o}{n}', 'owner_idx': o, 'tax': tax, 'acct_type': 'traditional_ira'}
           for o in (0, 1) for n in (1, 2)]
    c = {'account_registry': reg, 'owner_draw_mode': mode,
         'owner_draw_policy': {tax: policy}, 'members': [{}, {}]}
    set_feature(c, 'owner_draw_selection', True)
    c.update(extra or {})
    return c


def _bal(c, v=100_000.0):
    return {a['id']: v for a in c['account_registry']}


def _rank(c, tax='pre_tax', **kw):
    kw.setdefault('h_age', 70)
    kw.setdefault('w_age', 70)
    return draw_rank(c, tax, 2030, _bal(c), **kw)


def test_policies_table():
    assert POLICIES == {'pre_tax': ('pro_rata', 'member_1_first', 'member_2_first', 'rmd_pressure'),
                        'taxable': ('pro_rata', 'member_1_first', 'member_2_first', 'low_gain_first')}


def test_member_2_first_ranks_owner_1_ids_first():
    r = _rank(_cfg(policy='member_2_first'))
    assert r['pre_tax_11'] == r['pre_tax_12'] == 1
    assert r['pre_tax_01'] == r['pre_tax_02'] == 2


def test_member_1_first_ranks_owner_0_ids_first():
    r = _rank(_cfg(policy='member_1_first'))
    assert r['pre_tax_01'] == r['pre_tax_02'] == 1
    assert r['pre_tax_11'] == r['pre_tax_12'] == 2


def test_rmd_pressure_puts_an_under_59_half_member_last():
    r = _rank(_cfg(policy='rmd_pressure', extra={'h_rmd_start_age': 73, 'w_rmd_start_age': 73}),
              h_age=64, w_age=57)
    assert r['pre_tax_11'] > r['pre_tax_01']          # member 2 (57) last
    r = _rank(_cfg(policy='rmd_pressure', extra={'h_rmd_start_age': 73, 'w_rmd_start_age': 73}),
              h_age=57, w_age=64)
    assert r['pre_tax_01'] > r['pre_tax_11']


def test_rmd_pressure_an_exception_lifts_the_penalty_order():
    c = _cfg(policy='rmd_pressure', extra={'early_dist_exceptions': {1: {'disability_year': 2029}},
                                           'h_rmd_start_age': 75, 'w_rmd_start_age': 73})
    r = _rank(c, h_age=64, w_age=57)
    # no exposed member now: the earlier RMD start year (member 2, start age 73 at age 57 is later;
    # member 1 reaches 75 at 64 in 2041, member 2 reaches 73 at 57 in 2046) goes first
    assert r['pre_tax_01'] < r['pre_tax_11']


def test_rmd_pressure_earlier_rmd_start_first():
    c = _cfg(policy='rmd_pressure', extra={'h_rmd_start_age': 73, 'w_rmd_start_age': 75})
    r = _rank(c, h_age=65, w_age=65)
    assert r['pre_tax_01'] < r['pre_tax_11']


def test_low_gain_first_orders_by_gain_and_changes_no_lot():
    c = _cfg('taxable', policy='low_gain_first')
    fr = {'taxable_01': 0.6, 'taxable_02': 0.6, 'taxable_11': 0.1, 'taxable_12': 0.1}
    c['lot_engine'] = _FakeLots(fr)
    r = _rank(c, 'taxable', amount=50_000.0)
    assert r['taxable_11'] == r['taxable_12'] == 1
    assert r['taxable_01'] == r['taxable_02'] == 2
    assert c['lot_engine'].mutations == 0


def test_low_gain_first_counts_basis_free_dollars_as_zero_gain():
    c = _cfg('taxable', policy='low_gain_first')
    fr = {'taxable_01': 0.1, 'taxable_02': 0.1, 'taxable_11': 0.6, 'taxable_12': 0.6}
    c['lot_engine'] = _FakeLots(fr)
    free = {'taxable_11': 1e9, 'taxable_12': 1e9}
    r = _rank(c, 'taxable', amount=50_000.0, basis_free=free)
    assert r['taxable_11'] == r['taxable_12'] == 1


def test_low_gain_first_without_lots_is_pro_rata():
    assert _rank(_cfg('taxable', policy='low_gain_first'), 'taxable') == {}


def test_switch_off_returns_empty():
    c = _cfg()
    set_feature(c, 'owner_draw_selection', False)
    assert _rank(c) == {}


def test_pro_rata_mode_returns_empty():
    assert _rank(_cfg(mode='pro_rata')) == {}


def test_pro_rata_policy_returns_empty():
    assert _rank(_cfg(policy='pro_rata')) == {}


def test_single_member_returns_empty():
    c = _cfg()
    c['account_registry'] = [a for a in c['account_registry'] if a['owner_idx'] == 0]
    assert _rank(c) == {}


def test_a_deceased_member_returns_empty():
    assert _rank(_cfg(), w_alive=False) == {}


def test_user_priority_wins():
    c = _cfg(extra={'account_draw_priority': {'pre_tax_01': 1}})
    assert _rank(c) == {'pre_tax_01': 1}


def test_year_rank_is_computed_once_and_stored():
    c = _cfg(policy='member_2_first')
    row = {'h_age': 70, 'w_age': 70}
    first = year_rank(c, row, 'pre_tax', 2030, _bal(c))
    assert row['_owner_draw_rank'] == {'pre_tax': first}
    c['owner_draw_policy']['pre_tax'] = 'member_1_first'      # a later change must not alter the year
    assert year_rank(c, row, 'pre_tax', 2030, _bal(c)) is first


def test_year_rank_leaves_the_row_alone_when_empty():
    c = _cfg(mode='pro_rata')
    row = {}
    assert year_rank(c, row, 'pre_tax', 2030, _bal(c)) == {}
    assert row == {}
