"""The workbook's planning-levers sheet carries a Source Section column.

The page's table (source column, jump buttons, no duplicate quick-nav hub) runs against the real
frontend in tests/frontend/planning_levers_table.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_planning_levers_workbook_has_source_section_column():
    py = (ROOT / 'src/reporting/workbook_builder.py').read_text()
    assert "'Source Section'" in py
    assert "'Spending Categories', 10000" in py
    assert "'Retirement Timing', 1" in py
    assert "'=D{r}*$B$10*0.55'" in py
    assert "ws.merge_cells(start_row=j, start_column=1, end_row=j, end_column=10)" in py
