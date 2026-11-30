"""WP6.1/6.2: holdings, liabilities, HSA schedule and targets live in plan.db tables;
the product readers see the active plan's tables."""
import csv
import io

import pytest

from tests.plan_fixture import fixture_dir, make_plan
from src.csv_exchange import FLAT_DATASET_FILES, dataset_csv_text
from src.stores import PlanStore


def _csv_rows(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


@pytest.mark.parametrize("fixture", ["sample_frozen", "demo"])
def test_make_plan_loads_the_datasets_into_the_plan_file(tmp_path, fixture):
    ws = make_plan(tmp_path, fixture)
    with ws.store(readonly=True) as store:
        assert store.holdings.count() == len(_csv_rows(ws.input_dir / "client_holdings.csv"))


def test_readers_follow_the_active_plan_not_the_workspace_files(tmp_path, monkeypatch):
    from src.active_plan import PLAN_DB_ENV
    from src.plan_datasets import active_dataset_text

    ws = make_plan(tmp_path, "sample_frozen")
    monkeypatch.setenv(PLAN_DB_ENV, str(ws.plan_db))
    assert active_dataset_text("holdings").splitlines()[0].startswith("account,symbol")
    with ws.store() as store:
        store.holdings.replace_all([])
    assert active_dataset_text("holdings") is None  # an empty table reads as "no file"
