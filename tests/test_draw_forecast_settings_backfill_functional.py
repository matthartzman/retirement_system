"""A plan saved before the Draw Forecast settings existed gets the two rows, so a changed setting is kept
instead of lasting only for the session. A saved value is never overwritten."""
from __future__ import annotations

from src import plan_data_backfill
from src.server.app_core import PLAN_DATA_BACKFILL_ENTRIES
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan


def _backfill(tmp_path, change):
    ws = make_plan(tmp_path / "ws")
    store = ws.store()
    with store, store.transaction():
        for r in [r for r in store.all_rows() if r["subsection"] == "Draw Forecast"]:
            change(store, r)
        plan_data_backfill.apply_backfill(store, PLAN_DATA_BACKFILL_ENTRIES, ws.input_dir)
        data = store.sectioned_data()
        labels = [r["label"] for r in store.rows("Withdrawal Policy") if r["subsection"] == "Draw Forecast"]
    return data, labels


def test_an_older_plan_gets_both_rows_with_the_defaults(tmp_path):
    data, labels = _backfill(tmp_path, lambda store, r: store.delete_row(r["row_id"]))
    assert labels == ["draw_forecast_window_months", "draw_forecast_cover_months"]
    assert data["Withdrawal Policy"]["Draw Forecast"] == {"draw_forecast_window_months": "24",
                                                          "draw_forecast_cover_months": "3"}
    assert svc.stored_settings(data) == {"window_months": 24, "cover_months": 3}


def test_a_saved_setting_is_left_alone(tmp_path):
    data, labels = _backfill(tmp_path, lambda store, r: store.set_row(r["row_id"], value="12")
                             if r["label"] == "draw_forecast_window_months" else None)
    assert data["Withdrawal Policy"]["Draw Forecast"]["draw_forecast_window_months"] == "12"
    assert len(labels) == 2
