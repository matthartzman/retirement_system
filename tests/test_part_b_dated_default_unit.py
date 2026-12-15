"""W1-06 (R1214-FIN-04): blank Part B takes the dated CMS row; Part D / out-of-pocket follow the schema."""
from __future__ import annotations

from src.projection_stages.medicare_premiums import part_b_monthly_for_year, wellness_premium_for_age


import copy

import pytest

from tests.plan_fixture import make_plan


@pytest.fixture
def plan(tmp_path):
    return make_plan(tmp_path)


def _parse_with(plan, medicare=None, oop=None):
    from src.data_io import parse_client
    d = copy.deepcopy(plan.store_data())
    w = d.setdefault('Wellness', {})
    for sub, vals, new in (('Medicare', None, medicare), ('Out-of-Pocket', None, oop)):
        if new is not None:
            w[sub] = dict(new)
    return parse_client(d, "", skip_live_pricing=True)


def test_parse_blank_plan_uses_dated_part_b_and_schema_fallbacks(plan):
    c = _parse_with(plan, medicare={}, oop={})
    assert c['partb_reference_dated'] is True
    assert c['partb'] == 202.90          # plan_start 2026 row
    assert c['partd'] == 55 and c['partg'] == 0 and c['oop'] == 10000


def test_parse_explicit_values_override(plan):
    c = _parse_with(plan, medicare={'part_b_base_premium_monthly': '$185', 'part_d_base_premium_monthly': '$40',
                                    'part_g_base_premium_monthly': '$100'},
                    oop={'annual_oop_estimate_today': '$8,000'})
    assert c['partb_reference_dated'] is False
    assert (c['partb'], c['partd'], c['partg'], c['oop']) == (185, 40, 100, 8000)


def _cfg(partb=None, plan_start=2026):
    from src.tax_law import default_tax_law_dataset
    ds = default_tax_law_dataset()
    c = {'plan_start': plan_start, 'inf': 0.03, 'med_inf': 0.05}
    if partb is None:
        c['partb_reference_dated'] = True
        c['partb'] = float(ds.indexed_value('part_b_base_premium_monthly', plan_start, 0.0))
    else:
        c['partb_reference_dated'] = False
        c['partb'] = partb
    return c


def test_blank_premium_uses_dated_rows_by_year():
    c = _cfg()
    assert c['partb'] == 202.90
    assert abs(part_b_monthly_for_year(c, 2026, 1.0) * 12 - 202.90 * 12) < 1e-6
    assert abs(part_b_monthly_for_year(c, 2027, 1.05) * 12 - 209.40 * 12) < 1e-6


def test_year_after_last_row_indexes_latest_row_by_medical_index():
    c = _cfg()
    v2028 = part_b_monthly_for_year(c, 2028, 1.05 ** 2)
    assert abs(v2028 - 209.40 * 1.05) < 1e-6


def test_explicit_value_still_overrides_and_indexes():
    c = _cfg(partb=185.0)
    assert part_b_monthly_for_year(c, 2027, 1.05) == 185.0 * 1.05


def test_wellness_premium_for_medicare_enrollee_blank_plan():
    c = _cfg()
    c.update({'partd': 0.0, 'partg': 0.0, 'bridge_premium': 0.0})
    assert abs(wellness_premium_for_age(c, 70, 2026, 1) - 202.90 * 12) < 1e-6
