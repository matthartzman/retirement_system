"""Reporting package: workbook, PDF, dashboard, and report-generation modules.

The executable workbook entry point is src.reporting.workbook_builder.main.

Public API:
- workbook_builder: Main workbook generation entry point
- sheets_projection_facade: All 4 projection sheet builders (5-8)
- sheets_summary_builder: Executive summary & assumptions (sheets 1-2)
- sheets_allocation_helpers: Allocation & tax-aware trading helpers (sheet 4)
- sheets_tax_reporter: Balance sheet & tax reporting (sheet 3)
"""

from .workbook_builder import main as build_workbook
from .sheets_projection_facade import build_sheet_net_worth_projection, build_sheet_cash_flow_projection, build_sheet_lifetime_tax, build_sheet_charts_dashboard
from .sheets_summary_builder import build_sheet_executive_summary, build_sheet_assumptions
from .sheets_tax_reporter import build_sheet_balance_sheet
from .sheets_allocation_helpers import build_sheet_asset_allocation

__all__ = [
    'build_workbook',
    'build_sheet_executive_summary', 'build_sheet_assumptions', 'build_sheet_balance_sheet', 'build_sheet_asset_allocation',
    'build_sheet_net_worth_projection', 'build_sheet_cash_flow_projection', 'build_sheet_lifetime_tax', 'build_sheet_charts_dashboard',
]
