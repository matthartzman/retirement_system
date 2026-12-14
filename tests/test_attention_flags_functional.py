"""The "needs your action" check (GET /api/attention) and its dismissals."""
from __future__ import annotations

import csv
from datetime import date, datetime, timezone

import pytest

from src import active_plan, attention, monarch_autoupdate, reconcile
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


def _get(client):
    r = client.get("/api/attention")
    assert r.status_code == 200
    return r.get_json()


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


def test_tax_values_due_can_be_marked_as_checked(client):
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
