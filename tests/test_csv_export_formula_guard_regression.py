"""CSV exports never hand a spreadsheet live formulas, and import takes the guard off again (W2-16)."""
from __future__ import annotations

import pytest

from src.csv_exchange import text_csv


@pytest.mark.parametrize("cell", ["=1+1", "+cmd|' /C calc'!A0", "-2+3", "@SUM(1,1)", "=HYPERLINK(\"http://x\")", "\tx", "\rx", "-", "-note"])
def test_formula_like_text_is_guarded_and_comes_back_unchanged(cell):
    safe = text_csv.csv_safe_cell(cell)
    assert safe == "'" + cell
    assert text_csv.csv_unsafe_cell(safe) == cell


@pytest.mark.parametrize("cell", ["-12.30", "+5", "-5", "-$1,200.00", "1.5E-3", "-.5", "-3%", "plain", "", "'quoted", "a=b", 12, -12.3, None])
def test_real_numbers_and_ordinary_text_are_left_alone(cell):
    assert text_csv.csv_safe_cell(cell) == cell
    assert text_csv.csv_unsafe_cell(cell) == cell


def test_only_one_apostrophe_is_removed_and_only_when_it_was_a_guard():
    assert text_csv.csv_unsafe_cell("''=x") == "''=x"  # a quote before a quote is not a guard
    assert text_csv.csv_unsafe_cell("'=x") == "=x"     # known limit: text that already read "'=x" loses its quote on import
    assert text_csv.csv_unsafe_cell("'-5") == "'-5"    # a quote before a real number was not a guard


def test_rows_round_trip_through_the_text_readers():
    rows = [["name", "note", "amount"], ["=evil()", "-12.30", "-note"], ["a", "", "+5"]]
    text = text_csv.rows_to_text(rows, safe=True)
    assert "'=evil()" in text and "'-note" in text and ",-12.30," in text and ",+5" in text
    assert text_csv.list_rows(text) == rows
    assert [dict(r) for r in text_csv.dict_reader(text)] == [dict(zip(rows[0], r)) for r in rows[1:]]
    assert text_csv.rows_to_text(rows) != text  # the plain writer is unchanged for storage and uploads


def test_the_csv_exchange_exports_guard_and_the_importers_unguard(tmp_path):
    from src.csv_exchange import flat_csv  # noqa: PLC0415

    class Repo:
        columns = ["symbol", "note"]

        def extra_columns(self):
            return []

        def rows(self):
            return [{"symbol": "VTI", "note": "=1+1"}, {"symbol": "BND", "note": "-12.30"}]

    text = flat_csv.dataset_csv_text(Repo())
    assert "'=1+1" in text and ",-12.30" in text
    header, rows = flat_csv.dataset_rows_from_csv_text(text)
    assert header == ["symbol", "note"] and [r["note"] for r in rows] == ["=1+1", "-12.30"]
    assert flat_csv.parse_csv_dicts(text)[0]["note"] == "=1+1"
