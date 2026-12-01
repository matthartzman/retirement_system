from pathlib import Path
import csv
import importlib.util
import sys

from conftest import TEST_INPUT_DIR

ROOT = Path(__file__).resolve().parents[1]

def read(path: str) -> str:
    # 'input/foo.csv' resolves to the committed frozen plan, not the user's
    # live input/ (gitignored, so absent on CI and in fresh worktrees).
    path = str(path)
    target = TEST_INPUT_DIR / Path(path).name if path.startswith('input/') else ROOT / path
    return target.read_text(encoding='utf-8')


def test_social_security_funding_discount_defaults_and_engine_application_are_present():
    income = read('input/client_income.csv')
    assert 'ss_funding_discount_year,2032' in income
    assert 'ss_funding_discount_pct,22.00%' in income
    assert 'ss_funding_factor' in read('src/planning_engines.py')
    assert 'ss_funding_discount_pct' in read('src/data_io.py') + read('src/parsing/client_sections.py')


def test_tax_and_irmaa_tables_updated_to_2025_and_workflow_documents_annual_review():
    taxes = read('src/taxes.py')
    tax_dashboard = read('reference_src/tax_update_dashboard.csv')
    assert 'FEDERAL_BRACKETS_VALUE_YEAR = int(os.environ.get(\'FEDERAL_BRACKETS_VALUE_YEAR\') or 2025)' in taxes
    assert '2025' in tax_dashboard
    assert 'Annual process:' in tax_dashboard


def test_529_plan_is_in_the_frozen_plan_assets():
    assert 'Education Funding,529 Plan 1' in read('input/client_assets.csv')


def test_reserve_account_is_a_dropdown_choice_in_the_schema():
    schema = read('reference_src/schema.csv')
    assert 'reserve_account' in schema
    assert 'Taxable/Trust | Roth | IRA | HSA | Cash' in schema
