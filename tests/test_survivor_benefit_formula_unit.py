"""W1-03 (R1214-FIN-03): survivor Social Security -- RIB-LIM is a ceiling, not the base; survivor FRA table.

Hand-computed against SSA POMS RS 00615.320. PIA $2,000; survivor born 1962 (survivor FRA 67).
"""
from __future__ import annotations

import pytest

from src.projection_stages.social_security_factors import (
    survivor_claimed_base_and_ceiling,
    survivor_fra_for_birth_year,
    survivor_monthly_amount,
    ss_survivor_reduction_factor,
)

PIA = 2000.0
CLAIMS = {'62': 1400.0, 'FRA': 2000.0, '70': 2480.0}   # 70%, 100%, 124% of PIA
STARTS = {60: 0.715, 64: 1 - 0.285 * 3 / 7, 67: 1.0}


def _amount(claim, start):
    base, ceil = survivor_claimed_base_and_ceiling(PIA, claim)
    return survivor_monthly_amount(base, ceil, ss_survivor_reduction_factor(start, 1962))


@pytest.mark.parametrize("claimed,start,expected", [
    ('62', 60, 1430.0),                       # SSA: min(2000*.715, 1650); old model 1650*.715 = 1180
    ('62', 64, 1650.0),                       # 1755.7 capped by RIB-LIM; old model ~1449
    ('62', 67, 1650.0),                       # unchanged at survivor FRA
    ('FRA', 60, 1430.0), ('FRA', 64, 2000 * (1 - 0.285 * 3 / 7)), ('FRA', 67, 2000.0),
    ('70', 60, 2480 * 0.715), ('70', 64, 2480 * (1 - 0.285 * 3 / 7)), ('70', 67, 2480.0),
])
def test_nine_age_combinations(claimed, start, expected):
    assert _amount(CLAIMS[claimed], start) == pytest.approx(expected)


def test_deceased_at_70_survivor_at_fra_keeps_124_percent():
    assert _amount(CLAIMS['70'], 67) == pytest.approx(1.24 * PIA)


def test_no_ceiling_unless_deceased_claimed_below_pia():
    assert survivor_claimed_base_and_ceiling(PIA, 2000.0)[1] is None
    assert survivor_claimed_base_and_ceiling(PIA, 2480.0)[1] is None
    assert survivor_claimed_base_and_ceiling(PIA, 1400.0) == (2000.0, 1650.0)
    # a very early claim: ceiling is 82.5% of PIA, never below the deceased's own amount
    assert survivor_claimed_base_and_ceiling(PIA, 1500.0) == (2000.0, 1650.0)
    assert survivor_claimed_base_and_ceiling(PIA, 1800.0) == (2000.0, 1800.0)


@pytest.mark.parametrize("dob,fra", [
    (1944, 65 + 10 / 12), (1945, 66.0), (1956, 66.0), (1957, 66 + 2 / 12),
    (1959, 66 + 6 / 12), (1960, 66 + 8 / 12), (1961, 66 + 10 / 12), (1962, 67.0), (1970, 67.0),
])
def test_survivor_fra_table(dob, fra):
    assert survivor_fra_for_birth_year(dob) == pytest.approx(fra)


def test_survivor_reduction_reaches_100_at_survivor_fra_not_retirement_fra():
    assert ss_survivor_reduction_factor(66 + 8 / 12, 1960) == 1.0
    assert ss_survivor_reduction_factor(66.0, 1960) < 1.0
