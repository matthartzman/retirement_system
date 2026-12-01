"""earned_income_last_year is stored as a year (W4-04: two tests that only matched a marker comment in
dashboard.js were removed with the comment; no frontend code names the field)."""
import csv
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


# Asserts the LIVE plan's own configured value ("2027") and that
# input/client_data.json mirrors it. The frozen fixture deliberately does not
# commit client_data.json (it is a derived artifact -- see conftest), so this
# check only has meaning against the real workspace.
@pytest.mark.requires_live_input("client_income.csv", "client_data.json")
def test_income_mirrors_store_earned_income_last_year_as_year_not_currency():
    with (ROOT / "input/client_income.csv").open(newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    row = next(r for r in rows if r.get("label") == "earned_income_last_year")
    assert row.get("value") == "2027"
    assert "$" not in row.get("value", "")
    data = json.loads((ROOT / "input/client_data.json").read_text(encoding="utf-8"))
    assert data["Cashflow"]["Earned Income"]["earned_income_last_year"] == "2027"
