"""The "needs your action" check (GET /api/attention) and its dismissals."""
from __future__ import annotations

import csv
from datetime import date, datetime, timezone

import pytest

from src import active_plan, attention, dismissals, monarch_autoupdate, platform_runtime, reconcile, remote_mode
from src import monarch_balances_import as mbi
from src import ytd_tracking as ytd
from src.server import app
from tests.route_modules import patch_route_modules

TODAY = date(2026, 10, 14)
NOW = datetime(2026, 10, 14, 4, 0, tzinfo=timezone.utc)


def _balances(base, rows, **kwargs):
    path = base / "Monarch Extractor" / "output" / "balances.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(mbi.EXPECTED_HEADER)
        w.writerows(rows)
    return mbi.import_balances(base, today=kwargs.get("today", TODAY), now=kwargs.get("now", NOW))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    base = tmp_path / "ws"
    (base / "input").mkdir(parents=True)
    ytd.write_account_setup(base / "input", [])
    with active_plan.workspace_store(base, write=True) as store:
        store.set_value("Other Assets", "Home", "value_as_of_plan_start", "1313000")
    assert _balances(base, [["2026-10-14", "family checking", "Family Checking", 13894.27],
                            ["2026-10-14", "high yield savings", "High Yield Savings", 5000.0]])["success"]
    patch_route_modules(monkeypatch, "_ytd_input_root", lambda: base / "input")
    c = app.test_client()
    c.base = base
    return c


def _add_checking(client):
    r = client.post("/api/cash-accounts", json={"name": "Family Checking", "balance": 13000, "as_of": "2026-10-01",
                                                "import_account_key": "family checking"})
    assert r.status_code == 200
    r = client.post("/api/reconcile/policy", json={"account_key": "family checking", "policy": "ask"})
    assert r.status_code == 200  # this page adds accounts as "Always update"; ask, so the difference waits


def _get(client, **kwargs):
    r = client.get("/api/attention", **kwargs)
    assert r.status_code == 200
    return r.get_json()


def _remote(monkeypatch):
    """The worker behind the gateway: remote mode on, every request carrying the worker token."""
    monkeypatch.setenv(remote_mode.REMOTE_MODE_ENV, "1")
    monkeypatch.setenv(remote_mode.TOKEN_ENV, "worker-token")
    return {"headers": {remote_mode.TOKEN_HEADER: "worker-token"}}


def _item(out, kind):
    return next((i for i in out["items"] if i["kind"] == kind), None)


def test_differences_and_unmatched_accounts_flag_account_reconciliation(client):
    _add_checking(client)
    out = _get(client)
    assert out["steps"]["monarch_reconciliation"]["count"] == 2
    reason = out["steps"]["monarch_reconciliation"]["reason"]
    assert "1 balance difference" in reason and "1 unmatched imported account" in reason


def test_ignore_is_stored_in_the_plan_and_clears_the_flag_and_the_cash_note(client):
    _add_checking(client)
    row = next(r for r in client.get("/api/reconcile").get_json()["rows"] if r["id"] == "setup:Family Checking")
    assert row["dismissed"] is False
    r = client.post("/api/attention/dismiss", json={"kind": "reconcile", "keys": [row["dismiss_key"]]})
    assert r.status_code == 200
    rows = client.get("/api/reconcile").get_json()["rows"]
    assert next(x for x in rows if x["id"] == row["id"])["dismissed"] is True
    assert _get(client)["steps"]["monarch_reconciliation"]["count"] == 1  # the unmatched account is still open
    assert client.get("/api/cash-accounts").get_json()["accounts"][0]["waiting"] is None
    assert client.post("/api/attention/dismiss", json={"kind": "reconcile", "restore": True}).status_code == 200
    assert _get(client)["steps"]["monarch_reconciliation"]["count"] == 2


def test_a_new_imported_number_asks_again_after_ignore(client):
    _add_checking(client)
    row = next(r for r in client.get("/api/reconcile").get_json()["rows"] if r["id"] == "setup:Family Checking")
    client.post("/api/attention/dismiss", json={"kind": "reconcile", "keys": [row["dismiss_key"]]})
    assert _balances(client.base, [["2026-10-15", "family checking", "Family Checking", 14000],
                                   ["2026-10-15", "high yield savings", "High Yield Savings", 5000.0]],
                     today=date(2026, 10, 15), now=datetime(2026, 10, 15, 4, tzinfo=timezone.utc))["success"]
    assert _get(client)["steps"]["monarch_reconciliation"]["count"] == 2


def test_browser_stored_ignores_are_carried_over_only_when_they_match(client):
    _add_checking(client)
    legacy = ["setup:Family Checking@13894.27", "setup:Gone@1", "junk"]
    r = client.post("/api/attention/dismiss", json={"kind": "reconcile", "legacy": legacy})
    assert r.get_json()["carried"] == ["setup:Family Checking@13894.27"]
    assert _get(client)["steps"]["monarch_reconciliation"]["count"] == 1


def test_waiting_sales_flag_the_sales_ledger(client):
    with active_plan.workspace_store(client.base, write=True) as store:
        store.sales.add_candidate(source="monarch", account="Family Checking", symbol="VTI", sale_date="2026-10-02", amount=500.0)
    out = _get(client)
    assert out["steps"]["sales_ledger"]["count"] == 1
    assert _item(out, "sales")["go"] == {"step": "sales_ledger", "tab": "fix", "sec": "queue"}


TAX_ROWS = [{"constant": "state_standard_deduction", "year": 2026, "category": "State", "status": "STALE",
             "last_reviewed": "2025-01-01", "blocking": False}]


@pytest.fixture()
def pinned(monkeypatch):
    """Today and the tax dashboard fixed, so no test here depends on the clock or on the reference data."""
    from src import governance
    monkeypatch.setattr(platform_runtime, "today", lambda: TODAY)
    monkeypatch.setattr(governance, "tax_law_dashboard", lambda: [dict(r) for r in TAX_ROWS])


def test_tax_values_due_can_be_marked_as_checked(client, pinned):
    out = _get(client)
    item = _item(out, "tax")
    assert item and item["step"] == "start" and item["count"] == len(item["keys"]) == len(item["details"]) > 0
    client.post("/api/attention/dismiss", json={"kind": "tax", "keys": item["keys"]})
    again = _get(client)
    assert _item(again, "tax") is None and "start" not in again["steps"]


def test_rejected_import_is_flagged_until_dismissed(client):
    assert not _balances(client.base, [])["success"]
    item = _item(_get(client), "import")
    assert item["step"] == "system_configuration" and "rejected" in item["reason"]
    client.post("/api/attention/dismiss", json={"kind": "import", "keys": item["keys"]})
    assert _item(_get(client), "import") is None


def test_rejected_import_clears_when_a_later_import_succeeds(client):
    assert not _balances(client.base, [])["success"]
    assert _balances(client.base, [["2026-10-14", "family checking", "Family Checking", 1.0],
                                   ["2026-10-14", "high yield savings", "High Yield Savings", 2.0]])["success"]
    assert _item(_get(client), "import") is None


def test_failed_transaction_import_is_flagged(client):
    monarch_autoupdate.write_status(client.base, success=False, errors=["file is locked"], now=NOW)
    item = _item(_get(client), "import")
    assert item and "transaction" in item["reason"]


def test_a_stalled_feed_needs_an_earlier_delivery_or_a_known_failure(client, monkeypatch):
    fresh = {"last_extract_at": None, "stale": True, "failure": None}
    monkeypatch.setattr(monarch_autoupdate, "get_extractor_freshness", lambda base: dict(fresh))
    assert _item(_get(client), "import") is None  # never set up: nothing to act on
    fresh["last_extract_at"] = "2026-10-01T04:00:00Z"
    assert "stalled" in _item(_get(client), "import")["reason"]


def test_one_failing_check_does_not_hide_the_others(client, monkeypatch):
    _add_checking(client)
    monkeypatch.setattr(reconcile, "build_rows", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    out = _get(client)
    assert out["failed"] == ["account balances"]
    assert "monarch_reconciliation" not in out["steps"] and _item(out, "tax")


def test_check_skips_named_providers(client):
    out = attention.check(client.base / "input", skip=("tax",))
    assert _item(out, "tax") is None


def test_a_remote_session_gets_no_tax_item_and_cannot_dismiss_one(client, pinned, monkeypatch):
    """W2-03: install-wide tax values are the operator's; the worker behind the gateway never offers them."""
    assert _item(_get(client), "tax")  # the desktop still gets it
    hdr = _remote(monkeypatch)
    out = _get(client, **hdr)
    assert _item(out, "tax") is None and "start" not in out["steps"]
    refused = client.post("/api/attention/dismiss", json={"kind": "tax", "keys": ["x"]}, **hdr)
    assert refused.status_code == 403 and refused.get_json()["error"] == remote_mode.DISABLED_FEATURE
    assert client.post("/api/attention/dismiss", json={"kind": "reconcile", "restore": True}, **hdr).status_code == 200


def test_a_view_only_session_cannot_dismiss(client, monkeypatch):
    """W2-05: the dismiss route needs write_config; a session without it is refused and nothing is stored."""
    from src.server import attention_routes
    from src.server.app_core import jsonify

    monkeypatch.setattr(attention_routes, "_require", lambda perm: (jsonify({"success": False}), 403) if perm == "write_config" else None)
    assert client.post("/api/attention/dismiss", json={"kind": "import", "keys": ["k"]}).status_code == 403
    with active_plan.workspace_store(client.base) as store:
        assert dismissals.keys(store, "import") == set()


def _job_failed(client, when):
    monarch_autoupdate.write_balances_status(client.base, success=False, status="failed", detail="login expired", now=when)


def test_a_failed_daily_balance_job_is_flagged_until_a_later_import(client):
    """W2-05: the import below ran at 04:00 UTC (written with +00:00); the job stamp uses Z. Order decides."""
    _job_failed(client, NOW.replace(hour=5))
    item = _item(_get(client), "import")
    assert item and "daily account balance import failed: login expired" in item["reason"]
    _job_failed(client, NOW.replace(hour=3))  # the accepted import is newer than the failed run
    assert _item(_get(client), "import") is None


def test_the_job_comparison_does_not_depend_on_the_timestamp_spelling(client):
    assert attention._stamp("2026-10-14T05:00:00Z") == attention._stamp("2026-10-14T05:00:00+00:00")
    assert attention._stamp("2026-10-14T05:00:00") == attention._stamp("2026-10-14T05:00:00Z")  # no zone means UTC
    assert attention._stamp("2026-10-14 05:00:00+00:00") > attention._stamp("2026-10-14T04:59:59Z")
    assert attention._stamp("not a time") is None and attention._stamp(None) is None
    assert attention._stamp("2026-10-14T05:30:00+02:00") < attention._stamp("2026-10-14T04:00:00Z")  # an instant, not text


def test_an_unreadable_job_stamp_still_shows_the_failure(client, monkeypatch):
    monkeypatch.setattr(monarch_autoupdate, "load_balances_status",
                        lambda base: {"success": False, "status": "failed", "detail": "x", "last_run_at": "garbled"})
    assert _item(_get(client), "import")


def _part_b(client, value):
    with active_plan.workspace_store(client.base, write=True) as store:
        store.set_value("Wellness", "Medicare", "part_b_base_premium_monthly", value)


def test_a_part_b_premium_below_the_current_row_is_flagged_as_a_plan_assumption(client, pinned):
    assert _item(_get(client), "assumption") is None  # blank: the dated rows apply
    _part_b(client, "$185")
    item = _item(_get(client), "assumption")
    assert item["step"] == "retirement_wellness" and item["kind"] != "tax" and item["count"] == 1
    assert "$185.00" in item["reason"] and "$202.90" in item["reason"] and "2026" in item["reason"]
    assert _get(client)["steps"]["retirement_wellness"]["count"] == 1


def test_part_b_at_or_above_the_current_row_is_not_flagged(client, pinned):
    for value in ("202.90", "$210", "not a number"):
        _part_b(client, value)
        assert _item(_get(client), "assumption") is None


def test_the_part_b_flag_can_be_dismissed_and_returns_when_the_value_or_year_changes(client, pinned, monkeypatch):
    _part_b(client, "185")
    item = _item(_get(client), "assumption")
    assert client.post("/api/attention/dismiss", json={"kind": "assumption", "keys": item["keys"]}).status_code == 200
    assert _item(_get(client), "assumption") is None
    _part_b(client, "190")
    assert _item(_get(client), "assumption")
    _part_b(client, "185")
    monkeypatch.setattr(platform_runtime, "today", lambda: date(2027, 1, 5))  # the 2027 row is $209.40
    assert "$209.40" in _item(_get(client), "assumption")["reason"]


def test_a_remote_member_sees_the_part_b_flag_for_their_own_plan(client, pinned, monkeypatch):
    hdr = _remote(monkeypatch)
    _part_b(client, "185")
    out = _get(client, **hdr)
    assert _item(out, "assumption") and _item(out, "tax") is None
