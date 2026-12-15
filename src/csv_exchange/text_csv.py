"""Raw CSV text <-> rows helpers for adapters outside csv_exchange (WP9.3).

Unlike ``flat_csv.parse_csv_dicts`` these do no stripping or blank-row skipping: they are the
exact ``csv.DictReader`` / ``csv.reader`` / ``csv.writer`` behaviour the adapters used inline,
so moving the call here cannot move a number.
"""
from __future__ import annotations

import csv
import io
import re
from typing import Iterable, Sequence

# ---- spreadsheet formula guard (W2-16, review SEC-10) ----
# A cell that starts with one of these is read by Excel and Sheets as a formula. On export such a cell gets a leading
# apostrophe unless it is a real number (``-12.30``, ``+5``, ``-$1,200.00``), which no spreadsheet runs; on import the
# apostrophe is taken off again, so a value survives a round trip unchanged.
_FORMULA_LEAD = ("=", "+", "-", "@", "\t", "\r")
_NUMBER = re.compile(r"^[+-]?\$?(\d[\d,]*(\.\d+)?|\.\d+)([eE][+-]?\d+)?%?$")


def _formula_like(text: str) -> bool:
    return text[:1] in _FORMULA_LEAD and not _NUMBER.match(text)


def csv_safe_cell(value):
    """``value`` made safe to open in a spreadsheet: text that could run as a formula gets a leading ``'``."""
    if isinstance(value, str) and value and _formula_like(value):
        return "'" + value
    return value


def csv_unsafe_cell(value):
    """The inverse of :func:`csv_safe_cell`: one guard apostrophe is removed from a cell that needed it."""
    if isinstance(value, str) and value[:1] == "'" and _formula_like(value[1:]):
        return value[1:]
    return value


def safe_row(row: Iterable[object]) -> list[object]:
    return [csv_safe_cell(c) for c in row]


class _UnguardingDictReader(csv.DictReader):
    def __next__(self):
        row = super().__next__()
        return {k: (csv_unsafe_cell(v) if isinstance(v, str) else v) for k, v in row.items()}


class _UnguardingReader:
    """``csv.reader`` that removes the export guard from each cell; ``line_num`` is the underlying reader's."""

    def __init__(self, reader) -> None:
        self._reader = reader

    def __iter__(self):
        return self

    def __next__(self):
        return [csv_unsafe_cell(c) for c in next(self._reader)]

    @property
    def line_num(self) -> int:
        return self._reader.line_num


def dict_reader(text: str | None) -> csv.DictReader:
    """``csv.DictReader`` over CSV text (``None`` reads as empty)."""
    return _UnguardingDictReader(io.StringIO(text or ""))


def dict_reader_stream(stream) -> csv.DictReader:
    """``csv.DictReader`` over an already-open text stream (file adapters only)."""
    return _UnguardingDictReader(stream)


def list_rows(text: str | None) -> list[list[str]]:
    """Every row of a CSV text as a list of cells (``csv.reader``)."""
    return list(_UnguardingReader(csv.reader(io.StringIO(text or ""))))


def iter_rows(text: str | None):
    """Rows of a CSV text one at a time (``csv.reader``): for callers that cap or count rows as they go."""
    return _UnguardingReader(csv.reader(io.StringIO(text or "")))


def list_rows_stream(stream) -> list[list[str]]:
    return list(_UnguardingReader(csv.reader(stream)))


def rows_to_text(rows: Iterable[Sequence[object]], *, lineterminator: str = "\n", safe: bool = False) -> str:
    """CSV text for rows of cells (``csv.writer``). ``safe=True`` guards formula-like text (exports meant to be opened in a spreadsheet)."""
    out = io.StringIO()
    csv.writer(out, lineterminator=lineterminator).writerows(map(safe_row, rows) if safe else rows)
    return out.getvalue()


def write_rows_stream(stream, rows: Iterable[Sequence[object]], *, lineterminator: str = "\n", safe: bool = False) -> None:
    csv.writer(stream, lineterminator=lineterminator).writerows(map(safe_row, rows) if safe else rows)
