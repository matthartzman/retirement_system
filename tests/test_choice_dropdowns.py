"""Roth choice fields in the schema and the plan (W4-04: the two renderer tests that read frontend source moved
to tests/frontend/choice_dropdowns.test.mjs, which runs the real renderers)."""
from pathlib import Path
import csv
import pytest
ROOT = Path(__file__).resolve().parents[1]


def test_manual_schema_overrides_generated_duplicates_and_roth_choices_are_choices():
    import sys
    sys.path.insert(0, str(ROOT))
    from src.schema_registry import load_schema
    schema = load_schema()
    key = ('Withdrawal Policy','Roth Conversion','roth_objective_mode')
    assert schema[key]['type'] == 'choice'
    assert 'BALANCED_RETIREMENT' in schema[key]['description']
    assert schema[('Withdrawal Policy','Roth Conversion','roth_target_bracket_rate')]['type'] == 'choice'
    assert schema[('Withdrawal Policy','Roth Conversion','roth_irmaa_target_tier')]['type'] == 'choice'


def test_plan_data_contains_roth_irmaa_tier_choice_row():
    p = ROOT/'input/client_policy.csv'
    if not p.exists():
        pytest.skip('secure complete package excludes input/; run with input overlay for Plan Data assertions')
    with p.open(newline='', encoding='utf-8-sig') as f:
        rows = list(csv.DictReader(f))
    row = next(r for r in rows if r['section']=='Withdrawal Policy' and r['subsection']=='Roth Conversion' and r['label']=='roth_irmaa_target_tier')
    assert row['units'] == 'choice'
    # Live input/ is the user's own plan data, so any valid tier is acceptable.
    assert row['value'] in {f'TIER_{i}' for i in range(1, 6)}
    assert 'TIER_1' in row['notes'] and 'TIER_5' in row['notes']
