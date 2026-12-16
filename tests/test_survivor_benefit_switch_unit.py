"""W4-10 (R1214-FIN-03): survivor-benefit start policy, built ahead of the W0-04 benefits review.

V-F3 switch case, hand-computed (no COLA, survivor percentage 100%):
deceased PIA $2,000 claimed at 62 ($1,400 a month); survivor born 1962 (survivor FRA 67), age 60
the year after the death, own PIA $1,200 claimed at 62 ($840 a month).

* earliest: survivor benefit from 60 at min(2,000 x 71.5%, 1,650) = $1,430 for life.
* own first, switch at FRA: nothing at 60-61, own $840 at 62-66, then min(2,000, 1,650) = $1,650
  from 67. That is the $220 a month the review found understated after survivor FRA.
* best: through age 75, earliest pays more (16 x 1,430 = 22,880 against 2 x 0 + 5 x 840 +
  9 x 1,650 = 19,050); through age 95 the switch pays more (51,480 against 52,050).
"""
from __future__ import annotations

import pytest

from src.projection_stages.social_security_factors import (
    survivor_benefit_start_age,
    survivor_benefit_start_policy,
    survivor_monthly_amount,
    ss_survivor_reduction_factor,
)

DOB = 1962
DEATH = DOB + 59           # survivor is 60 the year after the death
BASE, CEIL = 2000.0, 1650.0
OWN = 840.0
OWN_CLAIM_YR = DOB + 62


def _start(policy, last_age=95):
    return survivor_benefit_start_age(
        policy, survivor_dob_yr=DOB, survivor_fra_override=None, deceased_death_yr=DEATH,
        survivor_last_yr=DOB + last_age, base=BASE, ceiling=CEIL, ref_yr=DEATH,
        own_monthly=OWN, own_claim_yr=OWN_CLAIM_YR, survivor_pct=1.0, ss_ratio=lambda y, r: 1.0)


def _monthly(start_age):
    return survivor_monthly_amount(BASE, CEIL, ss_survivor_reduction_factor(start_age, DOB))


def test_earliest_keeps_the_prior_start_and_amount():
    assert _start('earliest') == 60.0
    assert _monthly(_start('earliest')) == pytest.approx(1430.0)


def test_switch_at_fra_pays_the_unreduced_capped_benefit():
    assert _start('own_first_switch_at_fra') == pytest.approx(67.0)
    assert _monthly(_start('own_first_switch_at_fra')) == pytest.approx(1650.0)
    assert _monthly(67.0) - _monthly(60.0) == pytest.approx(220.0)


@pytest.mark.parametrize("last_age, expected", [(75, 60.0), (95, 67.0)])
def test_best_picks_the_larger_lifetime_total(last_age, expected):
    assert _start('best', last_age) == pytest.approx(expected)


def test_switch_policies_change_nothing_when_the_survivor_is_already_past_fra():
    late_death = DOB + 69
    for policy in ('own_first_switch_at_fra', 'best'):
        assert survivor_benefit_start_age(
            policy, survivor_dob_yr=DOB, survivor_fra_override=None, deceased_death_yr=late_death,
            survivor_last_yr=DOB + 95, base=BASE, ceiling=CEIL, ref_yr=late_death,
            own_monthly=OWN, own_claim_yr=OWN_CLAIM_YR, survivor_pct=1.0, ss_ratio=lambda y, r: 1.0) == 70.0


@pytest.mark.parametrize("raw, expected", [
    (None, 'earliest'), ('', 'earliest'), ('nonsense', 'earliest'),
    ('BEST', 'best'), (' own_first_switch_at_fra ', 'own_first_switch_at_fra'),
])
def test_policy_parsing_defaults_to_earliest(raw, expected):
    assert survivor_benefit_start_policy({'survivor_benefit_start': raw}) == expected


def test_engine_switch_never_lowers_survivor_social_security():
    """Frozen sample plan: the switch policy defers the survivor benefit but max(own, survivor) holds."""
    from tests.test_engine_conventions_home_sale_vehicle_housing_estate_unit import _project

    c0, base = _project()
    _, switched = _project(lambda c: c.update(survivor_benefit_start='own_first_switch_at_fra'))
    _, best = _project(lambda c: c.update(survivor_benefit_start='best'))
    first = min(int(c0['h_death_yr']), int(c0['w_death_yr']))
    ss = lambda rows: {r['year']: r['h_ss'] + r['w_ss'] for r in rows if r['year'] > first}
    b, s, k = ss(base), ss(switched), ss(best)
    assert set(b) == set(s) == set(k)
    assert sum(k.values()) >= min(sum(b.values()), sum(s.values())) - 1e-6
