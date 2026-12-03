"""The owner policy selector with a fake evaluator (Task 3.1)."""
from __future__ import annotations

from src.owner_draw_optimizer import LEAKAGE_ALLOWANCE, MIN_GAIN, select_owner_policies

AVAIL = {'pre_tax': ('pro_rata', 'member_1_first', 'member_2_first', 'rmd_pressure'),
         'taxable': ('pro_rata', 'member_1_first', 'member_2_first', 'low_gain_first')}


def _res(score=0.0, nw=1_000_000.0, tax=100_000.0, leak=0.0):
    return {'score': score, 'after_tax_terminal_nw': nw, 'lifetime_tax': tax, 'roth_wd_while_nonroth': leak}


def _fake(table, swapped=None, calls=None):
    """table: {(pre_tax, taxable): result}; swapped: same for the swapped-deaths variant."""
    def evaluate(overrides, variant):
        pol = overrides['owner_draw_policy']
        if calls is not None:
            calls.append((pol['pre_tax'], pol['taxable'], variant))
        t = swapped if (variant == 'swapped_deaths' and swapped is not None) else table
        return t.get((pol['pre_tax'], pol['taxable']), _res())
    return evaluate


def _pick(table, swapped=None, c=None, calls=None):
    return select_owner_policies(c or {}, _fake(table, swapped, calls), AVAIL)


def test_constants():
    assert (LEAKAGE_ALLOWANCE, MIN_GAIN) == (1000.0, 5000.0)


def test_ranks_on_score_plus_ten_times_leakage():
    # raw score favors a (-60,000) but its leakage is only 100; b's raw score is lower yet
    # ranked score (score + 10*leak) is higher because its leakage is large -- within allowance
    table = {('pro_rata', 'pro_rata'): _res(0, leak=0),
             ('member_1_first', 'pro_rata'): _res(8_000, nw=1_001_000, leak=0),
             ('member_2_first', 'pro_rata'): _res(2_000, nw=1_001_000, leak=900)}
    out = _pick(table)
    # ranked: m1 = 8,000; m2 = 2,000 + 9,000 = 11,000
    assert out['policy']['pre_tax'] == 'member_2_first'


def test_rejects_a_candidate_that_raises_leakage_by_1001():
    table = {('pro_rata', 'pro_rata'): _res(0),
             ('member_1_first', 'pro_rata'): _res(50_000, nw=1_050_000, leak=1001)}
    out = _pick(table)
    assert out['policy']['pre_tax'] == 'pro_rata'
    assert 'Roth withdrawals' in out['rejected']['pre_tax:member_1_first']


def test_allows_leakage_up_to_1000():
    table = {('pro_rata', 'pro_rata'): _res(0),
             ('member_1_first', 'pro_rata'): _res(50_000, nw=1_050_000, leak=1000)}
    assert _pick(table)['policy']['pre_tax'] == 'member_1_first'


def test_keeps_pro_rata_on_a_gain_of_4999():
    table = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(4_999, nw=1_010_000)}
    out = _pick(table)
    assert out['policy']['pre_tax'] == 'pro_rata'
    assert 'minimum' in out['rejected']['pre_tax:member_1_first']


def test_takes_a_gain_of_exactly_the_hurdle():
    table = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(5_000, nw=1_010_000)}
    assert _pick(table)['policy']['pre_tax'] == 'member_1_first'


def test_keeps_pro_rata_when_net_worth_is_lower():
    table = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(90_000, nw=999_000)}
    out = _pick(table)
    assert out['policy']['pre_tax'] == 'pro_rata'
    assert 'net worth' in out['rejected']['pre_tax:member_1_first']


def test_rejects_a_winner_that_loses_under_swapped_deaths():
    table = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(30_000, nw=1_030_000)}
    swapped = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(-100, nw=1_000_000)}
    out = _pick(table, swapped)
    assert out['policy']['pre_tax'] == 'pro_rata'
    assert 'swapped' in out['rejected']['pre_tax:member_1_first']


def test_falls_through_to_the_runner_up_when_the_best_fails_a_gate():
    table = {('pro_rata', 'pro_rata'): _res(0),
             ('member_1_first', 'pro_rata'): _res(40_000, nw=1_040_000),
             ('member_2_first', 'pro_rata'): _res(20_000, nw=1_020_000)}
    swapped = {('pro_rata', 'pro_rata'): _res(0),
               ('member_1_first', 'pro_rata'): _res(-5),
               ('member_2_first', 'pro_rata'): _res(10_000)}
    assert _pick(table, swapped)['policy']['pre_tax'] == 'member_2_first'


def test_searches_taxable_with_the_pre_tax_winner_held():
    table = {('pro_rata', 'pro_rata'): _res(0),
             ('member_2_first', 'pro_rata'): _res(20_000, nw=1_020_000),
             ('member_2_first', 'low_gain_first'): _res(30_000, nw=1_030_000)}
    calls = []
    out = _pick(table, calls=calls)
    assert out['policy'] == {'pre_tax': 'member_2_first', 'taxable': 'low_gain_first'}
    taxable_calls = [(p, t) for p, t, v in calls if t != 'pro_rata']
    assert taxable_calls and all(p == 'member_2_first' for p, _ in taxable_calls)


def test_skips_a_tax_type_fixed_by_user_priority():
    c = {'account_registry': [{'id': 'T1', 'tax': 'taxable', 'owner_idx': 0}],
         'account_draw_priority': {'T1': 1}}
    table = {('pro_rata', 'pro_rata'): _res(0), ('pro_rata', 'low_gain_first'): _res(99_000, nw=2_000_000)}
    calls = []
    out = _pick(table, c=c, calls=calls)
    assert out['fixed'] == ['taxable']
    assert out['policy']['taxable'] == 'pro_rata'
    assert not any(t != 'pro_rata' for _, t, _ in calls)


def test_candidates_record_the_numbers_and_the_reason():
    table = {('pro_rata', 'pro_rata'): _res(0), ('member_1_first', 'pro_rata'): _res(4_000, nw=1_004_000)}
    out = _pick(table)
    cand = next(c for c in out['candidates'] if c['label'] == 'pre_tax:member_1_first')
    assert cand['status'] == 'rejected' and cand['gain'] == 4_000
    assert out['policy'] == {'pre_tax': 'pro_rata', 'taxable': 'pro_rata'}
