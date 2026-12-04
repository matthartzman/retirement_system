"""Financial Insights "Next planned draw" card (Draw Forecast design section 14).

The card is data added to the Current Snapshot payload. It is hidden when Draw Forecast is off or not ready, says so
when the build is older than this month, and prices its share estimate at the snapshot's live quotes.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest

from financial_trends_reporter import next_draw
from src import local_store
from src import draw_forecast_payload as payload_module
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan

TODAY = date(2026, 12, 2)


def _payload(created_at="2026-12-01 09:00:00", **over):
    base = {
        "success": True, "enabled": True, "readiness": {"ready": True, "degraded": [], "missing": []},
        "snapshot": {"created_at": created_at, "first_year": 2026},
        "months": [
            {"month": "2026-12", "draws": []},
            {"month": "2027-03", "draws": [
                {"account": "Joint brokerage", "amount": 18500.0, "assets": [
                    {"symbol": "VTI", "purchase_date": "2019-04-02", "amount": 18500.0, "est_shares": None}]}]},
            {"month": "2027-04", "draws": [
                {"account": "Matt IRA", "amount": 4000.0, "assets": [{"asset_class": "Bonds", "amount": 4000.0}]},
                {"account": "Joint brokerage", "amount": 900.0, "assets": []}]},
        ],
    }
    base.update(over)
    return base


def test_hidden_when_the_switch_is_off():
    assert next_draw.card(svc.switch_off_payload(), TODAY) is None


def test_hidden_when_not_ready():
    assert next_draw.card(svc.not_built_payload(), TODAY) is None
    assert next_draw.card(_payload(readiness={"ready": False, "degraded": [], "missing": [{"key": "lots"}]}), TODAY) is None


def test_hidden_when_no_draw_is_planned():
    assert next_draw.card(_payload(months=[{"month": "2026-12", "draws": []}]), TODAY) is None


def test_two_draws_in_order_with_what_to_sell():
    out = next_draw.card(_payload(), TODAY, {"VTI": 100.0})
    assert [d["month"] for d in out["draws"]] == ["2027-03", "2027-04"]
    first, second = out["draws"]
    assert first["line"] == "March 2027, Joint brokerage, $18,500. Sell VTI (2019 lot), about 185 shares."
    assert second["line"] == "April 2027, Matt IRA, $4,000. Sell Bonds."
    assert out["planner_path"] == next_draw.PLANNER_PAGE
    assert "not advice" in out["note"]


def test_share_estimate_follows_the_live_price():
    cheap = next_draw.card(_payload(), TODAY, {"VTI": 100.0})["draws"][0]["line"]
    dear = next_draw.card(_payload(), TODAY, {"VTI": 250.0})["draws"][0]["line"]
    assert "about 185 shares" in cheap and "about 74 shares" in dear


def test_no_price_gives_no_share_count_rather_than_a_guess():
    line = next_draw.card(_payload(), TODAY, {})["draws"][0]["line"]
    assert line == "March 2027, Joint brokerage, $18,500. Sell VTI (2019 lot)."


def test_stale_line_only_when_built_before_this_month():
    fresh = next_draw.card(_payload("2026-12-01 09:00:00"), TODAY)
    assert fresh["stale"] is False and fresh["stale_note"] is None
    old = next_draw.card(_payload("2026-11-20T09:00:00"), TODAY)
    assert old["stale"] is True
    assert old["stale_note"] == "Plan built 2026-11-20; numbers may be stale."


# ---- the wiring: the service, the switch and the live quotes -------------------------------------------------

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


def test_load_passes_live_quotes_to_the_service(ws, monkeypatch):
    seen = {}

    def fake_build(price_lookup=None, **_):
        seen["prices"] = price_lookup({"VTI", "CASH", "BND"})
        return _payload()

    monkeypatch.setattr(svc, "build_payload", fake_build)
    asked = []

    def quotes(symbols):
        asked.append(list(symbols))
        return {"VTI": {"price": 250.0}, "BND": {"price": None}}

    out = next_draw.load(ws.root, quotes, TODAY)
    assert asked == [["BND", "VTI"]]                      # cash symbols are not quoted
    assert seen["prices"] == {"VTI": 250.0}
    assert "about 74 shares" in out["draws"][0]["line"]   # 18,500 / 250


def test_load_hides_the_card_when_the_service_fails(ws, monkeypatch):
    def boom(**_):
        raise RuntimeError("locked")
    monkeypatch.setattr(svc, "build_payload", boom)
    assert next_draw.load(ws.root, lambda s: {}, TODAY) is None


def test_load_ignores_a_workspace_that_is_not_the_planners_active_plan(ws, tmp_path, monkeypatch):
    monkeypatch.setattr(svc, "build_payload", lambda **_: _payload())
    other = make_plan(tmp_path / "other")
    assert next_draw.load(other.root, lambda s: {}, TODAY) is None


def _save_snapshot(event_log):
    from src.workspace_context import active_plan_id
    rows = [{"year": year,
             "_account_withdrawals": {"Member_1_Trust": 24000.0, "Member_1_IRA": 12000.0},
             "_rmd_by_account": {},
             "_account_opening": {"Member_1_Trust": 500000.0, "Member_1_IRA": 400000.0}}
            for year in range(2026, 2030)]
    local_store.save_result_snapshot({"projection_rows": rows}, event_log, plan_snapshot_id=active_plan_id())


def test_without_a_build_the_real_service_hides_the_card(ws):
    """Without a build the real service reports not ready, so the card is hidden (the end-to-end hidden path)."""
    assert next_draw.load(ws.root, lambda s: {}, TODAY) is None


def test_the_lookup_replaces_plan_prices_only_where_it_knows_a_symbol():
    class Engine:
        prices = {"VTI": 100.0, "BND": 70.0}
        lots = {}
    c = {"lot_engine": Engine()}
    out = payload_module._with_live_prices(c, [{"symbol": "VXUS"}], lambda syms: {"VTI": 120.0, "VXUS": 60.0, "BND": 0})
    assert out["lot_engine"].prices == {"VTI": 120.0, "BND": 70.0, "VXUS": 60.0}
    assert Engine.prices == {"VTI": 100.0, "BND": 70.0}          # the plan's own engine is untouched
    broken = payload_module._with_live_prices(c, [], lambda syms: (_ for _ in ()).throw(OSError("offline")))
    assert broken["lot_engine"].prices == {"VTI": 100.0, "BND": 70.0}


def test_the_route_passes_no_lookup():
    import inspect
    from src.server import draw_forecast_routes
    assert "price_lookup" not in inspect.getsource(draw_forecast_routes)


_NODE = r"""
const [view, live, moneyUrl, json] = process.argv.slice(1);
const m = await import(live);
const money = await import(moneyUrl);
money.setMoneyView({ allowed: view === "percent" ? "percent" : "both", shown: view });
console.log(m.nextDrawHtml(JSON.parse(json)));
"""


def _render(view, card):
    import json
    import shutil
    import subprocess
    node = shutil.which("node")
    assert node, "node is required for the frontend tests"
    root = Path(__file__).resolve().parents[1] / "financial_trends_reporter" / "frontend"
    out = subprocess.run([node, "--input-type=module", "-e", _NODE, view, (root / "live_snapshot.js").as_uri(),
                          (root / "money_view.js").as_uri(), json.dumps(card)],
                         capture_output=True, text=True, timeout=60, check=True)
    return out.stdout


def test_front_end_card_text_link_and_percent_view():
    card = next_draw.card(_payload("2026-11-20T09:00:00"), TODAY, {"VTI": 100.0})
    html = _render("dollars", card)
    assert "Next planned draw" in html and "Sell VTI (2019 lot), about 185 shares." in html
    assert "Then: April 2027" in html and "Plan built 2026-11-20; numbers may be stale." in html
    assert 'href="/#draw_forecast"' in html and "not advice" in html
    assert 'href=' not in _render("dollars", next_draw.card(_payload(), TODAY, {}, link=False))
    assert _render("percent", card).strip() == ""


def test_percent_only_viewers_never_receive_the_card():
    """The card's lines carry dollar amounts and share counts, so the percent view drops it before scaling."""
    from financial_trends_reporter import percent_view
    body = {"as_of": "x", "next_draw": next_draw.card(_payload(), TODAY, {"VTI": 100.0})}
    out = percent_view.percent_body("/api/live-snapshot", body, 0.0001)
    assert "next_draw" not in out
    assert "18,500" not in str(out)

# --- months the plan has no draw left for -----------------------------------------------------

def _short_months():
    months = _payload()["months"]
    months[0]["unfunded"] = [{"amount": 107500.0}]
    months[2]["unfunded"] = [{"amount": 500.0}, {"amount": 1000.0}]
    return months


def test_uncovered_months_are_named_beside_the_next_draw():
    out = next_draw.card(_payload(months=_short_months()), TODAY, {})
    assert out["uncovered"] == "Not covered: December 2026, $107,500, with no planned draw left that year. "                                "2 months are short, $109,000 in all."
    html = _render("dollars", out)
    assert "Not covered: December 2026, $107,500" in html and "Then: April 2027" in html
    assert _render("percent", out).strip() == ""


def test_one_short_month_is_named_without_a_total():
    months = _payload()["months"]
    months[0]["unfunded"] = [{"amount": 2000.0}]
    assert next_draw.card(_payload(months=months), TODAY)["uncovered"] ==         "Not covered: December 2026, $2,000, with no planned draw left that year."


def test_the_card_still_shows_when_every_need_is_uncovered():
    out = next_draw.card(_payload(months=[{"month": "2026-12", "draws": [], "unfunded": [{"amount": 900.0}]}]), TODAY)
    assert out["draws"] == []
    html = _render("dollars", out)
    assert "Next planned draw" in html and "No draw is planned" in html and "Not covered: December 2026, $900" in html


def test_a_fully_covered_forecast_has_no_uncovered_line():
    assert next_draw.card(_payload(), TODAY)["uncovered"] is None
