"""Imported strings written to a workbook stay text, whatever they start with; code-built formulas still calculate (W2-16)."""
from __future__ import annotations

import openpyxl

from src.reporting.workbook_common import Formula, section_title, write_cell, write_formula, write_hdr


def test_text_that_starts_with_an_equals_sign_is_written_as_text():
    ws = openpyxl.Workbook().active
    c = write_cell(ws, 1, 1, "=1+1")
    assert c.data_type == "s" and c.value == "=1+1"
    assert write_hdr(ws, 2, 1, "=HYPERLINK(\"http://x\",\"y\")").data_type == "s"
    section_title(ws, 3, "=cmd|' /C calc'!A0")
    assert ws.cell(3, 1).data_type == "s"


def test_a_formula_the_code_builds_is_still_a_formula():
    ws = openpyxl.Workbook().active
    assert write_formula(ws, 1, 1, "=SUM(B1:B3)").data_type == "f"
    assert write_cell(ws, 2, 1, Formula("=1+1")).data_type == "f"


def test_numbers_and_ordinary_text_are_untouched_and_the_file_round_trips(tmp_path):
    ws = openpyxl.Workbook().active
    write_cell(ws, 1, 1, "=evil()")
    write_cell(ws, 2, 1, -12.3)
    write_cell(ws, 3, 1, "-12.30")
    write_cell(ws, 4, 1, "plain")
    write_formula(ws, 5, 1, "=A2*2")
    path = tmp_path / "x.xlsx"
    ws.parent.save(path)
    back = openpyxl.load_workbook(path).active
    assert back["A1"].data_type == "s" and back["A1"].value == "=evil()"
    assert back["A2"].value == -12.3 and back["A3"].value == "-12.30" and back["A4"].value == "plain"
    assert back["A5"].data_type == "f"
