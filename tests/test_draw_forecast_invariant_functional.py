"""Real-plan invariant (design sections 6.3 and 11): for the frozen sample plan and the demo plan, run the engine,
save its rows as a build and read the forecast back through the service. The scheduled draws of every year and
account equal ``_account_withdrawals`` within one cent, and the rule inputs read from the real plan arrive.
"""
from __future__ import annotations

import pytest

from src import local_store
from src.draw_forecast import assert_matches_engine
from src.draw_plan_facts import estimated_tax
from src import draw_forecast_payload as payload_module
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan


@pytest.fixture(scope="module", params=["sample_frozen", "demo"])
def built(request, tmp_path_factory):
    plan = make_plan(tmp_path_factory.mktemp("ws"), fixture=request.param)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
        for var in ("RETIREMENT_SYSTEM_PLAN_DB", "RETIREMENT_SYSTEM_CONFIG_FILE",
                    "RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES",
                    "RETIREMENT_SYSTEM_FORCE_ALL_MODULES"):
            mp.delenv(var, raising=False)
        from src.active_plan import active_plan_data
        from src.planning_engines import project
        from src.report_compute import prepare_config_from_sectioned_data
        from src.workspace_context import active_plan_id
        data = active_plan_data()
        c = prepare_config_from_sectioned_data(data, "", optimize_roth=False, skip_live_pricing=True)
        c["_record_lot_sales"] = True
        rows = project(c)
        local_store.save_result_snapshot({"projection_rows": rows}, list(c.get("_lot_sale_events") or []),
                                         plan_snapshot_id=active_plan_id())
        fresh = prepare_config_from_sectioned_data(data, "", optimize_roth=False, skip_live_pricing=True)
        yield {"rows": rows, "config": fresh, "data": data, "result": svc.build_payload(window_months=36),
               "stored": svc.stored_settings(data)}


def test_scheduled_draws_equal_the_engine_for_every_year_and_account(built):
    assert built["result"]["readiness"]["ready"] is True
    assert_matches_engine(built["result"], built["rows"])


def test_the_plan_carries_the_draw_forecast_settings(built):
    assert built["stored"] == {"window_months": 24, "cover_months": 3}
    section = built["data"]["Withdrawal Policy"]["Draw Forecast"]
    assert {"draw_forecast_window_months", "draw_forecast_cover_months"} <= set(section)


def test_birth_dates_keep_the_plan_day(built):
    born = payload_module._members(built["config"], built["data"])
    household = built["data"]["Household"][""]
    for member, iso in born.items():
        assert int(iso[8:]) == int(household[f"{member}_dob"].split("/")[1])


def test_estimated_tax_months_need_more_cash_than_their_neighbours(built):
    """April and June carry an estimated payment. The demo household pays by wage withholding, so its months stay level."""
    need = {m["month"]: m["need"] for m in built["result"]["months"]}
    year = int(built["result"]["as_of"][:4]) + 1
    row = next(r for r in built["rows"] if r["year"] == year)
    if estimated_tax(row, []) > 0:
        assert need[f"{year}-04"] > need[f"{year}-03"] and need[f"{year}-06"] > need[f"{year}-05"]
    else:
        assert need[f"{year}-04"] == pytest.approx(need[f"{year}-03"], abs=0.02)


def test_every_month_lists_unfunded_and_other_moves(built):
    months = built["result"]["months"]
    assert all({"draws", "unfunded", "other"} <= set(m) for m in months)
    assert any(o["rule"] == "roth_conversion" for m in months for o in m["other"]) == any(
        float(r.get("roth_conv") or 0) > 0 for r in built["rows"]
        if str(r["year"]) in {m["month"][:4] for m in months if m["month"].endswith("-12")})
