"""The engine reads the current home value under the UI's labels and reports it to Build Impact.

The page side (canonical home value, retired Scenarios duplicates, dollar formatting, the Build Impact
line) runs against the real frontend in tests/frontend/scenario_home_value.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_engine_reads_current_home_value_alias_used_by_ui_schema():
    source = (ROOT / "src" / "data_io.py").read_text(encoding="utf-8") + (ROOT / "src" / "parsing" / "client_sections.py").read_text(encoding="utf-8")
    assert "_v(data,'Other Assets','Home','value_as_of_plan_start'" in source
    assert "f'value_4_1_{TAX_BASE_YEAR}'" in source


def test_model_heard_includes_current_home_value():
    source = (ROOT / "src" / "report_compute.py").read_text(encoding="utf-8")
    assert "'current_home_value': c.get('home_val', 0.0)" in source
