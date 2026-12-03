"""Owner draw selection: lever, module switch and dependencies (Task 2.2)."""
from __future__ import annotations

import copy

import pytest

from src.module_catalog import CATALOG, feature_enabled, set_feature
from src.parsing.withdrawal_order import parse_owner_draw_selection


def _data(**rows):
    return {'Withdrawal Policy': {'Owner Selection': dict(rows)}}


def _c(*, on=True, members=2, lots=True):
    c = {'members': [{'dob_yr': 1962, 'dob_month': 1}, {'dob_yr': 1961, 'dob_month': 1}][:members],
         'plan_start': 2026,
         'lot_engine': type('L', (), {'use_lots': lots})()}
    set_feature(c, 'owner_draw_selection', on)
    return c


def _warn(c):
    return ' | '.join(c.get('config_contract_warnings', []))


def test_catalog_entry_is_optional_default_off_and_engine_participating():
    m = CATALOG['owner_draw_selection']
    assert m.optional and m.engine_participation and not m.default_on
    assert feature_enabled({}, 'owner_draw_selection') is False


def test_defaults_are_pro_rata():
    c = _c()
    parse_owner_draw_selection({}, c)
    assert c['owner_draw_mode'] == 'pro_rata'
    assert c['owner_draw_policy'] == {'pre_tax': 'pro_rata', 'taxable': 'pro_rata'}
    assert not c.get('config_contract_warnings')


def test_rows_are_read_when_the_switch_is_on():
    c = _c()
    parse_owner_draw_selection(_data(mode='Rules', pre_tax_policy='member_2_first', taxable_policy='low_gain_first'), c)
    assert c['owner_draw_mode'] == 'rules'
    assert c['owner_draw_policy'] == {'pre_tax': 'member_2_first', 'taxable': 'low_gain_first'}


def test_switch_off_ignores_the_rows_and_says_so():
    c = _c(on=False)
    parse_owner_draw_selection(_data(mode='rules', pre_tax_policy='member_2_first'), c)
    assert c['owner_draw_mode'] == 'pro_rata'
    assert 'switched off' in _warn(c)


def test_unknown_mode_warns_and_falls_back():
    c = _c()
    parse_owner_draw_selection(_data(mode='sometimes'), c)
    assert c['owner_draw_mode'] == 'pro_rata'
    assert "unknown mode 'sometimes'" in _warn(c)


def test_unknown_or_misplaced_policy_warns_and_falls_back():
    c = _c()
    parse_owner_draw_selection(_data(mode='rules', pre_tax_policy='low_gain_first', taxable_policy='oldest'), c)
    assert c['owner_draw_policy'] == {'pre_tax': 'pro_rata', 'taxable': 'pro_rata'}
    assert _warn(c).count('using pro_rata') == 2


def test_single_member_household_notice_and_no_rank():
    from src.owner_draw_policy import draw_rank
    c = _c(members=1)
    parse_owner_draw_selection(_data(mode='rules', pre_tax_policy='member_1_first'), c)
    assert 'one member' in _warn(c)
    c['account_registry'] = [{'id': 'a', 'owner_idx': 0, 'tax': 'pre_tax'}]
    assert draw_rank(c, 'pre_tax', 2030, {'a': 1.0}, h_age=70, w_age=70) == {}


def test_low_gain_first_without_lots_falls_back_with_a_notice():
    c = _c(lots=False)
    parse_owner_draw_selection(_data(mode='rules', taxable_policy='low_gain_first'), c)
    assert c['owner_draw_policy']['taxable'] == 'pro_rata'
    assert 'low_gain_first needs holdings lots' in _warn(c)


def test_policy_that_draws_an_under_59_half_member_first_adds_a_notice():
    c = _c()
    c['members'][1]['dob_yr'] = 1970
    parse_owner_draw_selection(_data(mode='rules', pre_tax_policy='member_2_first'), c)
    assert '10% early-distribution tax' in _warn(c)


def test_switch_off_with_rows_leaves_the_projection_unchanged():
    from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices
    from tests.test_frozen_sample_plan_golden_master_regression import _frozen_config
    from src.planning_engines import project
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        base_c = _frozen_config()
    base = project(copy.deepcopy(base_c))
    c = copy.deepcopy(base_c)
    set_feature(c, 'owner_draw_selection', False)
    parse_owner_draw_selection(_data(mode='rules', pre_tax_policy='member_2_first', taxable_policy='member_2_first'), c)
    rows = project(c)
    assert [r['total_nw'] for r in rows] == [r['total_nw'] for r in base]
    assert [r['total_tax'] for r in rows] == [r['total_tax'] for r in base]
