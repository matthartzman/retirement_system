"""Mortgage real-estate tax: the backfilled plan rows, the dedicated adjustment rate the engine reads, and the
schema row behind it. The page labels are rendered and checked in tests/frontend/mortgage_re_tax_labels.test.mjs."""
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_server_backfills_real_estate_tax_input_row():
    import src.server.app_core as app_core

    labels = [r[2] for r in app_core.MORTGAGE_RE_TAX_UI_PLAN_DATA_ROWS]
    assert "annual_real_estate_taxes" in labels and "real_estate_tax_annual_adjustment_pct" in labels
    # A7 (Wave 3 item 3.12): backfilling is the declarative PLAN_DATA_BACKFILL_ENTRIES table over
    # src/plan_data_backfill.py's engine; this row set is wired in after the last Cashflow/Mortgage row.
    entry = next(e for e in app_core.PLAN_DATA_BACKFILL_ENTRIES if e.rows is app_core.MORTGAGE_RE_TAX_UI_PLAN_DATA_ROWS)
    assert {r[0] for r in entry.rows} == {"Cashflow"}
    section_rows = [{"section": "Cashflow", "subsection": "Mortgage", "label": "existing", "value": "v"},
                    {"section": "Cashflow", "subsection": "Housing", "label": "other", "value": "v"}]
    assert entry.anchor(section_rows) == 1  # after the one existing Cashflow/Mortgage row


def _parsed(adjustment: str):
    from src.data_io import parse_client
    from tests.plan_fixture import plan_data

    data = plan_data("sample_frozen")
    data["Cashflow"]["Mortgage"]["real_estate_tax_annual_adjustment_pct"] = adjustment
    return parse_client(data, "", skip_live_pricing=True)


def test_engine_uses_dedicated_real_estate_tax_adjustment_rate():
    c = _parsed("4.00%")
    assert abs(c["real_estate_tax_growth_rate"] - 0.04) < 1e-12
    assert c["real_estate_tax_base"] == 14940
    with open(ROOT / "reference_src" / "schema.csv", newline="", encoding="utf-8") as fh:
        units = {r["label"]: r["type"] for r in csv.DictReader(fh) if r.get("section") == "Cashflow"}
    assert units.get("real_estate_tax_annual_adjustment_pct") == "percent"
