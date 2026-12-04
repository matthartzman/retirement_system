"""The Lifetime Tax sheet shows the federal tax on net short-term lot gains only when a year has one.

The tax is already inside Total Tax (``st_gain_tax_from_lot_sales``); the column keeps a reader who adds the named
tax columns from finding an unexplained difference. Off, the sheet is unchanged.
"""
from __future__ import annotations

import pytest
from openpyxl import Workbook

from src.reporting.sheets_projection_tax import build_sheet_lifetime_tax
from tests.rental_sheet_helpers import case, header_col, texts

HEADER = "Short-Term Lot Gain Tax"


def test_no_short_term_lot_gain_adds_no_column():
    c, rows = case("off")
    assert not any(r.get("st_gain_tax_from_lot_sales") for r in rows)
    ws = Workbook().active
    build_sheet_lifetime_tax(ws, c, rows)
    assert HEADER not in texts(ws)


def test_a_year_with_short_term_lot_gain_tax_adds_one_column_that_foots():
    c, rows = case("off")
    rows = [dict(r) for r in rows]
    rows[2]["st_gain_tax_from_lot_sales"] = 1234.5
    base = Workbook().active
    build_sheet_lifetime_tax(base, c, [dict(r) for r in case("off")[1]])
    ws = Workbook().active
    build_sheet_lifetime_tax(ws, c, rows)
    col = header_col(ws, 4, HEADER)
    assert col == sum(1 for cell in base[4] if cell.value not in (None, "")) + 1   # one column, after the others
    assert ws.cell(row=5 + 2, column=col).value == pytest.approx(1234.5)
    assert ws.cell(row=5 + 0, column=col).value == 0.0
    assert sum(ws.cell(row=5 + i, column=col).value for i in range(len(rows))) == pytest.approx(1234.5)
