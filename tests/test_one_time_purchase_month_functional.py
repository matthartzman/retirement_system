"""A one-time purchase may carry a month (optional). It survives a save, reaches the parsed config as
``lump_months`` and lets the Draw Forecast put the cash need in that month. Rows without one are unchanged.
"""
from __future__ import annotations

import pytest

from src import spending_tracker as st
from src.spending_budget_resolver import resolve_spending_inputs
from tests.plan_fixture import make_plan

YEAR = 2028


@pytest.fixture
def ws(tmp_path, monkeypatch):
    plan = make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    monkeypatch.delenv("RETIREMENT_SYSTEM_PLAN_DB", raising=False)
    monkeypatch.delenv("RETIREMENT_SYSTEM_CONFIG_FILE", raising=False)
    return plan


def _large_category(root) -> str:
    return next(cid for cid, info in st.taxonomy_flat(root, include_deleted=False).items()
                if info.get("tracking_type") == "Large Discretionary")


def _add_line(root, **extra):
    rows = st.load_unified_budget(root)
    rows.append({"kind": "line", "key": _large_category(root), "label": "Roof", "annual_budget": 24000,
                 "one_time_year": str(YEAR), **extra})
    st.save_unified_budget(root, rows)


def _mine(root):
    return [r for r in st.load_unified_budget(root) if r.get("label") == "Roof"]


def test_the_month_survives_a_save_and_a_second_save(ws):
    _add_line(ws.root, one_time_month="9")
    assert _mine(ws.root)[0]["one_time_month"] == "9"
    st.save_unified_budget(ws.root, st.load_unified_budget(ws.root))
    assert _mine(ws.root)[0]["one_time_month"] == "9"


@pytest.mark.parametrize("bad", ["", "0", "13", "June"])
def test_a_blank_or_impossible_month_is_not_stored(ws, bad):
    _add_line(ws.root, one_time_month=bad)
    assert _mine(ws.root)[0].get("one_time_month", "") == ""


def test_the_resolver_reports_the_month_without_changing_the_years_total(ws):
    before = resolve_spending_inputs(root=ws.root, year_range=range(2026, 2032))
    _add_line(ws.root, one_time_month="9")
    after = resolve_spending_inputs(root=ws.root, year_range=range(2026, 2032))
    assert after["lump"][YEAR] == pytest.approx(before["lump"].get(YEAR, 0.0) + 24000.0)
    assert after["lump_months"] == {YEAR: {9: 24000.0}}


def test_an_undated_purchase_adds_no_month(ws):
    _add_line(ws.root)
    assert resolve_spending_inputs(root=ws.root, year_range=range(2026, 2032))["lump_months"] == {}


def test_the_budget_lines_route_service_keeps_the_month(ws):
    from src.server_services.spending_service import SpendingService, SpendingServiceContext
    service = SpendingService(SpendingServiceContext(base_dir=ws.root))
    lines = service.budget_lines_payload()[0]["lines"]
    lines.append({"category_id": _large_category(ws.root), "label": "Roof", "amount_per_year": "24000",
                  "one_time_year": str(YEAR), "one_time_month": "4"})
    assert service.save_budget_lines_payload({"lines": lines})[1] == 200
    saved = [x for x in service.budget_lines_payload()[0]["lines"] if x["label"] == "Roof"]
    assert saved[0]["one_time_month"] == "4"


def test_a_dated_purchase_is_an_outflow_in_its_month_for_the_forecast():
    from src.draw_plan_facts import derive_plan_facts
    rows = [{"year": YEAR}]
    facts = derive_plan_facts(rows, [], {}, purchases={YEAR: {9: 24000.0}})
    assert facts["dated_outflows"][YEAR] == {9: 24000.0}
    taxed = derive_plan_facts([{"year": YEAR, "total_tax": 4000.0}], [], {}, purchases={YEAR: {9: 24000.0}})
    assert taxed["dated_outflows"][YEAR][9] == 25000.0   # shares September with an estimated tax payment
