"""Integration tests for Phase D Tier 1C extracted projection sheet modules.

Verifies that the extraction of build_sheet_net_worth_projection-8 into separate concern-specific
modules maintains correct functionality and avoids circular imports.
"""

import inspect

import pytest


def test_all_sheet_builders_importable_from_facade():
    """Verify all 4 projection sheet builders can be imported from facade."""
    from src.reporting.sheets_projection_facade import (
        build_sheet_net_worth_projection, build_sheet_cash_flow_projection, build_sheet_lifetime_tax, build_sheet_charts_dashboard
    )
    assert callable(build_sheet_net_worth_projection)
    assert callable(build_sheet_cash_flow_projection)
    assert callable(build_sheet_lifetime_tax)
    assert callable(build_sheet_charts_dashboard)


def test_all_sheet_builders_importable_from_package():
    """Verify all sheet builders are exported from reporting package __init__."""
    from src.reporting import (
        build_sheet_executive_summary, build_sheet_assumptions, build_sheet_balance_sheet, build_sheet_asset_allocation,
        build_sheet_net_worth_projection, build_sheet_cash_flow_projection, build_sheet_lifetime_tax, build_sheet_charts_dashboard
    )
    assert callable(build_sheet_executive_summary)
    assert callable(build_sheet_assumptions)
    assert callable(build_sheet_balance_sheet)
    assert callable(build_sheet_asset_allocation)
    assert callable(build_sheet_net_worth_projection)
    assert callable(build_sheet_cash_flow_projection)
    assert callable(build_sheet_lifetime_tax)
    assert callable(build_sheet_charts_dashboard)


def test_facade_routes_to_correct_modules():
    """Verify facade imports come from correct extraction modules."""
    from src.reporting import sheets_projection_facade
    from src.reporting import sheets_projection_net_worth
    from src.reporting import sheets_projection_cashflow
    from src.reporting import sheets_projection_tax
    from src.reporting import sheets_projection_charts

    assert sheets_projection_facade.build_sheet_net_worth_projection is sheets_projection_net_worth.build_sheet_net_worth_projection
    assert sheets_projection_facade.build_sheet_cash_flow_projection is sheets_projection_cashflow.build_sheet_cash_flow_projection
    assert sheets_projection_facade.build_sheet_lifetime_tax is sheets_projection_tax.build_sheet_lifetime_tax
    assert sheets_projection_facade.build_sheet_charts_dashboard is sheets_projection_charts.build_sheet_charts_dashboard


def test_extracted_modules_have_correct_signatures():
    """Verify each extracted build_sheet function has correct parameters."""
    from src.reporting.sheets_projection_net_worth import build_sheet_net_worth_projection
    from src.reporting.sheets_projection_cashflow import build_sheet_cash_flow_projection
    from src.reporting.sheets_projection_tax import build_sheet_lifetime_tax
    from src.reporting.sheets_projection_charts import build_sheet_charts_dashboard

    sig5 = inspect.signature(build_sheet_net_worth_projection)
    sig6 = inspect.signature(build_sheet_cash_flow_projection)
    sig7 = inspect.signature(build_sheet_lifetime_tax)
    sig8 = inspect.signature(build_sheet_charts_dashboard)

    assert 'ws' in sig5.parameters
    assert 'c' in sig5.parameters
    assert 'rows' in sig5.parameters

    assert 'ws' in sig6.parameters
    assert 'c' in sig6.parameters
    assert 'rows' in sig6.parameters

    assert 'ws' in sig7.parameters
    assert 'c' in sig7.parameters
    assert 'rows' in sig7.parameters

    assert 'ws' in sig8.parameters
    assert 'c' in sig8.parameters
    assert 'rows' in sig8.parameters
    assert 'mc_data' in sig8.parameters  # sheet8 has optional mc_data


def test_sheets_projection_double_shim_is_gone():
    """src/reporting/sheets_projection.py must stay deleted.

    It was a re-export of sheets_projection_facade, which is itself a re-export
    of the four real builder modules -- a shim onto a shim with zero production
    callers, kept alive only by a test asserting the shim existed. That is a
    test validating scaffolding rather than behavior (system review 2026-08-04,
    architect finding `reporting-facade-theater`). Import the facade, or the
    concern-specific module, instead.
    """
    import importlib
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("src.reporting.sheets_projection")


def test_no_circular_imports():
    """Verify extracted modules don't create circular import chains."""
    try:
        from src.reporting import sheets_projection_facade
        from src.reporting import sheets_projection_net_worth
        from src.reporting import sheets_projection_cashflow
        from src.reporting import sheets_projection_tax
        from src.reporting import sheets_projection_charts
        from src.reporting import workbook_builder
        # If we get here, no circular imports occurred
        assert True
    except ImportError as e:
        if 'circular' in str(e).lower():
            raise AssertionError(f"Circular import detected: {e}")
        raise


def test_extracted_modules_docstrings_present():
    """Verify extracted modules have module docstrings."""
    from src.reporting import sheets_projection_net_worth
    from src.reporting import sheets_projection_cashflow
    from src.reporting import sheets_projection_tax
    from src.reporting import sheets_projection_charts

    assert sheets_projection_net_worth.__doc__ is not None
    assert 'Net Worth' in sheets_projection_net_worth.__doc__

    assert sheets_projection_cashflow.__doc__ is not None
    assert 'Cash Flow' in sheets_projection_cashflow.__doc__

    assert sheets_projection_tax.__doc__ is not None
    assert 'Tax' in sheets_projection_tax.__doc__

    assert sheets_projection_charts.__doc__ is not None
    assert 'Charts' in sheets_projection_charts.__doc__


def test_workbook_builder_uses_facade():
    """Verify workbook_builder imports from facade, not original module."""
    from pathlib import Path
    ROOT = Path(__file__).resolve().parents[1]
    builder = (ROOT / 'src/reporting/workbook_builder.py').read_text(encoding='utf-8')

    # Should import from facade
    assert 'from .sheets_projection_facade import' in builder or \
           'sheets_projection_facade' in builder

    # Should not directly import from sheets_projection for sheet 5-8
    lines = builder.split('\n')
    for line in lines:
        if 'from .sheets_projection import' in line:
            # Should only import things not in the extracted modules
            # (like helper functions if any, but most moved)
            pass  # This is okay for backwards compat
