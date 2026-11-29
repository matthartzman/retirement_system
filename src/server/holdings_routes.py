"""Holdings, liabilities and HSA schedule routes (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from __future__ import annotations

from pathlib import Path

from .app_core import (
    _audit,
    _client_id,
    _current_user,
    _require,
    _runtime_config,
    _sqlite_db,
    _workspace_id,
    BASE_DIR,
    jsonify,
    request,
    send_file,
    WORKSPACE_ROOT,
)
from .route_registry import READ, REMOTE_OK, route, UNGATED
from ..server_services import holdings_service

ROUTE_DOMAIN = "holdings"


@route("/api/holdings", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_holdings():
    denied = _require("read_config")
    if denied:
        return denied
    # base_dir=WORKSPACE_ROOT -- see get_hsa_schedule's comment (same bug class).
    result = holdings_service.read_holdings(base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), db_path=_sqlite_db())
    if result.get("path"):
        return send_file(str(result["path"]), mimetype="text/csv")
    return result.get("content") or holdings_service.EMPTY_HOLDINGS_CSV, 200, {"Content-Type": result.get("content_type") or "text/csv"}


@route("/api/holdings/classes", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_holding_classes():
    """{SYMBOL: {asset_class, subclass}} for the holdings page's grouped view (same classes as the Trends Snapshot)."""
    denied = _require("read_config")
    if denied:
        return denied
    from .. import portfolio_analytics
    classify_symbol = portfolio_analytics.classify_symbol
    master = portfolio_analytics.read_security_master()
    text = holdings_service.read_holdings(base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), db_path=_sqlite_db())
    if text.get("path"):
        csv_text = Path(str(text["path"])).read_text(encoding="utf-8-sig")
    else:
        csv_text = text.get("content") or holdings_service.EMPTY_HOLDINGS_CSV
    import csv as _csv, io as _io
    symbols = {str(r.get("symbol") or "").strip().upper() for r in _csv.DictReader(_io.StringIO(csv_text))}
    out = {}
    for sym in sorted(s for s in symbols if s):
        asset_class, subclass = classify_symbol(sym, master)
        out[sym] = {"asset_class": asset_class, "subclass": subclass, "name": _holding_display_name(sym, master)}
    return jsonify({"success": True, "classes": out})


def _holding_display_name(symbol: str, master: dict) -> str:
    """The fund's name (security master notes, as the Trends Snapshot shows it); cash lots and unknown symbols get a plain label."""
    if symbol.startswith("CASH (T-BILL"):
        return "Treasury bill"
    if symbol.startswith("CASH"):
        return "Cash"
    return str((master.get(symbol) or {}).get("notes") or "").strip()


@route("/api/holdings", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def save_holdings():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    content = request.get_data(as_text=True)
    try:
        result = holdings_service.save_holdings(content=content, base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), user_id=_current_user().user_id, db_path=_sqlite_db(), import_mode=request.args.get("import_mode"))
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("holdings_saved", {"bytes": result.get("bytes", len(content)), "path": result.get("path")})
    payload = {"success": True, "path": result.get("path")}
    if "sale_candidates_added" in result:
        payload["sale_candidates_added"] = result["sale_candidates_added"]
    return jsonify(payload)


@route("/api/holdings/preview", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def preview_holdings_import():
    denied = _require("read_config")
    if denied:
        return denied
    from ..import_preview import preview_holdings_import as _preview_holdings_import
    body = request.get_json(silent=True) or {}
    incoming = body.get("csv_text") or body.get("csv") or body.get("content") or ""
    current = holdings_service.read_holdings(base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), db_path=_sqlite_db())
    current_text = current.get("content") or ""
    if current.get("path"):
        try:
            current_text = Path(str(current["path"])).read_text(encoding="utf-8-sig")
        except Exception:
            current_text = ""
    payload = _preview_holdings_import(current_text, str(incoming), project_root=BASE_DIR, mode=str(body.get("mode") or "replace"))
    return jsonify(payload), 200 if payload.get("success") else 422


@route("/api/liabilities", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_liabilities():
    denied = _require("read_config")
    if denied:
        return denied
    # base_dir=WORKSPACE_ROOT -- see get_hsa_schedule's comment (same bug class).
    result = holdings_service.read_liabilities(base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), db_path=_sqlite_db())
    if result.get("path"):
        return send_file(str(result["path"]), mimetype="text/csv")
    return result.get("content") or holdings_service.EMPTY_LIABILITIES_CSV, 200, {"Content-Type": result.get("content_type") or "text/csv"}


@route("/api/liabilities", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def save_liabilities():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    content = request.get_data(as_text=True)
    try:
        result = holdings_service.save_liabilities(content=content, base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), user_id=_current_user().user_id, db_path=_sqlite_db())
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("liabilities_saved", {"bytes": result.get("bytes", len(content)), "path": result.get("path")})
    return jsonify({"success": True, "path": result.get("path")})


@route("/api/hsa-schedule", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_hsa_schedule():
    denied = _require("read_config")
    if denied:
        return denied
    # base_dir=WORKSPACE_ROOT, NOT BASE_DIR: BASE_DIR (app_core.py) is
    # Path(__file__).resolve().parents[2] -- the real package directory,
    # computed once at import time and NEVER redirected by
    # RETIREMENT_SYSTEM_WORKSPACE_ROOT. This is the exact same bug class
    # documented above in _run_build (search "Found via the Playwright E2E
    # build journey") -- this route was the second, unfixed instance of it:
    # under a redirected workspace, the schedule read/write silently hit the
    # real package's own input/ directory instead of the active workspace,
    # which is both a correctness bug (wrong data on a multi-workspace
    # deployment) and a safety hazard (a redirected/isolated session's writes
    # leaking into the real, unredirected checkout).
    result = holdings_service.read_hsa_schedule(base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), db_path=_sqlite_db())
    if result.get("path"):
        return send_file(str(result["path"]), mimetype="text/csv")
    return result.get("content") or holdings_service.EMPTY_HSA_SCHEDULE_CSV, 200, {"Content-Type": result.get("content_type") or "text/csv"}


@route("/api/hsa-schedule", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def save_hsa_schedule():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    content = request.get_data(as_text=True)
    try:
        # base_dir=WORKSPACE_ROOT -- see get_hsa_schedule's comment above.
        result = holdings_service.save_hsa_schedule(content=content, base_dir=WORKSPACE_ROOT, workspace_id=_workspace_id(), client_id=_client_id(), user_id=_current_user().user_id, db_path=_sqlite_db())
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    _audit("hsa_schedule_saved", {"bytes": result.get("bytes", len(content)), "path": result.get("path")})
    return jsonify({"success": True, "path": result.get("path")})
