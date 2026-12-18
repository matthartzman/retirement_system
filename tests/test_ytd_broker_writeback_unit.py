"""YTD writeback from broker files (src/ytd_broker_writeback.py): only the income of applied imports, into the mapped
Investment account, kept in step with imports and reverts, and removable."""
from datetime import date

import pytest

from src import active_plan, broker_import, cash_ledger, ytd_broker_writeback as wb, ytd_tracking as ytd
from tests.broker_activity_fixtures import FILE_NAME, history_csv

ACCT = "Member_1_HSA"
YTD_ACCT = "Example HSA"
TODAY = date(2026, 12, 17)
SETUP = [{"Account": YTD_ACCT, "Role": "Investment", "Mapped Investment Account": ACCT},
         {"Account": "Family Checking", "Role": "Cash / spending"}]
HOLDINGS = [{"account": ACCT, "symbol": "TOTL", "purchase_date": "2025-12-30", "shares": "5", "purchase_price": "90",
             "lot_type": "buy", "note": ""}]
CHECKING = {"Date": "2026-03-02", "Merchant": "Grocer", "Category": "Groceries", "Account": "Family Checking",
            "Amount": "-50.00"}
INCOME = 205.62   # the fixture's three dividends: 201 + 4.50 + 0.12 (a sweep fund's dividend is still income)


@pytest.fixture
def ws(tmp_path):
    base = tmp_path / "ws"
    (base / "input").mkdir(parents=True)
    with active_plan.workspace_store(base, write=True) as store:
        store.dataset("holdings").replace_all(HOLDINGS)
        store.dataset("ytd_account_setup").replace_all(SETUP)
        store.dataset("ytd_transactions").replace_all([CHECKING])
    return base / "input"


def _rows(ws):
    with active_plan.workspace_store(ws.parent) as store:
        return store.dataset("ytd_transactions").rows()


def _written(ws):
    return [r for r in _rows(ws) if wb.is_writeback_row(r)]


def _commit(ws, **kw):
    return broker_import.commit(ws, broker="fidelity", text=history_csv(), file_name=FILE_NAME, account=ACCT, **kw)


def test_desired_rows_take_only_income_of_applied_imports_into_the_mapped_account():
    imports = [{"import_id": 1, "status": "applied", "broker": "fidelity"},
               {"import_id": 2, "status": "reverted", "broker": "fidelity"}]
    act = [
        {"import_id": 1, "row_key": "a#0", "kind": "dividend", "account": ACCT, "run_date": "2026-05-06", "symbol": "SHRT",
         "description": "DIV", "amount": 4.5},
        {"import_id": 1, "row_key": "b#0", "kind": "interest", "account": ACCT, "run_date": "2026-06-01", "symbol": "",
         "description": "INT", "amount": 1.25},
        {"import_id": 1, "row_key": "c#0", "kind": "sell", "account": ACCT, "run_date": "2026-06-02", "symbol": "TOTL",
         "description": "SOLD", "amount": 110.0},
        {"import_id": 1, "row_key": "d#0", "kind": "buy", "account": ACCT, "run_date": "2026-06-03", "symbol": "TOTL",
         "description": "BOUGHT", "amount": -100.0},
        {"import_id": 2, "row_key": "e#0", "kind": "dividend", "account": ACCT, "run_date": "2026-06-04", "symbol": "X",
         "description": "DIV", "amount": 9.0},
        {"import_id": 1, "row_key": "f#0", "kind": "dividend", "account": "Member_2_IRA", "run_date": "2026-06-05",
         "symbol": "Y", "description": "DIV", "amount": 3.0},
    ]
    rows, unmapped = wb.desired_rows(act, imports, SETUP)
    assert [(r["Monarch Id"], r["Category"], r["Account"], r["Amount"]) for r in rows] == [
        ("broker:a#0", "Dividends & Capital Gains", YTD_ACCT, "4.50"),
        ("broker:b#0", "Interest", YTD_ACCT, "1.25")]
    assert all(r["Tags"] == wb.TAG for r in rows)
    assert unmapped == ["Member_2_IRA"]


def test_import_writes_the_income_and_the_ytd_summary_counts_it(ws):
    assert ytd.ytd_summary(ws, today=TODAY)["actual"]["investment_income"] == 0
    _commit(ws)
    written = _written(ws)
    assert len(written) == 3 and round(sum(float(r["Amount"]) for r in written), 2) == INCOME
    assert {r["Account"] for r in written} == {YTD_ACCT}
    s = ytd.ytd_summary(ws, today=TODAY)
    assert s["actual"]["investment_income"] == INCOME
    w = s["broker_writeback"]
    assert w["enabled"] and w["up_to_date"] and w["rows"] == 3 and w["income_by_year"] == {"2026": INCOME}
    # Trades are not copied (they reach YTD through holdings and the confirmed-sales ledger).
    assert not any(r["Category"].lower() in ("buy", "sell") for r in written)


def test_sync_is_idempotent_and_keeps_the_owners_rows(ws):
    _commit(ws)
    before = _rows(ws)
    out = wb.sync(ws)
    assert out["changed"] is False and out["added"] == 0 and _rows(ws) == before
    assert [r for r in before if not wb.is_writeback_row(r)][0]["Merchant"] == "Grocer"


def test_revert_takes_the_income_back_out(ws):
    out = _commit(ws)
    broker_import.revert(ws, out["import_id"])
    assert _written(ws) == []
    assert ytd.ytd_summary(ws, today=TODAY)["actual"]["investment_income"] == 0


def test_turning_it_off_removes_the_rows_and_on_restores_them(ws):
    _commit(ws)
    off = wb.set_enabled(ws, False)
    assert off["enabled"] is False and off["removed"] == 3 and _written(ws) == []
    s = ytd.ytd_summary(ws, today=TODAY)
    assert s["broker_writeback"]["enabled"] is False and s["actual"]["investment_income"] == 0
    wb.sync(ws)   # an import or revert while off writes nothing
    assert _written(ws) == []
    on = wb.set_enabled(ws, True)
    assert on["added"] == 3 and len(_written(ws)) == 3


def test_unmapping_the_account_moves_the_income_out(ws):
    _commit(ws)
    ytd.write_account_setup(ws, [{**SETUP[0], "Mapped Investment Account": ""}, SETUP[1]])
    assert _written(ws) == []
    assert ytd.ytd_summary(ws, today=TODAY)["broker_writeback"]["unmapped"] == [ACCT]


def test_hand_deleted_rows_show_as_out_of_date(ws):
    _commit(ws)
    with active_plan.workspace_store(ws.parent, write=True) as store:
        store.dataset("ytd_transactions").replace_all([CHECKING])
    w = wb.status(ws)
    assert w["up_to_date"] is False and w["rows"] == 0 and w["pending_rows"] == 3
    wb.sync(ws)
    assert wb.status(ws)["up_to_date"] is True


def test_status_does_not_write(ws):
    _commit(ws)
    with active_plan.workspace_store(ws.parent, write=True) as store:
        store.dataset("ytd_transactions").replace_all([CHECKING])
    wb.status(ws)
    ytd.ytd_summary(ws, today=TODAY)
    assert _written(ws) == []


def test_monarch_upload_keeps_the_rows_and_still_drops_its_own_investment_income(ws):
    _commit(ws)
    csv = ("Date,Merchant,Category,Account,Amount\n"
           "2026-09-18,TOTL,Dividends & Capital Gains,Example HSA,201\n"
           "2026-02-01,Grocer,Groceries,Family Checking,-20\n")
    out = ytd.import_transactions(ws, csv, mode="replace", today=TODAY)
    assert out["success"]
    assert len(_written(ws)) == 3
    assert ytd.ytd_summary(ws, today=TODAY)["actual"]["investment_income"] == INCOME   # Monarch's 201 not added again


def test_broker_rows_do_not_move_the_incremental_window(ws):
    with active_plan.workspace_store(ws.parent, write=True) as store:
        store.dataset("ytd_transactions").replace_all([{**CHECKING, "Date": "2026-01-05"}])
    _commit(ws)   # income dated up to 2026-09-30
    out = ytd.import_transactions(ws, "Date,Merchant,Category,Account,Amount\n2026-03-01,Cafe,Coffee,Family Checking,-4\n",
                                  mode="incremental", today=TODAY)
    assert out["added"] == 1


def test_broker_reversal_lowers_income():
    row = {"Category": "Dividends & Capital Gains", "Amount": "-4.50", "Monarch Id": "broker:x#0"}
    assert ytd.classify_investment_transaction(row) == "investment_income"


def test_cash_ledger_does_not_read_the_written_rows_as_monarch(ws):
    _commit(ws)
    with active_plan.workspace_store(ws.parent) as store:
        on = cash_ledger.account_ledger(store, ACCT, [YTD_ACCT])
    wb.set_enabled(ws, False)
    with active_plan.workspace_store(ws.parent) as store:
        off = cash_ledger.account_ledger(store, ACCT, [YTD_ACCT])
    assert on == off


def test_service_turns_it_off_and_on_and_refuses_a_non_boolean(ws):
    from src.server_services import ytd_service

    events = []
    svc = ytd_service.YtdService(ytd_service.YtdServiceContext(
        base_dir=ws.parent, plan_data_path=lambda *a, **k: None, path_roots_from_config=lambda *a, **k: [],
        server_path_allowed=lambda *a, **k: False, audit=lambda name, data: events.append((name, data))))
    svc.input_root = lambda: ws
    _commit(ws)
    assert svc.broker_writeback({"enabled": "no"})[1] == 400
    payload, status = svc.broker_writeback({"enabled": False})
    assert status == 200 and payload["result"]["removed"] == 3 and _written(ws) == []
    assert payload["summary"]["broker_writeback"]["enabled"] is False
    payload, _ = svc.broker_writeback({})
    assert payload["result"]["rows"] == 0                 # an update while off writes nothing
    assert svc.broker_writeback({"enabled": True})[0]["result"]["added"] == 3
    assert [e[0] for e in events] == ["ytd_broker_writeback"] * 3


def test_the_route_reaches_the_service(monkeypatch):
    from src.server import app
    from tests.route_modules import record_service

    record_service(monkeypatch, "_ytd_feature_service", {"broker_writeback": ({"success": True}, 200)})
    assert app.test_client().post("/api/ytd/broker-writeback", json={"enabled": False}).status_code == 200
