"""account_draw_priority must change draws (owner draw selection, Tasks 1.2 and 1.3).

Registry: two members, two accounts per tax type. With the priority set to the
second member's second account, every elective kernel must draw it first. The
bug this pins: the priority was only ever applied to deposit destinations.
"""
from __future__ import annotations

import copy

import pytest

from src.engine_kernels import (
    apply_roth_conversion,
    compute_rmds,
    donate_taxable_in_kind,
    fund_contingent_liability_from_hsa,
    withdraw_hsa_gap,
    withdraw_hsa_window,
    withdraw_pretax_elective,
    withdraw_roth,
    withdraw_taxable_trust,
)

TYPES = ('pre_tax', 'taxable', 'roth', 'hsa')


def _cfg(priority=None):
    reg = []
    for tax in TYPES:
        for owner in (0, 1):
            for n in (1, 2):
                reg.append({'id': f'{tax}_m{owner + 1}_{n}', 'owner_idx': owner, 'tax': tax, 'rmd': tax == 'pre_tax',
                            'acct_type': {'pre_tax': 'IRA', 'taxable': 'Brokerage', 'roth': 'Roth IRA', 'hsa': 'HSA'}[tax]})
    c = {
        'plan_start': 2026,
        'account_registry': reg,
        'hsa_ids': [a['id'] for a in reg if a['tax'] == 'hsa'],
        'hsa_withdrawal_mode': 'spend_as_needed',
        'members': [{}, {}],
    }
    if priority is not None:
        c['account_draw_priority'] = priority
    return c


def _bal(c):
    return {a['id']: 100_000.0 * (1 + i % 4) for i, a in enumerate(c['account_registry'])}


TARGET = {t: f'{t}_m2_2' for t in TYPES}


def _pri(tax):
    return {TARGET[tax]: 1}


def _pretax(c, bal):
    return withdraw_pretax_elective(c, bal, 50_000.0, 0.0, 0.0, 2026, 'mfj', 1e9, 1e9, 0.0,
                                    respect_tax_caps=False)


KERNELS = {
    'pre_tax': _pretax,
    'taxable': lambda c, bal: withdraw_taxable_trust(c, bal, 2026, 50_000.0, 0.0),
    'roth': lambda c, bal: withdraw_roth(c, bal, 50_000.0, 2026),
}


@pytest.mark.parametrize('tax', sorted(KERNELS))
def test_kernel_draws_priority_account_first(tax):
    c = _cfg(_pri(tax))
    res = KERNELS[tax](c, _bal(c))
    assert res['by_account'] == pytest.approx({TARGET[tax]: 50_000.0})


@pytest.mark.parametrize('tax', sorted(KERNELS))
def test_kernel_without_priority_stays_pro_rata(tax):
    c = _cfg()
    res = KERNELS[tax](c, _bal(c))
    assert len(res['by_account']) == 4
    assert sum(res['by_account'].values()) == pytest.approx(50_000.0)


def test_hsa_gap_follows_priority():
    c = _cfg(_pri('hsa'))
    res = withdraw_hsa_gap(c, _bal(c), 50_000.0, 2026)
    assert res['by_account'] == pytest.approx({TARGET['hsa']: 50_000.0})


def test_hsa_contingent_follows_priority():
    c = _cfg(_pri('hsa'))
    res = fund_contingent_liability_from_hsa(c, _bal(c), 10_000.0, 40_000.0, 2026)
    assert res['by_account'] == pytest.approx({TARGET['hsa']: 50_000.0})


def test_hsa_spend_as_needed_follows_priority():
    c = _cfg(_pri('hsa'))
    res = withdraw_hsa_window(c, _bal(c), 2026, wellness_cost=50_000.0)
    assert res['by_account'] == pytest.approx({TARGET['hsa']: 50_000.0})


def test_in_kind_gift_without_lots_follows_priority():
    c = _cfg(_pri('taxable'))
    res = donate_taxable_in_kind(c, _bal(c), 2026, 50_000.0, 0.0)
    assert res['by_account'] == pytest.approx({TARGET['taxable']: 50_000.0})


def test_priority_spills_to_next_tier_and_total_is_unchanged():
    c = _cfg(_pri('taxable'))
    bal = _bal(c)
    cap = bal[TARGET['taxable']]
    res = withdraw_taxable_trust(c, bal, 2026, cap + 30_000.0, 0.0)
    assert res['by_account'][TARGET['taxable']] == pytest.approx(cap)
    base_c = _cfg()
    base = withdraw_taxable_trust(base_c, _bal(base_c), 2026, cap + 30_000.0, 0.0)
    assert res['amount'] == pytest.approx(base['amount'])


def test_unknown_account_priority_is_ignored():
    c = _cfg({'no_such_account': 1})
    base_c = _cfg()
    res = withdraw_taxable_trust(c, _bal(c), 2026, 50_000.0, 0.0)
    base = withdraw_taxable_trust(base_c, _bal(base_c), 2026, 50_000.0, 0.0)
    assert res['by_account'] == base['by_account']


def test_user_priority_beats_a_passed_rank():
    c = _cfg(_pri('taxable'))
    res = withdraw_taxable_trust(c, _bal(c), 2026, 50_000.0, 0.0, rank={'taxable_m1_1': 1})
    assert res['by_account'] == pytest.approx({TARGET['taxable']: 50_000.0})


def test_rmds_ignore_priority():
    plain = _cfg()
    prio = _cfg({a: 1 for a in ('pre_tax_m2_2', 'pre_tax_m1_1')})
    args = (2040, 80, 79, True, True)
    assert compute_rmds(prio, _bal(prio), *args) == compute_rmds(plain, _bal(plain), *args)


def test_automatic_conversion_follows_priority_among_pretax():
    c = _cfg({'pre_tax_m1_2': 1})
    plan = apply_roth_conversion(c, _bal(c), 30_000.0)
    assert plan.by_source == pytest.approx({'pre_tax_m1_2': 30_000.0})
    default = apply_roth_conversion(_cfg(), _bal(_cfg()), 30_000.0)
    assert set(default.by_source) == {'pre_tax_m2_1'}


def test_priority_does_not_mutate_inputs():
    c = _cfg(_pri('roth'))
    snap = copy.deepcopy(c)
    withdraw_roth(c, _bal(c), 1_000.0, 2026)
    assert c == snap


# ---- Task 1.3: destinations, editor default, notice ----------------------------

def test_first_taxable_ignores_the_draw_priority():
    from src import core
    plain = _cfg()
    prio = _cfg({'taxable_m2_2': 1, 'taxable_m1_1': 5})
    assert core.first_taxable(prio) == core.first_taxable(plain)
    assert core.first_taxable(prio, owner_idx=1) == core.first_taxable(plain, owner_idx=1)
    assert core.accounts(prio, tax='taxable') == core.accounts(plain, tax='taxable')
