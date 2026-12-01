"""Withdrawal and Roth pages: the engine's fixed cascade text, the HSA policy rows and the retired IRMAA row.

The pages themselves (which rows the Withdrawal page shows, the read-only order note, the Roth
disclosures) are run against the real frontend in tests/frontend/withdrawal_roth_pages.test.mjs.
"""
import json
import subprocess
from pathlib import Path

from src.taxes import FIXED_WITHDRAWAL_CASCADE_DESCRIPTION

ROOT = Path(__file__).resolve().parents[1]


def _frontend_cascade_description() -> str:
    """The page's copy of the cascade, read by loading the real frontend in the Node vm sandbox."""
    loader = (ROOT / "tests" / "frontend" / "load_dashboard.mjs").resolve().as_uri()
    script = (
        "const vm = await import('node:vm'); const { loadDashboardSandbox } = await import(process.argv[1]);"
        "process.stdout.write(JSON.stringify(vm.runInContext('FIXED_WITHDRAWAL_CASCADE_DESCRIPTION', loadDashboardSandbox())));"
    )
    out = subprocess.run(["node", "--input-type=module", "-e", script, loader],
                         capture_output=True, text=True, encoding="utf-8", check=True, timeout=120).stdout
    return json.loads(out)


def test_withdrawal_cascade_description_matches_engine_constant():
    """The page and src/taxes.py describe the same hardcoded engine sequence, so the text must match."""
    assert _frontend_cascade_description() == FIXED_WITHDRAWAL_CASCADE_DESCRIPTION


def test_hsa_withdrawal_policy_defaults_are_backfilled_and_schema_choices():
    app_core = (ROOT / 'src/server/app_core.py').read_text(encoding='utf-8')
    schema = (ROOT / 'reference_src/schema.csv').read_text(encoding='utf-8')
    assert 'hsa_withdrawal_mode' in app_core
    assert 'spend_as_needed | annual_pct | smooth_window' in app_core
    assert 'HSA Policy,Withdrawals,hsa_withdrawal_mode,choice' in schema
    assert 'HSA Policy,Withdrawals,hsa_annual_spend_pct,percent' in schema


def test_legacy_irmaa_threshold_row_removed_from_user_facing_schema():
    schema = (ROOT / 'reference_src/schema.csv').read_text(encoding='utf-8')
    generated = (ROOT / 'reference_src/generated_schema_coverage.csv').read_text(encoding='utf-8')
    assert 'Model Constants,IRMAA,irmaa_tier2_mfj_base_year' not in schema
    assert 'Model Constants,IRMAA,irmaa_tier2_mfj_base_year' not in generated
