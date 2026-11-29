"""Cash and transaction routes: the cash view, year close, cash accounts, the year-end checklist and the transaction
log (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _audit, _require, jsonify, request
from .route_helpers import _ascii_digits, _json_obj, _sales_call, _ytd_input_root
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route

ROUTE_DOMAIN = "cash"


@route("/api/transactions", methods=["GET"], remote=REMOTE_OK, writes=READ)
def transactions_list():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import transactions_view as _tv
    year = request.args.get("year", "")
    if year and not _ascii_digits(year):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    types = [t for t in request.args.get("type", "").split(",") if t]
    return _sales_call(_tv.view, account=request.args.get("account") or None, symbol=request.args.get("symbol") or None,
                       year=int(year) if year else None, types=types,
                       held_only=request.args.get("held", "") in ("1", "true"))


@route("/api/cash", methods=["GET"], remote=REMOTE_OK, writes=READ)
def cash_accounts_view():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import cash_view as _cv
    year = request.args.get("year", "")
    if year and not _ascii_digits(year):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_cv.view, account=request.args.get("account") or None, year=int(year) if year else None)


@route("/api/cash/year-close", methods=["GET"], remote=REMOTE_OK, writes=READ)
def cash_year_close_status():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import cash_year_close as _cyc
    year = request.args.get("year", "")
    if not _ascii_digits(year):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_cyc.service, int(year))


@route("/api/cash/year-close", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def cash_year_close_action():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import cash_year_close as _cyc
    body = _json_obj()
    year, action = body.get("year"), body.get("action")
    if not isinstance(year, int) or isinstance(year, bool) or action not in ("close", "reopen"):
        return jsonify({"success": False, "error": "year (number) and action (close or reopen) are required"}), 400
    try:
        out = _cyc.service(_ytd_input_root(), year, action, note=str(body.get("note") or ""), straddles_seen=bool(body.get("straddles_seen")))
    except _cyc.CloseError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("cash_year_closed" if action == "close" else "cash_year_reopened", {"year": year})
    return jsonify({"success": True, **out})


@route("/api/cash/rollover-mark", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def cash_rollover_mark():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import cash_rollover_marks as _crm
    body = _json_obj()
    account, date, amount = body.get("account"), body.get("date"), body.get("amount")
    if not isinstance(account, str) or not account or not isinstance(date, str) or not date             or isinstance(amount, bool) or not isinstance(amount, (int, float)):
        return jsonify({"success": False, "error": "account, date and amount are required"}), 400
    marked = bool(body.get("marked", True))
    try:
        out = _crm.service(_ytd_input_root(), account, date, amount, marked)
    except _crm.MarkError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("cash_rollover_marked" if marked else "cash_rollover_unmarked", {"account": account, "date": date})
    return jsonify({"success": True, **out})


@route("/api/cash/verify-account", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def cash_verify_account():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import cash_verified_accounts as _cva
    body = _json_obj()
    account = body.get("account")
    if not isinstance(account, str) or not account:
        return jsonify({"success": False, "error": "account is required"}), 400
    verified = bool(body.get("verified", True))
    try:
        out = _cva.service(_ytd_input_root(), account, verified)
    except _cva.VerifyError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("cash_account_verified" if verified else "cash_account_unverified", {"account": account})
    return jsonify({"success": True, **out})


@route("/api/year-end", methods=["GET"], remote=REMOTE_OK, writes=READ)
def year_end_checklist():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import year_end as _ye
    year = request.args.get("year", "")
    if year and not _ascii_digits(year):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_ye.service, int(year) if year else None)


@route("/api/year-end/confirm", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def year_end_confirm():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import year_end as _ye
    body = _json_obj()
    year, step = body.get("year"), body.get("step")
    if not isinstance(year, int) or isinstance(year, bool) or step not in _ye.CONFIRMABLE:
        return jsonify({"success": False, "error": "year (number) and a confirmable step are required"}), 400
    out = _ye.service(_ytd_input_root(), year, confirm=(step, bool(body.get("confirmed", True))))
    _audit("year_end_step_confirmed" if body.get("confirmed", True) else "year_end_step_unconfirmed", {"year": year, "step": step})
    return jsonify({"success": True, **out})


def _log_body() -> dict:
    return _json_obj()


def _log_fields(b: dict) -> dict:
    keys = ("txn_date", "settle_date", "account", "type", "symbol", "shares", "price", "amount", "fees", "lot_type", "note")
    return {k: b[k] for k in keys if k in b and b[k] not in (None, "")}


def _log_alloc(b: dict):
    alloc = b.get("allocation")
    return {int(k): float(v) for k, v in alloc.items()} if isinstance(alloc, dict) and alloc else None


def _log_write(fn, event: str, *args, **kwargs):
    denied = _require("write_config")
    if denied:
        return denied
    from .. import transactions as _t
    try:
        response = _sales_call(lambda root: {"result": fn(_t, root, *args, **kwargs)})
    except LookupError as exc:
        return jsonify({"success": False, "error": str(exc)}), 404
    except (ValueError, TypeError) as exc:
        return jsonify({"success": False, "error": f"bad request: {exc}"}), 400
    if response[1] == 200:
        _audit(event, {"args": [a for a in args if isinstance(a, (int, str))]})
    return response


@route("/api/transactions/log", methods=["GET"], remote=REMOTE_OK, writes=READ)
def transactions_log():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import transactions as _t
    year = request.args.get("year", "")
    if year and not _ascii_digits(year):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_t.log_view, account=request.args.get("account") or None, symbol=request.args.get("symbol") or None,
                       year=int(year) if year else None)


@route("/api/transactions/accounts", methods=["GET"], remote=REMOTE_OK, writes=READ)
def transactions_accounts():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import transactions as _t
    return _sales_call(_t.managed_view)


@route("/api/transactions/accounts/<account>/managed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_set_managed(account: str):
    on = _log_body().get("managed")
    if not isinstance(on, bool):
        return jsonify({"success": False, "error": "managed must be true or false"}), 400
    return _log_write(lambda t, root, *_: t.set_managed(root, account, on), "transaction_account_managed", account)


@route("/api/transactions/bank-cleanup", methods=["GET"], remote=REMOTE_OK, writes=READ)
def transactions_bank_cleanup_preview():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import transactions as _t
    return _sales_call(_t.bank_account_cleanup_preview)


@route("/api/transactions/bank-cleanup", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_bank_cleanup_apply():
    accounts = _log_body().get("accounts")
    if not isinstance(accounts, list) or not accounts:
        return jsonify({"success": False, "error": "name the accounts to clean up"}), 400
    return _log_write(lambda t, root: t.bank_account_cleanup_apply(root, [str(a) for a in accounts]), "bank_accounts_cleaned_up")


@route("/api/transactions/backfill", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_backfill():
    return _log_write(lambda t, root: t.start_log(root), "transactions_backfilled")


@route("/api/transactions", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_add():
    b = _log_body()
    return _log_write(lambda t, root: {"txn_id": t.add(root, allocation=_log_alloc(b), **_log_fields(b))}, "transaction_added")


@route("/api/transactions/<int:txn_id>/revise", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_revise(txn_id: int):
    b = _log_body()
    return _log_write(lambda t, root: {"txn_id": t.revise(root, txn_id, allocation=_log_alloc(b), **_log_fields(b))},
                      "transaction_revised")


@route("/api/transactions/<int:txn_id>/void", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_void(txn_id: int):
    return _log_write(lambda t, root: t.void(root, txn_id) or {}, "transaction_voided")


@route("/api/transactions/transfer", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def transactions_transfer():
    b = _log_body()
    return _log_write(lambda t, root: t.transfer(root, from_account=str(b.get("from_account") or ""), to_account=str(b.get("to_account") or ""),
                                                  symbol=str(b.get("symbol") or ""), allocation=_log_alloc(b) or {},
                                                  txn_date=str(b.get("txn_date") or ""), note=str(b.get("note") or "")),
                      "transaction_transferred")


# ---- Checking & Savings accounts (src/cash_accounts.py) ----

def _cash_accounts_call(fn, *args, **kwargs):
    from .. import cash_accounts as _ca
    try:
        return jsonify({"success": True, **fn(_ytd_input_root(), *args, **kwargs)}), 200
    except (_ca.CashAccountError, _ca.reconcile.ReconcileError, _ca.active_plan.StoreError) as exc:
        return jsonify({"success": False, "error": str(exc)}), 400


@route("/api/cash-accounts", methods=["GET"], remote=REMOTE_OK, writes=READ)
def cash_accounts_list():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import cash_accounts as _ca
    return _cash_accounts_call(_ca.list_accounts)


@route("/api/cash-accounts", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def cash_accounts_add():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import cash_accounts as _ca
    b = _json_obj()
    response = _cash_accounts_call(_ca.add_account, str(b.get("name") or ""), b.get("balance", 0),
                                   str(b.get("as_of") or "") or None, str(b.get("import_account_key") or "") or None)
    if response[1] == 200:
        _audit("cash_account_added", {"name": response[0].get_json().get("name")})
    return response


@route("/api/cash-accounts/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def cash_accounts_delete():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import cash_accounts as _ca
    account = str((_json_obj()).get("account") or "")
    response = _cash_accounts_call(_ca.delete_account, account)
    if response[1] == 200:
        _audit("cash_account_deleted", {"account": account})
    return response
