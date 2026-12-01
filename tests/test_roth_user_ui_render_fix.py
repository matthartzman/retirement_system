from pathlib import Path
import csv
import pytest

ROOT = Path(__file__).resolve().parents[1]

from conftest import TEST_INPUT_DIR

ROTH_PRIMARY = {
    'roth_conversion_policy',
    'roth_objective_mode',
    'estate_tax_objective_mode',
    'roth_headroom_usage_pct',
    'roth_target_bracket_rate',
    'roth_irmaa_target_tier',
    'irmaa_guardrail_mode',
    'roth_irmaa_headroom_usage_pct',
    'roth_fixed_annual_amount',
}


def _norm(s: str) -> str:
    import re
    return re.sub(r'[^a-z0-9]+', '_', str(s or '').lower()).strip('_')


def test_input_package_contains_all_primary_roth_controls_with_defaults():
    p = TEST_INPUT_DIR / 'client_policy.csv'
    if not p.exists():
        pytest.skip('secure complete package excludes input/; run with input overlay for Plan Data assertions')
    with p.open(newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    labels = {
        r['label'] for r in rows
        if r['section'] == 'Withdrawal Policy' and r['subsection'] == 'Roth Conversion'
    }
    assert ROTH_PRIMARY <= labels
    defaults = {r['label']: r['value'] for r in rows if r['section'] == 'Withdrawal Policy' and r['subsection'] == 'Roth Conversion'}
    # The frozen sample household explicitly overrides this to
    # MAXIMIZE_TERMINAL_NET_WORTH (reference_src/schema.csv's own declared
    # default is BALANCED_RETIREMENT -- this asserts the fixture's actual
    # per-household choice, not the schema default).
    assert defaults['roth_objective_mode'] == 'MAXIMIZE_TERMINAL_NET_WORTH'
    assert defaults['estate_tax_objective_mode'] == 'BALANCED'
    assert defaults['roth_headroom_usage_pct'] == '100.00%'
    assert defaults['roth_irmaa_headroom_usage_pct'] == '100.00%'
    assert defaults['roth_irmaa_target_tier'] == 'TIER_2'


def test_roth_step_filter_would_return_controls_from_input_rows():
    p = TEST_INPUT_DIR / 'client_policy.csv'
    if not p.exists():
        pytest.skip('secure complete package excludes input/; run with input overlay for Plan Data assertions')
    with p.open(newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    ui_rows = [
        r for r in rows
        if (r['section'] == 'Withdrawal Policy' and _norm(r['subsection']) == 'roth_conversion')
        or (r['section'] == 'Model Constants' and _norm(r['subsection']) in {'roth_conversion', 'irmaa'})
        or (r['section'] == 'Forced Actions' and 'roth' in _norm(r['label']))
    ]
    labels = {r['label'] for r in ui_rows}
    assert ROTH_PRIMARY <= labels
    assert 'roth_conversion_wife_ira_to_roth' not in labels
    assert len(ui_rows) >= 15


def test_schema_exposes_roth_optimizer_governance_controls():
    """Reference data schema includes roth objective and headroom controls."""
    labels = set()
    with (ROOT / 'reference_src/schema.csv').open(newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if len(row) > 2:
                labels.add(row[2])
    assert {'roth_objective_mode','estate_tax_objective_mode','roth_headroom_usage_pct','irmaa_guardrail_mode','roth_irmaa_headroom_usage_pct'} <= labels


def test_engine_parses_and_uses_headroom_and_estate_controls():
    """Engine reads and applies roth objective, headroom, and estate tax controls."""
    # roth_objective_mode / estate_tax_objective_mode parsing lives in
    # src/parsing/roth_conversion_policy.py (ticket 312 extraction), not
    # inline in src/data_io.py anymore.
    roth_policy_module = (ROOT / 'src/parsing/roth_conversion_policy.py').read_text(encoding='utf-8')
    engine = (ROOT / 'src/planning_engines.py').read_text(encoding='utf-8') + (ROOT / 'src/engine_sections/roth_conversion.py').read_text(encoding='utf-8')
    assert "out['roth_objective_mode']" in roth_policy_module
    assert "out['estate_tax_objective_mode']" in roth_policy_module
    assert "c.get('roth_headroom_usage_pct'" in engine
    assert "estate_tax_penalty" in engine


def test_runtime_backfills_missing_roth_controls_for_older_plan_data():
    """App backfills missing roth controls on load via PLAN_DATA_BACKFILL_ENTRIES table."""
    app_core = (ROOT / 'src/server/app_core.py').read_text(encoding='utf-8')
    assert 'ROTH_UI_PLAN_DATA_ROWS' in app_core
    for label in ['roth_objective_mode', 'estate_tax_objective_mode', 'roth_headroom_usage_pct', 'irmaa_guardrail_mode', 'roth_irmaa_headroom_usage_pct', 'roth_irmaa_target_tier']:
        assert label in app_core

    # A7 (Wave 3 item 3.12): backfilling itself is now the declarative
    # PLAN_DATA_BACKFILL_ENTRIES table over src/plan_data_backfill.py's
    # batched engine, not a dedicated _ensure_roth_ui_plan_data_rows()
    # function - assert this row set is actually wired into that table.
    import src.server.app_core as ac
    assert any(
        entry.rows is ac.ROTH_UI_PLAN_DATA_ROWS
        for entry in ac.PLAN_DATA_BACKFILL_ENTRIES
    )


def test_phase_varying_added_to_bracket_strategy_choice_enum():
    app_core = (ROOT / 'src/server/app_core.py').read_text(encoding='utf-8')
    assert '"PHASE_VARYING"' in app_core
    # roth_bracket_strategy enum validation lives in
    # src/parsing/roth_conversion_policy.py (ticket 312 extraction), not
    # inline in src/data_io.py anymore.
    roth_policy_module = (ROOT / 'src/parsing/roth_conversion_policy.py').read_text(encoding='utf-8')
    assert "'PHASE_VARYING'" in roth_policy_module


def test_phase_varying_config_fields_present_in_schema_and_backfill():
    labels = set()
    with (ROOT / 'reference_src/schema.csv').open(newline='', encoding='utf-8') as f:
        for row in csv.reader(f):
            if len(row) > 2:
                labels.add(row[2])
    expected = {
        'roth_phase_first_bracket_rate', 'roth_phase_second_bracket_rate',
        'roth_phase_third_bracket_rate', 'roth_phase_count',
    }
    assert expected <= labels

    app_core = (ROOT / 'src/server/app_core.py').read_text(encoding='utf-8')
    for label in expected:
        assert label in app_core

    with (ROOT / 'input/demo/client_policy.csv').open(newline='', encoding='utf-8-sig') as f:
        demo_rows = list(csv.DictReader(f))
    demo_labels = {
        r['label'] for r in demo_rows
        if r['section'] == 'Withdrawal Policy' and r['subsection'] == 'Roth Conversion'
    }
    assert expected <= demo_labels
