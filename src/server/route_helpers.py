"""Helpers shared by the planner route modules (split out of ``plan_routes.py``, R1128-ARC-02).

The JSON-body reader and its 400 handler, the server-path guards, the YTD/sales feature-service accessors and the
plan-switch hook. No routes are registered here.
"""
from .app_core import (
    _all_account_ids_from_holdings,
    _audit,
    _edit_active_plan,
    _ensure_user_ui_plan_data_rows,
    _normalize_large_discretionary_type,
    _plan_data_path,
    _pre_tax_account_options_from_holdings,
    _read_active_plan,
    _runtime_config,
    _sqlite_db,
    _workspace_output,
    app,
    BASE_DIR,
    jsonify,
    Path,
    re,
    request,
    TRAVEL_EXTRA_TYPES,
    WORKSPACE_ROOT,
)
from .. import remote_mode
from ..active_plan import active_plan_path
from ..server_services import plan_file_service, strategy_asset_service, ytd_service


def _strategy_asset_feature_service() -> strategy_asset_service.StrategyAssetService:
    return strategy_asset_service.StrategyAssetService(
        strategy_asset_service.StrategyAssetServiceContext(
            base_dir=BASE_DIR,
            edit_plan=_edit_active_plan,
            read_plan=_read_active_plan,
            normalize_large_discretionary_type=_normalize_large_discretionary_type,
            pre_tax_account_options_from_holdings=_pre_tax_account_options_from_holdings,
            all_account_ids_from_holdings=_all_account_ids_from_holdings,
            audit=_audit,
            travel_extra_types=TRAVEL_EXTRA_TYPES,
        )
    )

def _service_json(result):
    payload, status_code = result
    return jsonify(payload), status_code


def _path_roots_from_config():
    cfg = _runtime_config()
    raw = str(getattr(cfg, "local_plan_data_roots", "") or "")
    roots = []
    for part in re.split(r"[;|]", raw):
        part = part.strip()
        if not part:
            continue
        p = Path(part).expanduser()
        if not p.is_absolute():
            p = (BASE_DIR / p)
        try:
            roots.append(p.resolve())
        except Exception:
            pass
    return roots


def _server_path_requires_allowlist():
    # System review 4.5: this package only ever ships as LOCAL (see
    # runtime_config.py), so the `app_mode != "LOCAL"` disjunct here could
    # never be true -- removed as dead code. The host check remains fully
    # live: a locally-run server whose dashboard_host is configured to
    # something other than loopback (e.g. exposed on a home LAN) still
    # requires the allowlist below.
    if remote_mode.enabled():  # remote mode: a loopback worker is not the owner's own desktop
        return True
    cfg = _runtime_config()
    host = str(getattr(cfg, "dashboard_host", "127.0.0.1") or "127.0.0.1").strip().lower()
    return host not in {"127.0.0.1", "localhost", "::1"}


def _server_path_allowed(folder: Path):
    # System review 4.5: the `app_mode == "SAAS"` early-reject here could
    # never fire for the same reason -- removed as dead code.
    if remote_mode.enabled():
        # Remote mode item 3: the one resolver, not the configured roots (a stored setting).
        return (True, "") if remote_mode.is_inside_workspace(folder) else (False, "That folder is outside your workspace.")
    if not _server_path_requires_allowlist():
        return True, ""
    roots = _path_roots_from_config()
    if not roots:
        return False, "LAN/server-side Plan Data paths require System Configuration > Security > local_plan_data_roots allowlist."
    try:
        resolved = folder.resolve()  # follows symlinks, so a link inside an allowed folder cannot lead outside it
    except Exception:  # noqa: BLE001 - unresolvable: fail closed
        return False, "Requested Plan Data path is outside the configured local_plan_data_roots allowlist."
    for root in roots:  # any configured root may admit the path, not just the first one
        try:
            resolved.relative_to(root)
            return True, ""
        except ValueError:
            continue
    return False, "Requested Plan Data path is outside the configured local_plan_data_roots allowlist."

# ---------------------------------------------------------------------------
# YTD spending, income, and growth tracking
# ---------------------------------------------------------------------------

def _ytd_feature_service() -> ytd_service.YtdService:
    return ytd_service.YtdService(
        ytd_service.YtdServiceContext(
            base_dir=BASE_DIR,
            plan_data_path=_plan_data_path,
            path_roots_from_config=_path_roots_from_config,
            server_path_allowed=_server_path_allowed,
            audit=_audit,
        )
    )

def _ytd_input_root() -> Path:
    return _ytd_feature_service().input_root()

def _ytd_module():
    return ytd_service._load_ytd_module()


# ---- Realized-sales ledger (Phase 1: manual entry, CSV import, list) ----
# Logic lives in src/sales_service.py; nothing reads the ledger yet.

def _sales_call(fn, *args, **kwargs):
    from .. import sales_service as _sales
    try:
        return jsonify({"success": True, **(fn(_ytd_input_root(), *args, **kwargs) or {})}), 200
    except _sales.ValidationError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400

# PlanFileService owns the plan file's copy/replace/backup semantics (wal_checkpoint, validated
# atomic replace, before_load backups). WP8.4: Save As and Load Saved Plan are plan registry
# operations over plan files (register, then activate); restoring a file INTO the active plan
# and snapshot restore keep the validated replace.
def _migrate_after_db_replace(plan_path):
    from ..plan_data_migration import migrate_plan_file

    return migrate_plan_file(plan_path)


def _after_plan_switch(plan_path):
    """Runs on the plan file that just became active: the at-rest row migration, then the UI-row
    backfill (both on the active plan)."""
    migration = None
    try:
        migration = _migrate_after_db_replace(plan_path)
    except Exception as exc:  # noqa: BLE001 - a migration problem never undoes the switch
        _audit("plan_after_switch_warning", {"path": str(plan_path), "error": str(exc)})
    try:
        _ensure_user_ui_plan_data_rows()
    except Exception as exc:  # noqa: BLE001 - a backfill problem never undoes the switch
        _audit("plan_ui_row_warning", {"error": str(exc)})
    return migration


def _plan_file_feature_service() -> plan_file_service.PlanFileService:
    return plan_file_service.PlanFileService(
        plan_file_service.PlanFileServiceContext(
            sqlite_db=_sqlite_db,
            plan_db=active_plan_path,
            audit=_audit,
            retention_count=10,
            output_dir=_workspace_output,
            migrate=_migrate_after_db_replace,
            after_switch=_after_plan_switch,
        )
    )


class _BodyNotObject(BaseException):
    """The request body is JSON but not an object (PR-05). A BaseException so the many `except Exception` blocks in the
    routes (which answer 500 with the exception text) cannot swallow it; the app error handler answers 400."""


def _json_obj() -> dict:
    """The JSON request body as a dict: ``{}`` when it is absent or empty, a 400 (never a 500) when it is a list,
    string or number."""
    body = request.get_json(silent=True)
    if not body:
        return {}
    if not isinstance(body, dict):
        raise _BodyNotObject("Request body must be a JSON object.")
    return body


@app.errorhandler(_BodyNotObject)
def _body_not_object(exc):
    return jsonify({"success": False, "error": str(exc)}), 400


def _ascii_digits(text) -> bool:
    """``isdigit()`` also accepts characters ``int()`` rejects (superscript digits); years are ASCII digits only (PR-06)."""
    text = str(text or "")
    return text.isascii() and text.isdigit()


def _paths_refusal(*raws):
    """A 403 response when a user-supplied or stored file/folder path is outside the server's allowed folders (PR-01,
    PR-02), else None. Desktop use on loopback has no allowlist; the check applies in remote mode and on a LAN-bound
    server. The resolved path (symlinks followed) is what is checked, not the typed name; relative paths are taken
    against the workspace, as the settings that store them do."""
    for raw in raws:
        text = str(raw or "").strip()
        if not text:
            continue
        path = Path(text).expanduser()
        if not path.is_absolute():
            path = Path(WORKSPACE_ROOT) / path
        allowed, reason = _server_path_allowed(path)
        if not allowed:
            _audit("path_refused", {"path": text})
            return jsonify({"success": False, "error": reason}), 403
    return None


def _plan_path_refusal(raw):
    return _paths_refusal(raw)
