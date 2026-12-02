"""Financial Insight must never show the demo plan.

Opening the demo in the planner switches the app's one active plan to ``demo.rpx``. Insights read
that active plan, so they showed the sample household. After ``never_resolve_demo_plan()`` (called by
Insights' ``main()``) the plan path is the plan Exit demo returns to, whatever is active.
"""
import pytest

from src import active_plan, plan_registry
from src.stores import PlanStore


@pytest.fixture
def ws(tmp_path, monkeypatch):
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.delenv(active_plan.PLAN_DB_ENV, raising=False)
    monkeypatch.delenv("RETIREMENT_SYSTEM_APP_DB", raising=False)
    monkeypatch.setattr(active_plan, "_NEVER_DEMO", False)
    plan_registry.invalidate()
    for name in ("plan.rpx", "demo.rpx"):
        with PlanStore.open(tmp_path / name) as store:
            store.set_value("Marker", "", "value", name)
    return tmp_path


def test_insights_path_ignores_active_demo(ws):
    real = plan_registry.register_plan_file(ws / "plan.rpx", name="Mine")
    demo = plan_registry.register_plan_file(ws / "demo.rpx", name="Demo", kind="demo")
    plan_registry.activate(real["plan_id"])
    plan_registry.activate(demo["plan_id"])

    assert active_plan.active_plan_path().name == "demo.rpx"  # the planner itself still shows the demo
    active_plan.never_resolve_demo_plan()
    assert active_plan.active_plan_path().name == "plan.rpx"
    assert active_plan.plan_path_for_workspace(ws).name == "plan.rpx"


def test_insights_path_unchanged_when_user_plan_active(ws):
    real = plan_registry.register_plan_file(ws / "plan.rpx", name="Mine")
    plan_registry.activate(real["plan_id"])
    active_plan.never_resolve_demo_plan()
    assert active_plan.active_plan_path().name == "plan.rpx"


def test_insights_refuses_when_only_the_demo_exists(ws):
    demo = plan_registry.register_plan_file(ws / "demo.rpx", name="Demo", kind="demo")
    plan_registry.activate(demo["plan_id"])
    for rec in plan_registry.list_plans():  # the registry auto-registers the workspace plan on first use
        if rec["kind"] != "demo":
            plan_registry.forget(rec["plan_id"])
    active_plan.never_resolve_demo_plan()
    with pytest.raises(plan_registry.PlanRegistryError):
        active_plan.active_plan_path()
