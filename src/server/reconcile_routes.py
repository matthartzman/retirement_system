"""Reconciliation routes (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _audit, _require, jsonify, request
from . import request_limits as _limits
from .route_helpers import _json_obj, _ytd_input_root
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route

ROUTE_DOMAIN = "reconcile"


# ---- Account reconciliation (app vs Monarch) ----
# Logic lives in src/reconcile.py; every write is logged and undoable (reconcile_log).

def _reconcile_call(fn, *args, **kwargs):
    from .. import reconcile as _reconcile
    try:
        return jsonify({"success": True, **fn(_ytd_input_root(), *args, **kwargs)}), 200
    except _reconcile.ReconcileError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400


@route("/api/reconcile", methods=["GET"], remote=REMOTE_OK, writes=READ)
def reconcile_rows():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    try:
        tolerance = _limits.finite_float(request.args.get("tolerance") or _reconcile.DEFAULT_TOLERANCE)
    except ValueError:
        return jsonify({"success": False, "error": "tolerance must be a number"}), 400
    return _reconcile_call(_reconcile.build_rows, request.args.get("as_of") or None, tolerance=tolerance)


@route("/api/reconcile/map", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_map():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    body = _json_obj()
    response = _reconcile_call(_reconcile.set_mapping, str(body.get("account_key") or ""), body.get("target") or None)
    if response[1] == 200:
        _audit("reconcile_mapped", {"account_key": str(body.get("account_key") or ""), "target": str(body.get("target") or "")})
    return response


@route("/api/reconcile/policy", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_policy():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    body = _json_obj()
    response = _reconcile_call(_reconcile.set_policy, str(body.get("account_key") or ""), str(body.get("policy") or ""))
    if response[1] == 200:
        _audit("reconcile_policy", {"account_key": str(body.get("account_key") or ""), "policy": str(body.get("policy") or "")})
    return response


@route("/api/reconcile/undo-auto", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_undo_auto():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    response = _reconcile_call(_reconcile.undo_auto)
    if response[1] == 200:
        _audit("reconcile_undo_auto", {"undone": len(response[0].get_json().get("undone", []))})
    return response


@route("/api/reconcile/purge-future", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_purge_future():
    """Remove stored balance rows dated after tomorrow. ``{"apply": false}`` previews; ``true`` deletes."""
    denied = _require("write_config")
    if denied:
        return denied
    from .. import monarch_balances_import as _mbi
    apply = bool(_json_obj().get("apply"))
    result = _mbi.purge_future_rows(_ytd_input_root().parent, apply=apply)
    if result["applied"]:
        _audit("reconcile_purge_future", {"rows": result["rows"], "dates": result["dates"][:5]})
    return jsonify({"success": True, **result}), 200


@route("/api/reconcile/seed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_seed():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    text = (_json_obj()).get("csv_text")
    if not isinstance(text, str) or not text.strip():
        return jsonify({"success": False, "error": "csv_text is required"}), 400
    response = _reconcile_call(_reconcile.seed_from_csv, text)
    if response[1] == 200:
        _audit("reconcile_seeded", {"saved": len(response[0].get_json()["seed"]["saved"])})
    return response


@route("/api/reconcile/preview", methods=["POST"], remote=REMOTE_OK, writes=READ)
def reconcile_preview():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    body = _json_obj()
    items = body.get("items") if isinstance(body.get("items"), list) else []
    return _reconcile_call(_reconcile.preview, items, body.get("as_of") or None)


@route("/api/reconcile/apply", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_apply():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    body = _json_obj()
    items = body.get("items") if isinstance(body.get("items"), list) else []
    response = _reconcile_call(_reconcile.apply, items, body.get("as_of") or None)
    if response[1] == 200:
        _audit("reconcile_applied", {"changes": len(response[0].get_json().get("applied", []))})
    return response


@route("/api/reconcile/undo", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def reconcile_undo():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    body = _json_obj()
    try:
        change_id = int(body.get("change_id"))
    except (TypeError, ValueError):
        return jsonify({"success": False, "error": "change_id must be a number"}), 400
    response = _reconcile_call(_reconcile.undo, change_id)
    if response[1] == 200:
        _audit("reconcile_undone", {"change_id": change_id})
    return response


@route("/api/reconcile/log", methods=["GET"], remote=REMOTE_OK, writes=READ)
def reconcile_log():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import reconcile as _reconcile
    return _reconcile_call(lambda input_dir: {"log": _reconcile.change_log(input_dir)})
