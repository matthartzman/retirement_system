from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from tests._decomp_dashboard import dashboard_js_text


def test_mortgage_re_tax_ui_and_reporting_labels_are_present():
    js = dashboard_js_text()
    js += (ROOT / 'frontend/js/dashboard_decomp_row_model.js').read_text(encoding='utf-8')
    assert 'Mortgage and RE Tax' in js
    assert 'Annual Real Estate Taxes' in js
    assert 'Annual RE Tax Adjustment' in js
    assert 'real_estate_tax_annual_adjustment_pct' in js
    assert 'Top 20 YTD income categories' not in js
    assert '<th>Current Balance</th>' not in js
    assert 'Top 20 YTD spending categories' not in js

    index = (ROOT / 'frontend/index.html').read_text(encoding='utf-8')
    assert 'src="js/dashboard.js"' in index  # the build adds content hashes (tools/stamp_asset_urls.py)

    projection = (ROOT / 'src/reporting/sheets_projection_cashflow.py').read_text(encoding='utf-8')
    assert 'real_estate_tax' in projection


def test_server_backfills_real_estate_tax_input_row():
    app_core_src = (ROOT / 'src/server/app_core.py').read_text(encoding='utf-8')
    assert 'MORTGAGE_RE_TAX_UI_PLAN_DATA_ROWS' in app_core_src
    assert 'annual_real_estate_taxes' in app_core_src
    assert 'real_estate_tax_annual_adjustment_pct' in app_core_src

    # A7 (Wave 3 item 3.12): backfilling is now the declarative
    # PLAN_DATA_BACKFILL_ENTRIES table over src/plan_data_backfill.py's
    # engine over the plan rows, not a per-row _ensure_row_in_csv(insert_after=...) call
    # - assert this row set is wired in with its original anchor (insert
    # after the last existing Cashflow/Mortgage row).
    import src.server.app_core as app_core
    entry = next(e for e in app_core.PLAN_DATA_BACKFILL_ENTRIES if e.rows is app_core.MORTGAGE_RE_TAX_UI_PLAN_DATA_ROWS)
    assert {r[0] for r in entry.rows} == {"Cashflow"}
    section_rows = [{"section": "Cashflow", "subsection": "Mortgage", "label": "existing", "value": "v"},
                    {"section": "Cashflow", "subsection": "Housing", "label": "other", "value": "v"}]
    assert entry.anchor(section_rows) == 1  # after the one existing Cashflow/Mortgage row


def test_engine_uses_dedicated_real_estate_tax_adjustment_rate():
    engine = (ROOT / 'src/planning_engines.py').read_text(encoding='utf-8')
    data_io = (ROOT / 'src/data_io.py').read_text(encoding='utf-8')
    schema = (ROOT / 'reference_src/schema.csv').read_text(encoding='utf-8')

    assert 'real_estate_tax_growth_rate' in data_io
    assert 'real_estate_tax_annual_adjustment_pct' in data_io
    assert "c.get('real_estate_tax_growth_rate'" in engine
    assert 'real_estate_tax_annual_adjustment_pct,percent' in schema
