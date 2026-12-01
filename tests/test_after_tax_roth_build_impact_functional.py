"""The plan summary writes the after-tax and Roth-conversion KPIs that Build Impact reads.

The Build Impact cards (order, info buttons, current-build fallback, the KPI normalizers) run against
the real frontend in tests/frontend/impact_page_metrics_conversion.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_plan_summary_writes_after_tax_and_roth_conversion_kpis():
    src = (ROOT / "src/reporting/workbook_builder.py").read_text(encoding="utf-8")
    assert "after_tax_terminal_nw" in src
    assert "after_tax_terminal_net_worth" in src
    assert "terminal_deferred_pretax_tax" in src
    assert "terminal_pretax_nw" in src
    assert "terminal_roth_nw" in src
    assert "total_roth_conversions" in src
    assert "sum(float(r.get('roth_conv'" in src
