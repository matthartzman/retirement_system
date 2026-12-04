"""A real baseline run saves the lots it sells with its result snapshot, so the Draw Forecast can name them.

Recording is on only for that run's own projection: Monte Carlo and scenario runs that copy the config
must not inherit it, and a plan with the feature off records nothing.
"""
from __future__ import annotations

import pytest

from src import local_store
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan


def _run(tmp_path, monkeypatch, *, disabled: str = ""):
    plan = make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    for var in ("RETIREMENT_SYSTEM_PLAN_DB", "RETIREMENT_SYSTEM_CONFIG_FILE",
                "RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES",
                "RETIREMENT_SYSTEM_FORCE_ALL_MODULES"):
        monkeypatch.delenv(var, raising=False)
    if disabled:
        monkeypatch.setenv("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", disabled)
    from src.active_plan import active_plan_data
    from src.report_compute import prepare_config_from_sectioned_data, run_projection_artifacts
    from src.workspace_context import active_plan_id
    c = prepare_config_from_sectioned_data(active_plan_data(), "", optimize_roth=False, skip_live_pricing=True)
    run = run_projection_artifacts(c, run_mc=False, enforce_release_gate=False)
    snap = local_store.latest_result_snapshot(plan_id=active_plan_id(), include_event_log=True)
    return run, snap


def test_a_baseline_run_saves_its_lot_sales_with_the_snapshot(tmp_path, monkeypatch):
    run, snap = _run(tmp_path, monkeypatch)
    sales = svc.lot_sale_events(snap["event_log"])
    assert sales, "the saved run carries no lot sales"
    assert {"year", "acct", "symbol", "purchase_date", "amount", "gain"} <= set(sales[0])
    cfg = run.config
    assert "_record_lot_sales" not in cfg and "_lot_sale_events" not in cfg
    assert not svc.lot_sale_events(cfg["projection_event_log"])   # the plan result does not carry them twice


def test_the_saved_lot_sales_reach_the_forecast(tmp_path, monkeypatch):
    _run(tmp_path, monkeypatch)
    payload = svc.build_payload()
    assert "lot_events" not in {i["key"] for i in payload["readiness"]["degraded"]}
    assert not any("Lot sales were not recorded" in n for n in payload["notices"])


def test_nothing_is_recorded_while_the_feature_is_off(tmp_path, monkeypatch):
    _, snap = _run(tmp_path, monkeypatch, disabled="draw_forecast")
    assert svc.lot_sale_events(snap["event_log"]) == []
