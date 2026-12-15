"""W1-07 (R1214-FIN-06, FIN-09): reporting text and RMD ages come from the engine, per member."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from src.reporting import sheets_strategy as ss
from src.reporting import sheets_stress as st

ROOT = Path(__file__).resolve().parents[1]


def _c(h_yr, w_yr, h_age=None, w_age=None):
    from src.core import statutory_rmd_start_age
    return {
        'h_dob_yr': h_yr, 'h_dob_month': 3, 'w_dob_yr': w_yr, 'w_dob_month': 9,
        'h_name': 'Alex', 'w_name': 'Sam', 'plan_start': 2026, 'brk_inf': 0.0,
        'rmd_start_age': h_age or statutory_rmd_start_age(h_yr),
        'h_rmd_start_age': h_age or statutory_rmd_start_age(h_yr),
        'w_rmd_start_age': w_age or statutory_rmd_start_age(w_yr),
    }


def test_qcd_row_uses_each_members_70_half_year_and_current_limit():
    best, rec = ss._qcd_vehicle_row_text(_c(1955, 1962))
    assert 'Alex from 2025' in best          # born Mar 1955 -> 70.5 in 2025
    assert 'Sam from 2033' in best           # born Sep 1962 -> 70.5 in 2033
    assert '$111,000' in best                # 2026 limit, not the 2025 $108K
    assert rec == '★ PRIMARY — 2025+'
    assert '2037' not in best + rec and '108K' not in best


def test_rmd_era_start_is_earliest_member_rmd_year():
    _m, _lim, era = ss._member_qcd_facts(_c(1959, 1960))
    assert era == 1959 + 73


def test_no_hardcoded_years_or_limits_left_in_reporting():
    for p in (ROOT / 'src' / 'reporting').rglob('*.py'):
        txt = p.read_text(encoding='utf-8')
        assert '2037' not in txt, p
        assert '$108K' not in txt, p


def test_member_two_never_uses_primary_rmd_start_age_in_reporting():
    for p in (ROOT / 'src' / 'reporting').rglob('*.py'):
        txt = p.read_text(encoding='utf-8')
        # c['rmd_start_age'] / c.get('rmd_start_age', ...) only as the fallback for a missing per-member key
        for m in re.finditer(r"c(?:\.get\(|\[)'rmd_start_age'", txt):
            line = txt[txt.rfind('\n', 0, m.start()) + 1: txt.find('\n', m.start())]
            assert "_rmd_start_age" in line.replace("c.get('rmd_start_age'", ""), (p, line)


def test_rmd_audit_judges_each_member_against_own_start_age():
    from openpyxl import Workbook
    c = _c(1960, 1959)   # member 1 starts at 75, member 2 at 73
    c.update({'h_death_yr': 2100, 'w_death_yr': 2100, 'filing_status': 'MFJ'})
    rows = []
    for yr in (2032, 2033, 2034, 2035):
        rows.append({'year': yr, 'h_age': yr - 1960, 'w_age': yr - 1959, 'filing': 'MFJ',
                     'h_alive': True, 'w_alive': True, 'rmd_h': 0, 'rmd_w': 1000.0,
                     'rmd_total': 1000.0})
    ws = Workbook().active
    st.build_sheet_rmd_audit(ws, c, rows)
    hdr = {cell.value: cell.column for cell in ws[2]}
    w_col = hdr['Sam RMD Satisfied?']
    h_col = hdr['Alex RMD Satisfied?']
    by_year = {ws.cell(r, 1).value: r for r in range(3, 3 + len(rows))}
    # Sam is 73 in 2032: audited (shortfall flagged as no IRA outflow); Alex is 72: N/A
    assert ws.cell(by_year[2032], w_col).value != 'N/A'
    assert ws.cell(by_year[2032], h_col).value == 'N/A'
    # Alex turns 75 in 2035: audited from then
    assert ws.cell(by_year[2034], h_col).value == 'N/A'
    assert ws.cell(by_year[2035], h_col).value != 'N/A'


def test_sparse_config_without_birth_year_does_not_raise():
    # CI regression: sheet builders get minimal configs (no h_dob_yr) in sheet-level tests.
    members, limit, era = ss._member_qcd_facts({'plan_start': 2026, 'brk_inf': 0.0})
    assert members == [] and era is None
    best, rec = ss._qcd_vehicle_row_text({'plan_start': 2026, 'brk_inf': 0.0})
    assert 'birth year not set' in best and rec
