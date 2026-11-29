"""Runtime routes: status, summary, schema, the OS credential store and the shutdown hook (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
import os

from .app_core import (
    _audit,
    _require,
    _runtime_config,
    _sqlite_db,
    _workspace_id,
    _workspace_output,
    BASE_DIR,
    encryption_status,
    jsonify,
    request,
)
from .route_helpers import _json_obj
from .route_registry import READ, REFUSED_PROCESS, REFUSED_SECRETS, REMOTE_OK, route, UNGATED
from ..schema_registry import load_schema as _load_schema_registry
from ..secrets_store import set_secret as _set_secret_value
from ..server_services import base_service, build_service, secret_service
from ..version import VERSION

ROUTE_DOMAIN = "runtime"


@route("/api/status", methods=["GET"], remote=REMOTE_OK, writes=READ)
def status():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return jsonify(base_service.status_payload(version=VERSION, cfg=_runtime_config(), base_dir=BASE_DIR, output_dir=_workspace_output(), encryption=encryption_status()))


@route("/api/secrets", methods=["POST"], remote=REFUSED_SECRETS, writes=UNGATED)
def set_secret_route():
    denied = _require("manage_secrets")
    if denied:
        return denied
    payload, status = secret_service.set_secret_payload(
        _json_obj(),
        workspace_id=_workspace_id(),
        db_path=_sqlite_db(),
        set_secret_fn=_set_secret_value,
    )
    if status == 200:
        _audit("secret_set", {"name": payload.get("name")})
    return jsonify(payload), status


@route("/api/summary", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_summary():
    denied = _require("view_dashboard")
    if denied:
        return denied
    payload, status = build_service.read_summary_payload()
    return jsonify(payload), status


@route("/api/schema", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_schema():
    denied = _require("read_config")
    if denied:
        return denied
    return jsonify({"fields": list(_load_schema_registry().values())})


@route("/api/shutdown", methods=["POST"], remote=REFUSED_PROCESS, writes=UNGATED)
def shutdown():
    # System review 4.5: this package only ever ships as LOCAL (see
    # runtime_config.py), so the manage_users permission check this route
    # performed only in SaaS mode could never fire -- removed as dead code.
    func = request.environ.get("werkzeug.server.shutdown")
    if func:
        func()
        return jsonify({"status": "shutting down"})
    import threading
    threading.Timer(0.5, lambda: os._exit(0)).start()
    return jsonify({"status": "shutting down"})
