"""The "Draw Forecast" workbook sheet (plan Phase 8): the same service result as ``GET /api/draw-forecast``,
written to sheet '41. Draw Forecast'. The sheet exists only while the ``draw_forecast`` switch is on.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from openpyxl import Workbook, load_workbook

import src.module_catalog as mc
from src import draw_forecast, local_store
from src.reporting import workbook_common as wc
from src.reporting.sheets_draw_forecast import SHEET, build_sheet_draw_forecast
from src.server_services import draw_forecast_service as svc
from tests.plan_fixture import make_plan
from tests.test_draw_forecast_unit import _build

ROOT = Path(__file__).resolve().parents[1]
FORCE_VARS = ("RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES", "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES",
              "RETIREMENT_SYSTEM_FORCE_ALL_MODULES")


def _texts(ws) -> list[str]:
    return [str(cell.value) for row in ws.iter_rows() for cell in row if cell.value is not None]


def _sheet(payload):
    ws = Workbook().active
    build_sheet_draw_forecast(ws, payload)
    return ws


def _table(ws, first_header: str, second_header: str) -> tuple[list[str], list[list]]:
    """(headers, data rows) of the table whose header row starts with the two given texts, up to a blank row."""
    grid = [list(r) for r in ws.iter_rows(values_only=True)]
    start = next(i for i, r in enumerate(grid) if r[:2] == [first_header, second_header])
    headers = [v for v in grid[start] if v is not None]
    out = []
    for r in grid[start + 1:]:
        if r[0] is None:
            break
        out.append(r[: len(headers)])
    return headers, out


def _payload(**over):
    return {"success": True, "enabled": True, **_build(**over)}


# ── registry and gating ─────────────────────────────────────────────────────────
def test_sheet_is_the_last_report_and_is_gated_by_the_draw_forecast_switch(monkeypatch):
    for var in FORCE_VARS:
        monkeypatch.delenv(var, raising=False)
    spec = wc._SHEET_REGISTRY[SHEET]
    assert SHEET == "41. Draw Forecast" and spec.module_key == "draw_forecast" and spec.slug == "draw_forecast"
    assert mc.CATALOG["draw_forecast"].sheet == SHEET
    reports = next(a["sheets"] for a in wc.WORKBOOK_SECTION_LAYOUT if a["code"] == "1")
    assert reports[-1] == SHEET   # appended, so no other report changes its letter
    assert mc.OPTIONAL_MODULE_SHEETS["draw_forecast"] == [SHEET]
    assert mc.module_enabled({"opt": {}}, "draw_forecast")
    assert not mc.module_enabled({"opt": {"draw_forecast": False}}, "draw_forecast")


def test_the_required_reserve_requirements_switch_stays_on_with_the_sheet(monkeypatch):
    for var in FORCE_VARS:
        monkeypatch.delenv(var, raising=False)
    status = mc.module_status({"opt": {"draw_forecast": True, "reserve_requirements": False}})
    assert status["reserve_requirements"]["enabled"]
    assert "draw_forecast" in status["reserve_requirements"]["required_by"]


# ── the sheet writes the service result ─────────────────────────────────────────
def test_every_scheduled_draw_is_written_with_the_payloads_amounts():
    payload = _payload()
    headers, rows = _table(_sheet(payload), "Month", "Cash at start")
    assert headers == ["Month", "Cash at start", "Cash need", "Account", "Draw", "What to sell", "Why", "Flags",
                       "Cash at end"]
    got = [(r[0], r[3], r[4]) for r in rows if r[4] is not None]
    want = []
    for m in payload["months"]:
        want += [(m["month"], d["account"], d["amount"]) for d in m["draws"]]
        want += [(m["month"], "Not covered", u["amount"]) for u in m["unfunded"]]
        want += [(m["month"], o.get("account") or "All taxable accounts", o["amount"]) for o in m["other"]]
    assert got == want and want
    assert {r[0] for r in rows} == {m["month"] for m in payload["months"]}   # a month with no draw is still listed
    # cash figures appear once per month, so a column total is not inflated
    assert [r[2] for r in rows if r[2] is not None] == [m["need"] for m in payload["months"]]
    taxable = next(d for m in payload["months"] for d in m["draws"] if d["type"] == "taxable" and "purchase_date" in d["assets"][0])
    sold = "\n".join(str(r[5]) for r in rows)
    assert taxable["assets"][0]["symbol"] in sold and taxable["assets"][0]["purchase_date"] in sold


def test_by_year_and_this_year_tables_match_the_payload():
    payload = _payload(ytd={"Joint": 400.0, "IRA": 100.0})
    ws = _sheet(payload)
    headers, rows = _table(ws, "Year", "Basis")
    for row, y in zip(rows, payload["years"], strict=True):
        assert row[0] == y["year"] and row[1] == ("Estimate" if y["estimate"] else "Scheduled")
        for account, amount in y["by_account"].items():
            assert row[headers.index(account)] == amount
        assert row[headers.index("Realized gain (taxable)")] == y["realized_gain"]
        assert row[headers.index("Not covered")] == y["unfunded"]
    _headers, this_year = _table(ws, "Account", "Planned")
    cur = payload["current_year"]
    assert this_year == [[a, v, cur["withdrawn_ytd"][a], cur["remaining"][a]] for a, v in cur["planned"].items()]


def test_without_year_to_date_the_withdrawn_columns_say_not_available():
    _headers, this_year = _table(_sheet(_payload(ytd=None)), "Account", "Planned")
    assert this_year and all(r[2] == r[3] == "Not available" for r in this_year)


def test_notices_readiness_dependencies_and_limits_are_written():
    payload = _payload(targets=None, features={"account_import": False, "qcd_giving": True})
    body = "\n".join(_texts(_sheet(payload)))
    for text in payload["notices"]:
        assert text in body
    for item in payload["readiness"]["degraded"]:
        assert item["message"] in body
    assert "Reserve Requirements" in body
    for key in payload["limitations"]:
        assert draw_forecast.LIMITATION_TEXT[key] in body
    assert payload["as_of"] in body


def test_a_missing_build_says_so_and_writes_no_tables():
    body = "\n".join(_texts(_sheet(svc.not_built_payload())))
    assert svc.BUILD_FIRST in body
    assert "Cash at start" not in body


def test_notice_does_not_claim_the_spouse_split_is_always_pro_rata():
    text = next(n for n in _build()["notices"] if "pro-rata" in n)
    assert "Withdrawal order" in text and "Owner Draw Selection" in text


# ── the build's own run ─────────────────────────────────────────────────────────
def test_the_service_can_read_one_named_run_instead_of_the_newest(tmp_path, monkeypatch):
    plan = make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(plan.root))
    for var in ("RETIREMENT_SYSTEM_PLAN_DB", "RETIREMENT_SYSTEM_CONFIG_FILE", *FORCE_VARS):
        monkeypatch.delenv(var, raising=False)
    from src.active_plan import active_plan_data
    from src.report_compute import prepare_config_from_sectioned_data, run_projection_artifacts
    from src.workspace_context import active_plan_id
    c = prepare_config_from_sectioned_data(active_plan_data(), "", optimize_roth=False, skip_live_pricing=True)
    run = run_projection_artifacts(c, run_mc=False, enforce_release_gate=False)
    assert run.result_id
    mine = svc.build_payload(snapshot_id=run.result_id)
    assert mine["readiness"]["ready"] and mine == svc.build_payload()   # what the page shows right after the build
    local_store.save_result_snapshot(
        {"projection_rows": [{"year": 2026, "_account_withdrawals": {"Member_1_IRA": 5.0}}]}, [],
        plan_snapshot_id=active_plan_id())
    assert svc.build_payload(snapshot_id=run.result_id)["months"] == mine["months"]
    assert svc.build_payload(snapshot_id="no-such-run")["readiness"]["ready"] is False


# ── a real build ────────────────────────────────────────────────────────────────
def _build_workbook(tmp: Path, *, on: bool) -> Path:
    work = tmp / "workspace"
    shutil.copytree(Path(os.environ["RETIREMENT_SYSTEM_WORKSPACE_ROOT"]), work)
    if not on:
        from src.stores import PlanStore
        with PlanStore.open(work / "plan.rpx") as store:
            mc.set_feature(store, "draw_forecast", False)
    env = {k: v for k, v in os.environ.items() if k not in FORCE_VARS}
    env.update(RETIREMENT_SYSTEM_WORKSPACE_ROOT=str(work), RETIREMENT_SYSTEM_PLAN_DB=str(work / "plan.rpx"),
               RETIREMENT_SYSTEM_OUTPUT_DIR=str(tmp / "out"), RETIREMENT_SYSTEM_APP_MODE="LOCAL",
               RETIREMENT_SYSTEM_WORKSPACE_ID="local", RETIREMENT_SYSTEM_DISABLE_LIVE_PRICE_PROVIDERS="1",
               RETIREMENT_MC_SIMS="16", RETIREMENT_MC_SENSITIVITY_SIMS="3")
    result = subprocess.run([sys.executable, "tools/build_workbook.py"], cwd=ROOT, env=env, text=True,
                            capture_output=True, timeout=600)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
    assert "Draw Forecast sheet is empty" not in result.stdout, result.stdout[-3000:]
    return next((tmp / "out").rglob("retirement_plan.xlsx"))


@pytest.mark.slow
def test_a_real_build_has_the_filled_sheet_only_while_the_switch_is_on(tmp_path):
    wb = load_workbook(_build_workbook(tmp_path / "on", on=True), read_only=True)
    name = next(n for n in wb.sheetnames if n.endswith("Draw Forecast"))
    assert name.startswith("1")   # a report
    body = "\n".join(str(v) for r in wb[name].iter_rows(values_only=True) for v in r if v is not None)
    assert "Cash at start" in body and "This year so far".upper() in body.upper()
    wb.close()
    off = load_workbook(_build_workbook(tmp_path / "off", on=False), read_only=True)
    assert not [n for n in off.sheetnames if "Draw Forecast" in n]
    off.close()
