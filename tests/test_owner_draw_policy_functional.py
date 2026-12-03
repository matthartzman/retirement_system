"""Owner draw policies through the kernels and a whole projection (Task 2.1)."""
from __future__ import annotations

import copy

import pytest

from src.early_distribution import early_distribution_tax
from src.engine_kernels import withdraw_pretax_elective
from src.module_catalog import set_feature
from src.owner_draw_policy import draw_rank


def _two_member_plan(policy):
    reg = [{'id': f'ira_{o}', 'owner_idx': o, 'tax': 'pre_tax', 'acct_type': 'traditional_ira', 'rmd': True}
           for o in (0, 1)]
    c = {'account_registry': reg, 'owner_draw_mode': 'rules', 'owner_draw_policy': {'pre_tax': policy},
         'members': [{'dob_yr': 1962, 'dob_month': 1}, {'dob_yr': 1969, 'dob_month': 1}]}
    set_feature(c, 'owner_draw_selection', True)
    return c


def _early_tax(policy):
    c = _two_member_plan(policy)
    bal = {'ira_0': 400_000.0, 'ira_1': 400_000.0}
    rank = draw_rank(c, 'pre_tax', 2026, bal, h_age=64, w_age=57)
    res = withdraw_pretax_elective(c, bal, 60_000.0, 0.0, 0.0, 2026, 'mfj', 1e9, 1e9, 0.0,
                                   respect_tax_caps=False, rank=rank)
    tax, _base = early_distribution_tax(0.10, 2026, res['by_account'], c['account_registry'],
                                        c['members'], {})
    return res, tax


def test_member_1_first_has_lower_early_distribution_tax_than_pro_rata():
    pro, pro_tax = _early_tax('pro_rata')
    first, first_tax = _early_tax('member_1_first')
    assert pro_tax > 0
    assert first_tax == pytest.approx(0.0)
    assert first['amount'] == pytest.approx(pro['amount'])          # same dollars, other owner
    assert set(first['by_account']) == {'ira_0'}


def test_rmd_pressure_avoids_the_under_59_half_member():
    res, tax = _early_tax('rmd_pressure')
    assert set(res['by_account']) == {'ira_0'} and tax == pytest.approx(0.0)


# ---- whole projection on the frozen sample plan ---------------------------------

@pytest.fixture(scope='module')
def frozen():
    from tests.golden_pricing import FROZEN_GOLDEN_MASTER_PRICES, frozen_holdings_prices
    from tests.test_frozen_sample_plan_golden_master_regression import _frozen_config
    with frozen_holdings_prices(FROZEN_GOLDEN_MASTER_PRICES):
        return _frozen_config()


def _run(c, **over):
    from src.planning_engines import project
    c2 = copy.deepcopy(c)
    c2.update(over)
    return project(c2)


def _rules(c, pre='member_1_first', tax='pro_rata'):
    cc = copy.deepcopy(c)
    set_feature(cc, 'owner_draw_selection', True)
    return {'owner_draw_mode': 'rules', 'owner_draw_policy': {'pre_tax': pre, 'taxable': tax}, 'opt': cc.get('opt')}


def test_pro_rata_mode_is_identical_to_baseline(frozen):
    base = _run(frozen)
    again = _run(frozen, owner_draw_mode='pro_rata', owner_draw_policy={'pre_tax': 'member_1_first'})
    assert [r['total_nw'] for r in base] == [r['total_nw'] for r in again]
    assert not any('_owner_draw_rank' in r for r in again)


def test_rules_mode_changes_who_is_drawn_and_keeps_the_bridge_reconciled(frozen):
    from src.data_io import summarize_validation
    base = _run(frozen)
    over = _rules(frozen, pre='member_2_first', tax='member_2_first')
    rows = _run(frozen, **over)
    ranked = [r for r in rows if r.get('_owner_draw_rank')]
    assert ranked, 'the policy never produced a rank on a two-member plan'
    c2 = copy.deepcopy(frozen)
    c2.update(over)
    assert summarize_validation(rows, c2)['warn_count'] == summarize_validation(base, frozen)['warn_count']
    # the policy moves dollars between owners, never the household's total draw
    assert abs(sum(r['ira_wd'] for r in rows) - sum(r['ira_wd'] for r in base)) < 0.05 * sum(r['ira_wd'] for r in base)
    assert [r['total_nw'] for r in rows] != [r['total_nw'] for r in base]


def test_taxable_top_up_passes_reuse_the_first_rank_and_the_total_is_unchanged():
    from src.engine_kernels import withdraw_taxable_trust
    from src.owner_draw_policy import year_rank
    reg = [{'id': f't{o}{n}', 'owner_idx': o, 'tax': 'taxable', 'acct_type': 'brokerage'}
           for o in (0, 1) for n in (1, 2)]
    c = {'account_registry': reg, 'owner_draw_mode': 'rules', 'owner_draw_policy': {'taxable': 'member_1_first'},
         'members': [{}, {}]}
    set_feature(c, 'owner_draw_selection', True)
    bal = {a['id']: 100_000.0 for a in reg}
    base_bal = dict(bal)
    row = {'h_age': 66, 'w_age': 65}
    rank = year_rank(c, row, 'taxable', 2030, bal, amount=150_000.0)
    first = withdraw_taxable_trust(c, bal, 2030, 150_000.0, 0.0, rank=rank)
    top_up = withdraw_taxable_trust(c, bal, 2030, 80_000.0, 0.0, rank=row['_owner_draw_rank']['taxable'])
    # tier 1 (member 1's two accounts, 200,000) lasts for the first draw and 50,000 of the top-up
    assert set(first['by_account']) == {'t01', 't02'}
    assert sum(v for a, v in top_up['by_account'].items() if a.startswith('t0')) == pytest.approx(50_000.0)
    assert sum(v for a, v in top_up['by_account'].items() if a.startswith('t1')) == pytest.approx(30_000.0)
    # the same two draws with no rank take the same total
    plain = dict(base_bal)
    a = withdraw_taxable_trust(c, plain, 2030, 150_000.0, 0.0)
    b = withdraw_taxable_trust(c, plain, 2030, 80_000.0, 0.0)
    assert a['amount'] + b['amount'] == pytest.approx(first['amount'] + top_up['amount'])
