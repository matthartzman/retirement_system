"""Broker activity and 1099-B parsers refuse 'nan', 'inf' and overflowing numbers (R1214-SEC-12, W1-14).

A damaged or crafted export must not put NaN or infinity into lots, sales or income: Python's json writes NaN,
which the browser's JSON.parse rejects, and NaN gains poison every tax figure. The parsers already report a
ValueError as a per-line error, so the bad line is listed and the rest of the file still imports.
"""
from __future__ import annotations

import pytest

from src import broker_activity
from src.broker_1099b import etrade_gl
from src.broker_1099b.normalized import parse_money
from src.broker_activity import fidelity
from src.broker_activity.normalized import number
from tests.broker_activity_fixtures import (
    ETRADE_FILE_NAME, ETRADE_ROWS, FILE_NAME, ROWS, VANGUARD_FILE_NAME, VANGUARD_ROWS,
    etrade_csv, history_csv, vanguard_csv,
)

BAD = ["nan", "NaN", "inf", "-inf", "Infinity", "1e999", "(inf)"]


@pytest.mark.parametrize("text", BAD)
def test_shared_number_parser_refuses_non_finite(text):
    with pytest.raises(ValueError):
        number(text)


@pytest.mark.parametrize("text", BAD)
def test_fidelity_number_parser_refuses_non_finite(text):
    with pytest.raises(ValueError):
        fidelity._num(text)


def test_finite_numbers_still_parse():
    assert number("$1,234.50") == 1234.5
    assert number("(1.5)") == -1.5
    assert number("--") is None
    assert fidelity._num("2") == 2.0


def test_1099b_amount_too_long_for_a_float_is_refused():
    with pytest.raises(ValueError):
        parse_money("9" * 400 + ".00")
    assert parse_money("(12.30)") == -12.3


@pytest.mark.parametrize("text", ["nan", "inf", "-inf", "1e999"])
def test_1099b_share_count_refuses_non_finite(text):
    assert etrade_gl._qty(text) is None
    assert etrade_gl._qty("1,250.5") == 1250.5


def _swap(row: str, old: str, new: str) -> str:
    assert row.count(old) == 1, row
    return row.replace(old, new)


@pytest.mark.parametrize("bad", ["nan", "inf"])
def test_fidelity_bad_quantity_is_a_line_error_and_the_rest_imports(bad):
    rows = list(ROWS)
    i = next(k for k, r in enumerate(rows) if "YOU BOUGHT" in r)
    rows[i] = _swap(rows[i], ",100,10,", f",100,{bad},")
    p = broker_activity.parse_file("fidelity", history_csv(rows), account="A", file_name=FILE_NAME)
    assert len(p.errors) == 1
    assert len(p.rows) == len(ROWS) - 1


@pytest.mark.parametrize("bad", ["nan", "inf"])
def test_etrade_bad_price_is_a_line_error_and_the_rest_imports(bad):
    rows = list(ETRADE_ROWS)
    i = next(k for k, r in enumerate(rows) if ",Bought,EXAMPLE TOTAL MARKET ETF" in r)
    rows[i] = _swap(rows[i], ",10,100.0,", f",10,{bad},")
    p = broker_activity.parse_file("etrade", etrade_csv(rows), account="A", file_name=ETRADE_FILE_NAME)
    assert len(p.errors) == 1
    assert len(p.rows) == len(ETRADE_ROWS) - 1


@pytest.mark.parametrize("bad", ["nan", "inf"])
def test_vanguard_bad_net_amount_is_a_line_error_and_the_rest_imports(bad):
    rows = list(VANGUARD_ROWS)
    i = next(k for k, r in enumerate(rows) if ",Sell,Sell," in r)
    rows[i] = _swap(rows[i], ",1000,0.5,999.5,", f",1000,0.5,{bad},")
    p = broker_activity.parse_file("vanguard", vanguard_csv(rows), account="A", file_name=VANGUARD_FILE_NAME)
    assert len(p.errors) == 1
    assert len(p.rows) == len([r for r in VANGUARD_ROWS if not r.lstrip().startswith("#")]) - 1
