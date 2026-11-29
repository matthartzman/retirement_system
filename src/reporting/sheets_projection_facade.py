"""Projection sheets facade — entry point for all projection sheet builders.

This module provides the public interface for projection sheet generation:
- build_sheet_net_worth_projection: Net Worth Projection
- build_sheet_cash_flow_projection: Cash Flow Projection
- build_sheet_lifetime_tax: Lifetime Tax Projection
- build_sheet_charts_dashboard: Charts Dashboard

The actual builders are located in separate concern-specific modules:
- sheets_projection_net_worth.py (build_sheet_net_worth_projection)
- sheets_projection_cashflow.py (build_sheet_cash_flow_projection)
- sheets_projection_tax.py (build_sheet_lifetime_tax)
- sheets_projection_charts.py (build_sheet_charts_dashboard)

This facade maintains backwards compatibility during module extraction.
"""

from .sheets_projection_net_worth import build_sheet_net_worth_projection
from .sheets_projection_cashflow import build_sheet_cash_flow_projection
from .sheets_projection_tax import build_sheet_lifetime_tax
from .sheets_projection_charts import build_sheet_charts_dashboard

__all__ = ['build_sheet_net_worth_projection', 'build_sheet_cash_flow_projection', 'build_sheet_lifetime_tax', 'build_sheet_charts_dashboard']
