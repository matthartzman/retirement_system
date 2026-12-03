"""``GET /api/draw-forecast`` (design sections 8.3, 11, 13): response shape, the no-build and switch-off
responses, query overrides and their range checks, the remote declaration, and a snapshot that has no lot sales.

The route is read-only: it reads the newest saved result snapshot and never runs the engine.
"""
from __future__ import annotations

import pytest

from src import local_store
from src.server import app
from src.server.route_registry import READ, declaration
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan

HEADERS = {"X-User-Role": "admin"}
URL = "/api/draw-forecast"


@pytest.fixture
def ws(tmp_path, monkeypatch):
    plan = make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    monkeypatch.delenv("RETIREMENT_SYSTEM_PLAN_DB", raising=False)
    monkeypatch.delenv("RETIREMENT_SYSTEM_CONFIG_FILE", raising=False)
    for var in ("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES",
                "RETIREMENT_SYSTEM_FORCE_ALL_MODULES"):
        monkeypatch.delenv(var, raising=False)
    return plan


@pytest.fixture
def client(ws):
    return app.test_client()


def _get(client, query=""):
    return client.get(URL + query, headers=HEADERS)


def _save_snapshot(event_log=None):
    """A saved run of the frozen sample plan's accounts: a taxable, a pre-tax and a Roth draw each year."""
    from src.workspace_context import active_plan_id
    rows = []
    for i, year in enumerate(range(2026, 2032)):
        g = 1.04 ** i
        rows.append({"year": year,
                     "_account_withdrawals": {"Member_1_Trust": 24000.0, "Member_1_IRA": 12000.0, "Member_1_Roth": 3000.0},
                     "_rmd_by_account": {},
                     "_account_opening": {"Member_1_Trust": 500000.0 * g, "Member_1_IRA": 400000.0 * g,
                                          "Member_1_Roth": 100000.0 * g}})
    local_store.save_result_snapshot({"projection_rows": rows}, event_log or [], plan_snapshot_id=active_plan_id())


def test_remote_and_write_class_are_declared():
    decl = declaration("GET", URL)
    assert decl is not None
    assert decl.remote_allowed
    assert decl.writes == READ


def test_no_build_returns_the_readiness_response(client):
    r = _get(client)
    assert r.status_code == 200
    body = r.get_json()
    assert body["enabled"] is True
    assert body["readiness"]["ready"] is False
    assert body["readiness"]["missing"] == [{"key": "build", "message": "Build the plan to see the draw forecast."}]
    assert body["months"] == [] and body["years"] == []


def test_switch_off_returns_the_enable_path_not_an_error(client, monkeypatch):
    monkeypatch.setenv("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", "draw_forecast")
    r = _get(client)
    assert r.status_code == 200
    body = r.get_json()
    assert body["enabled"] is False
    assert "Plan Features" in body["enable_path"] and "Draw Forecast" in body["enable_path"]


def test_response_shape_with_a_snapshot(client):
    _save_snapshot()
    body = _get(client).get_json()
    assert body["success"] is True and body["enabled"] is True
    assert body["schema"] == "draw_forecast_v1"
    assert set(body) >= {"as_of", "snapshot", "settings", "readiness", "months", "years", "current_year",
                         "notices", "limitations"}
    assert body["settings"]["window_months"] == svc.DEFAULT_WINDOW
    assert body["settings"]["cover_months"] == svc.DEFAULT_COVER
    assert len(body["months"]) == svc.DEFAULT_WINDOW
    assert {"month", "cash_start", "need", "draws", "cash_end"} <= set(body["months"][0])
    assert [y["year"] for y in body["years"]] == list(range(2026, 2032))
    assert body["readiness"]["ready"] is True


def test_snapshot_without_lot_events_is_a_readiness_state_not_an_error(client):
    _save_snapshot(event_log=[{"type": "EvWithdraw", "year": 2026, "acct": "Member_1_Trust", "amount": 1.0}])
    r = _get(client)
    assert r.status_code == 200
    body = r.get_json()
    keys = {d["key"]: d["message"] for d in body["readiness"]["degraded"]}
    assert keys["lot_events"] == "Build again to see which lots to sell."
    assert any("by asset class" in n for n in body["notices"])


def test_query_overrides_change_the_window_and_cover(client):
    _save_snapshot()
    body = _get(client, "?window_months=6&cover_months=5").get_json()
    assert len(body["months"]) == 6
    assert body["settings"]["window_months"] == 6
    assert body["settings"]["cover_months"] == 5
    assert len(_get(client, "?window_months=36").get_json()["months"]) == 36


@pytest.mark.parametrize("query", ["?window_months=5", "?window_months=37", "?window_months=0",
                                   "?cover_months=0", "?cover_months=13", "?window_months=abc",
                                   "?cover_months=2.5"])
def test_out_of_range_overrides_are_refused(client, query):
    _save_snapshot()
    r = _get(client, query)
    assert r.status_code == 400
    assert r.get_json()["success"] is False


def test_lot_sale_events_are_picked_out_by_their_fields():
    sale = {"year": 2026, "acct": "A", "symbol": "VTI", "purchase_date": "2015-01-02", "amount": 100.0,
            "basis": 40.0, "gain": 60.0, "long_term": True, "reason": "withdrawal"}
    assert svc.lot_sale_events([{"type": "EvWithdraw", "year": 2026}, sale, {"payload": sale}]) == [sale, sale]
    assert svc.lot_sale_events(None) == []


def test_stored_settings_fall_back_when_missing_or_out_of_range():
    assert svc.stored_settings({}) == {"window_months": 24, "cover_months": 3}
    data = {"Withdrawal Policy": {"Draw Forecast": {"draw_forecast_window_months": "12",
                                                    "draw_forecast_cover_months": "99"}}}
    assert svc.stored_settings(data) == {"window_months": 12, "cover_months": 3}
