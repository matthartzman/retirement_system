# System review 4.9: explicit name list instead of `from .app_core import *`
# (app_core.py's __all__ is dynamically every module-level name, so the star
# import re-exported its entire namespace). Determined via AST analysis of
# every Name this module actually loads that isn't locally defined or
# otherwise imported.
from .app_core import (
    BASE_DIR,
    Path,
    UI_NAMES,
    WORKSPACE_ROOT,
    _authorized_and_identity,
    _csrf_token_for_current_request,
    _current_user,
    _require,
    _runtime_config,
    _workspace_output,
    app,
    jsonify,
    redirect,
    request,
    send_file,
    send_from_directory,
)
from .. import remote_mode
from ..version import VERSION
from ..server_services import base_service
from .route_registry import READ, REFUSED_GATEWAY, REMOTE_OK, UNGATED, route

ROUTE_DOMAIN = "app_shell"

# RELEASE_GATE_EXPECTED_VERSION_LITERAL: "version": "9"


def _safe_next_path(raw: object) -> str:
    return base_service.safe_next_path(raw)


def _package_instance_payload() -> dict:
    return base_service.package_instance_payload(BASE_DIR, VERSION)


@route("/api/ping", methods=["GET", "OPTIONS"], remote=REMOTE_OK, writes=READ)
def ping():
    payload = base_service.ping_payload(version=VERSION, app_mode=_runtime_config().app_mode, base_dir=BASE_DIR)
    if remote_mode.enabled():  # Remote mode item 5: the install path is not a remote user's business
        payload.pop("package_root", None)
        payload["remote_mode"] = True
    return jsonify(payload)


@route("/login", remote=REFUSED_GATEWAY, writes=READ)
def login_page():
    return redirect("/", code=302)


@route("/api/auth/session", methods=["GET"], remote=REFUSED_GATEWAY, writes=READ)
def auth_session():
    ok, identity = _authorized_and_identity()
    return jsonify(base_service.auth_session_payload(ok=ok, identity=identity, cfg=_runtime_config(), csrf_token=_csrf_token_for_current_request() if ok else ""))


@route("/api/auth/login", methods=["POST"], remote=REFUSED_GATEWAY, writes=UNGATED)
def auth_login():
    return jsonify(base_service.login_payload(_csrf_token_for_current_request()))


@route("/api/auth/logout", methods=["POST", "GET"], remote=REFUSED_GATEWAY, writes=UNGATED)
def auth_logout():
    return jsonify(base_service.logout_payload())


@route("/", remote=REMOTE_OK, writes=READ)
def index():
    denied = _require("view_dashboard")
    if denied:
        return denied
    frontend = BASE_DIR / "frontend" / "index.html"
    if frontend.exists():
        return redirect("/frontend/index.html", code=302)
    out = _workspace_output()
    for name in UI_NAMES:
        p = out / name
        if p.exists():
            return send_file(str(p))
    # The package's own output/ is the install's shared folder: never served in remote mode.
    for name in ([] if remote_mode.enabled() else UI_NAMES):
        p = BASE_DIR / "output" / name
        if p.exists():
            return send_file(str(p))
    return "<h3>Dashboard has not been generated. Run a build first.</h3>", 404


@route("/frontend", remote=REMOTE_OK, writes=READ)
def frontend_index():
    denied = _require("view_dashboard")
    if denied:
        return denied
    p = BASE_DIR / "frontend" / "index.html"
    if p.exists():
        return redirect("/frontend/index.html", code=302)
    return index()


@route("/frontend/<path:filename>", remote=REMOTE_OK, writes=READ)
def frontend_file(filename):
    denied = _require("view_dashboard")
    if denied:
        return denied
    safe = Path(filename)
    if safe.is_absolute() or ".." in safe.parts:
        return jsonify({"success": False, "error": "Invalid frontend path"}), 400
    p = BASE_DIR / "frontend" / safe
    allowed = {".html", ".css", ".js", ".png", ".svg", ".ico"}
    if p.exists() and p.suffix.lower() in allowed:
        resp = send_from_directory(str(BASE_DIR / "frontend"), filename)
        resp.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
        resp.headers["Pragma"] = "no-cache"
        resp.headers["Expires"] = "0"
        return resp
    return jsonify({"success": False, "error": "Frontend asset not found"}), 404


@route("/api/prefs", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_prefs():
    # Prefs are writable per-user data (like input/, output/, local_state/),
    # not package assets -- must live under WORKSPACE_ROOT, not BASE_DIR.
    # Reading from BASE_DIR made the E2E suite's isolated workspace fall
    # through to the real repo's data/prefs.json (checked in with
    # rpAutoLoad: true for normal desktop use), so every E2E page load
    # kicked off an unwanted auto-load racing the test's own explicit one.
    return jsonify(base_service.read_prefs(WORKSPACE_ROOT))


@route("/api/prefs", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def save_prefs():
    payload, status = base_service.save_prefs(WORKSPACE_ROOT, request.get_json(silent=True) or {})
    return jsonify(payload), status


@route("/api/runtime", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_runtime():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return jsonify(base_service.runtime_payload(version=VERSION, cfg=_runtime_config(), user=_current_user(), output_dir=_workspace_output()))


@route("/api/contracts", methods=["GET"], remote=REMOTE_OK, writes=READ)
def api_contracts():
    """Return the lightweight typed API contract registry."""
    denied = _require("view_dashboard")
    if denied:
        return denied
    from ..api_contracts import contract_summary
    from src.server.route_manifest import route_manifest
    return jsonify({
        "success": True,
        "schema": "api_contract_registry_v1",
        "contracts": contract_summary(),
        "route_manifest": route_manifest(),
    })


@route("/api/glossary", methods=["GET"], remote=REMOTE_OK, writes=READ)
def api_glossary():
    """Return the canonical financial/planning-term glossary (system review
    2026-07-21, D3) -- the same source the workbook's Glossary sheet renders
    from, so the app's help panels and the printed plan can no longer drift
    out of reconciliation with each other."""
    denied = _require("view_dashboard")
    if denied:
        return denied
    from ..glossary import build_glossary
    return jsonify({
        "success": True,
        "schema": "glossary_v1",
        "terms": build_glossary(),
    })
