"""Sales ledger routes: sales, wash sales, candidates, 1099-B and broker imports, history and investment income
(R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _audit, _require, jsonify, make_response, request
from . import request_limits as _limits
from .route_helpers import _ascii_digits, _json_obj, _sales_call, _ytd_input_root
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route

ROUTE_DOMAIN = "sales"


@route("/api/sales", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_list():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_service as _sales
    try:
        year = int(request.args["year"]) if request.args.get("year") else None
    except ValueError:
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_sales.list_sales, year=year, include_voided=request.args.get("include_voided") == "1")


@route("/api/sales/summary", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_summary_route():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_service as _sales
    try:
        year = int(request.args["year"]) if request.args.get("year") else None
    except ValueError:
        return jsonify({"success": False, "error": "year must be a number"}), 400
    taxable_only = request.args.get("taxable_only", "1") != "0"
    return _sales_call(lambda root: {"summary": _sales.sales_summary(root, year, taxable_only=taxable_only)})


@route("/api/sales/holding-period-check", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_holding_period_check():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_service as _sales
    if not _ascii_digits(request.args.get("year", "")):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(lambda root: {"check": _sales.holding_period_check(root, int(request.args["year"]))})


@route("/api/sales/years", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_years_route():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_service as _sales
    return _sales_call(lambda root: {"years": _sales.sales_years(root), "taxable_accounts": _sales.taxable_accounts(root),
                                         "account_classes": _sales.account_classes(root)})


@route("/api/sales/open-lots", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_open_lots():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_service as _sales
    a = request.args
    return _sales_call(_sales.open_lots, a.get("account", ""), a.get("symbol", ""), a.get("as_of") or None)


@route("/api/sales/batch", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_batch():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_service as _sales
    rows = (_json_obj()).get("rows")
    if not isinstance(rows, list) or not rows:
        return jsonify({"success": False, "error": "add at least one sale"}), 400
    return _sales_call(_sales.add_sales, rows)


@route("/api/sales", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_add():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_service as _sales
    body = _json_obj()
    response = _sales_call(lambda root: {"sale": _sales.add_sale(root, body)})
    if response[1] == 200:
        _audit("sale_recorded", {"symbol": str(body.get("symbol") or "").upper()})
    return response


@route("/api/sales/<int:sale_id>/void", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_void(sale_id: int):
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_service as _sales
    return _sales_call(_sales.void_sale, sale_id)


@route("/api/sales/<int:sale_id>/unvoid", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_unvoid(sale_id: int):
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_service as _sales
    return _sales_call(_sales.unvoid_sale, sale_id)


# ---- Tax-year panel (step 3a.3; logic in src/sales_tax_year.py): netting, carryforward entry, wash-flag refresh ----

@route("/api/sales/tax-year", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_tax_year_summary():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    try:
        year = int(request.args["year"])
    except (KeyError, ValueError):
        return jsonify({"success": False, "error": "year is required and must be a number"}), 400
    return _sales_call(_tax_year.tax_year_summary, year)


@route("/api/sales/carryforward", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_carryforward():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    body = _json_obj()
    response = _sales_call(lambda root: _tax_year.set_carryforward(
        root, body.get("year"), short=body.get("carryforward_short"), long=body.get("carryforward_long")))
    if response[1] == 200:
        _audit("sales_carryforward_set", {"year": body.get("year")})
    return response


@route("/api/sales/wash/refresh", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_wash_refresh():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    return _sales_call(_tax_year.refresh_wash_flags)


@route("/api/sales/wash", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_wash_cards():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    if not _ascii_digits(request.args.get("year", "")):
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_tax_year.wash_cards, int(request.args["year"]))


@route("/api/sales/wash/open-windows", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_wash_open_windows():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    return _sales_call(_tax_year.wash_open_windows)


@route("/api/sales/wash/review", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_wash_review():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    b = _json_obj()
    return _sales_call(_tax_year.set_wash_review, str(b.get("sale_key") or ""), str(b.get("outcome") or ""), reason=b.get("reason"),
                       broker_amount=b.get("broker_amount"))


@route("/api/sales/wash/review/clear", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_wash_review_clear():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_tax_year as _tax_year
    return _sales_call(_tax_year.clear_wash_review, str((_json_obj()).get("sale_key") or ""))


# ---- Sale queue: confirm against specific lots, undo, dismiss (step 2.2; logic in src/sales_confirm.py) ----

def _confirm_call(permission: str, fn_name: str, candidate_id: int, *args, **kwargs):
    denied = _require(permission)
    if denied:
        return denied
    from .. import sales_confirm as _confirm
    return _sales_call(lambda root: getattr(_confirm, fn_name)(root, candidate_id, *args, **kwargs))


@route("/api/sales/candidates", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_candidates():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_confirm as _confirm
    return _sales_call(_confirm.list_candidates, state=request.args.get("state") or None)


@route("/api/sales/candidates/<int:candidate_id>/panel", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_candidate_panel(candidate_id: int):
    try:
        shares = _limits.finite_float(request.args["shares"]) if request.args.get("shares") else None
    except ValueError:
        return jsonify({"success": False, "error": "shares must be a number"}), 400
    return _confirm_call("view_dashboard", "panel", candidate_id, symbol=request.args.get("symbol") or None, shares=shares)


@route("/api/sales/candidates/<int:candidate_id>/confirm", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_candidate_confirm(candidate_id: int):
    b = _json_obj()
    try:
        kw = {"allocation": dict(b.get("allocation") or {}), "tax_class": str(b.get("tax_class") or ""),
              "trade_date": str(b.get("trade_date") or ""), "symbol": b.get("symbol") or None}
        for name in ("fees", "proceeds", "shares"):
            if b.get(name) not in (None, ""):
                kw[name] = _limits.finite_float(b[name])
        kw["allocation"] = {str(k): _limits.finite_float(v) for k, v in kw["allocation"].items()}
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "allocation, fees, proceeds and shares must be numbers"}), 400
    response = _confirm_call("write_config", "confirm", candidate_id, **kw)
    if response[1] == 200:
        _audit("sale_confirmed", {"candidate_id": candidate_id})
    return response


@route("/api/sales/candidates/<int:candidate_id>/undo", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_candidate_undo(candidate_id: int):
    response = _confirm_call("write_config", "undo", candidate_id)
    if response[1] == 200:
        _audit("sale_confirm_undone", {"candidate_id": candidate_id})
    return response


@route("/api/sales/candidates/<int:candidate_id>/dismiss", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_candidate_dismiss(candidate_id: int):
    return _confirm_call("write_config", "dismiss", candidate_id, reason=str((_json_obj()).get("reason") or ""))


@route("/api/sales/candidates/<int:candidate_id>/restore", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_candidate_restore(candidate_id: int):
    return _confirm_call("write_config", "restore", candidate_id)


# ---- Bulk review of the queue: many sales, per-item results (logic in src/sales_confirm_bulk.py) ----

def _bulk_call(permission: str, fn_name: str, key: str, event: str | None = None, **extra):
    denied = _require(permission)
    if denied:
        return denied
    from .. import sales_confirm_bulk as _bulk
    body = _json_obj()
    response = _sales_call(lambda root: getattr(_bulk, fn_name)(root, body.get(key), **{k: body.get(k) for k in extra}))
    if event and response[1] == 200:
        _audit(event, {"count": len(body.get(key) or [])})
    return response


@route("/api/sales/candidates/bulk/review", methods=["POST"], remote=REMOTE_OK, writes=READ)
def sales_bulk_review():
    return _bulk_call("view_dashboard", "review", "candidate_ids")


@route("/api/sales/candidates/bulk/validate", methods=["POST"], remote=REMOTE_OK, writes=READ)
def sales_bulk_validate():
    return _bulk_call("view_dashboard", "validate", "items")


@route("/api/sales/candidates/bulk/confirm", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_bulk_confirm():
    return _bulk_call("write_config", "confirm", "items", "sales_bulk_confirmed")


@route("/api/sales/candidates/bulk/undo", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_bulk_undo():
    return _bulk_call("write_config", "undo", "candidate_ids", "sales_bulk_confirm_undone")


@route("/api/sales/candidates/bulk/dismiss", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_bulk_dismiss():
    return _bulk_call("write_config", "dismiss", "candidate_ids", "sales_bulk_dismissed", reason="")


@route("/api/sales/candidates/bulk/restore", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_bulk_restore():
    return _bulk_call("write_config", "restore", "candidate_ids")


# ---- Broker 1099-B import: preview with difference report, then apply (step 5.2; logic in src/sales_1099b.py) ----

def _statement_args(b: dict):
    """(kwargs for sales_1099b, error response). The statement is text (``content``) or a PDF as ``pdf_base64``."""
    import base64
    import binascii
    kw = {"broker": str(b.get("broker") or ""), "account": str(b.get("account") or "")}
    if b.get("tax_year") not in (None, ""):
        try:
            kw["tax_year"] = int(b["tax_year"])
        except (TypeError, ValueError):
            return None, (jsonify({"success": False, "error": "tax_year must be a number"}), 400)
    if _limits.too_large(b.get("pdf_base64"), _limits.MAX_PDF_B64) or _limits.too_large(b.get("content"), _limits.MAX_STATEMENT_TEXT):
        return None, (jsonify({"success": False, "error": "the statement is too large"}), 413)
    if b.get("pdf_base64"):
        try:
            kw["pdf_bytes"] = base64.b64decode(str(b["pdf_base64"]), validate=True)
        except (binascii.Error, ValueError):
            return None, (jsonify({"success": False, "error": "pdf_base64 is not valid base64"}), 400)
        if (problem := _limits.pdf_problem(kw["pdf_bytes"])):  # PR-11: page limit before the parser sees it
            return None, (jsonify({"success": False, "error": problem[1]}), problem[0])
    elif b.get("content"):
        kw["text"] = str(b["content"])
    else:
        return None, (jsonify({"success": False, "error": "send the statement as content (text) or pdf_base64"}), 400)
    return kw, None


@route("/api/sales/1099b/preview", methods=["POST"], remote=REMOTE_OK, writes=READ)
def sales_1099b_preview():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_1099b as _s1099b
    kw, err = _statement_args(_json_obj())
    return err or _sales_call(lambda root: _s1099b.preview(root, **kw))


@route("/api/sales/1099b/wash", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_1099b_wash():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import sales_1099b as _s1099b
    try:
        year = int(request.args.get("year", ""))
    except ValueError:
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_s1099b.wash_adjustments, year)


@route("/api/sales/1099b/apply", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_1099b_apply():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_1099b as _s1099b
    b = _json_obj()
    kw, err = _statement_args(b)
    if err:
        return err
    response = _sales_call(lambda root: _s1099b.apply(root, replace=bool(b.get("replace")), **kw))
    if response[1] == 200:
        _audit("sales_1099b_applied", {k: v for k, v in response[0].get_json().items() if k in ("statement_id", "corrected", "added", "superseded")})
    return response


@route("/api/sales/<int:sale_id>/replace", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_replace(sale_id: int):
    denied = _require("write_config")
    if denied:
        return denied
    from .. import sales_service as _sales
    b = _json_obj()
    row = {k: v for k, v in b.items() if v not in (None, "")}
    for name in ("shares", "proceeds", "fees", "basis"):
        if name in row:
            try:
                row[name] = _limits.finite_float(row[name])
            except (TypeError, ValueError):
                return jsonify({"success": False, "error": f"{name} must be a number"}), 400
    response = _sales_call(lambda root: {"sale": _sales.replace_sale(root, sale_id, row)})
    if response[1] == 200:
        _audit("sale_edited", {"sale_id": sale_id})
    return response


@route("/api/sales/<int:sale_id>/requeue", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_requeue(sale_id: int):
    response = _confirm_call("write_config", "requeue_sale", sale_id)
    if response[1] == 200:
        _audit("sale_requeued", {"sale_id": sale_id})
    return response


# ---- Investment income by type for the taxable accounts (src/investment_income.py) ----

def _income_year():
    try:
        return int(request.args["year"]), None
    except (KeyError, ValueError):
        return None, (jsonify({"success": False, "error": "year (number) is required"}), 400)


@route("/api/investment-income", methods=["GET"], remote=REMOTE_OK, writes=READ)
def investment_income_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import investment_income as _ii
    year, bad = _income_year()
    return bad or _sales_call(_ii.build, year)


@route("/api/investment-income.csv", methods=["GET"], remote=REMOTE_OK, writes=READ)
def investment_income_csv():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import investment_income as _ii
    year, bad = _income_year()
    if bad:
        return bad
    body = _ii.to_csv(_ii.build(_ytd_input_root(), year))
    return make_response(body, 200, {"Content-Type": "text/csv; charset=utf-8",
                                     "Content-Disposition": f"attachment; filename=investment_income_{year}.csv"})


@route("/api/investment-income/symbol-type", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def investment_income_symbol_type():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import investment_income as _ii
    b = _json_obj()
    return _sales_call(_ii.set_symbol_type, str(b.get("symbol") or ""), str(b.get("type") or "") or None)


# ---- Sales a history-only broker import left out (src/history_sales.py) ----

@route("/api/sales/history", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_history_list():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import history_sales as _hs
    try:
        year = int(request.args["year"]) if request.args.get("year") else None
    except ValueError:
        return jsonify({"success": False, "error": "year must be a number"}), 400
    return _sales_call(_hs.list_unrecorded, year=year, include_hidden=request.args.get("include_hidden") == "1")


@route("/api/sales/history/record", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_history_record():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import history_sales as _hs
    b = _json_obj()
    response = _sales_call(lambda root: _hs.record(root, str(b.get("key") or ""), tax_class=str(b.get("tax_class") or "") or None))
    if response[1] == 200:
        _audit("history_sale_recorded", {})
    return response


@route("/api/sales/history/dismiss", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_history_dismiss():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import history_sales as _hs
    b = _json_obj()
    return _sales_call(lambda root: _hs.dismiss(root, str(b.get("key") or "")))


@route("/api/sales/history/undismiss", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_history_undismiss():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import history_sales as _hs
    b = _json_obj()
    return _sales_call(lambda root: _hs.undismiss(root, str(b.get("key") or "")))


# ---- Broker activity bulk import (src/broker_import.py) ----

def _broker_args(b: dict) -> dict:
    if _limits.too_large(b.get("content"), _limits.MAX_STATEMENT_TEXT):
        from .. import sales_service as _sales
        raise _sales.ValidationError("the statement is too large")
    accounts = b.get("accounts")
    return {"broker": str(b.get("broker") or ""), "text": str(b.get("content") or ""),
            "file_name": str(b.get("file_name") or "") or None,
            "accounts": {str(k): str(v) for k, v in accounts.items()} if isinstance(accounts, dict) else None,
            "history_only": [str(a) for a in b.get("history_only") or []]}


@route("/api/sales/broker/preview", methods=["POST"], remote=REMOTE_OK, writes=READ)
def sales_broker_preview():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import broker_import as _bi
    b = _json_obj()
    return _sales_call(lambda root: _bi.preview(root, account=str(b.get("account") or "") or None,
                                                method=str(b.get("method") or "fifo"), **_broker_args(b)))


@route("/api/sales/broker/commit", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_broker_commit():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import broker_import as _bi
    b = _json_obj()
    response = _sales_call(lambda root: _bi.commit(root, account=str(b.get("account") or ""),
                                                   confirm_method=str(b.get("confirm_method") or "") or None, **_broker_args(b)))
    if response[1] == 200:
        _audit("sales_broker_imported", {k: v for k, v in response[0].get_json().items()
                                         if k in ("import_id", "import_ids", "account", "rows_new", "lots_added")})
    return response


@route("/api/sales/broker/imports", methods=["GET"], remote=REMOTE_OK, writes=READ)
def sales_broker_imports():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import broker_import as _bi
    return _sales_call(_bi.list_imports, account=request.args.get("account") or None)


@route("/api/sales/broker/imports/<int:import_id>/revert", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def sales_broker_revert(import_id: int):
    denied = _require("write_config")
    if denied:
        return denied
    from .. import broker_import as _bi
    response = _sales_call(_bi.revert, import_id)
    if response[1] == 200:
        _audit("sales_broker_reverted", {"import_id": import_id})
    return response
