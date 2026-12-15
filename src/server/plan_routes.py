"""Plan file routes: save as, load, download, upload, local backups, Monarch auto-update, the demo plan, revisions
and snapshots (R1128-ARC-02; the other planner domains moved to their own ``*_routes.py`` modules).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import (
    _audit,
    _require,
    _runtime_config,
    jsonify,
    Path,
    platform_runtime,
    request,
    WORKSPACE_ROOT,
)
from . import request_limits as _limits
from .route_helpers import (
    _after_plan_switch,
    _json_obj,
    _paths_refusal,
    _plan_file_feature_service,
    _plan_path_refusal,
)
from .route_registry import READ, REFUSED_DESKTOP, REFUSED_MONARCH, REFUSED_SERVER_PATH, REMOTE_OK, route, UNGATED, PLAN_WRITE
from .. import local_backup_scheduler, monarch_autoupdate, plan_limits, plan_manage, plan_registry, remote_mode
from ..active_plan import active_plan_path
from ..http_runtime.wsgi_facade import Response as _Response
from ..monarch_autoimport_job import run as _run_monarch_autoimport
from ..server_services import demo_plan_service

ROUTE_DOMAIN = "plan_files"


@route("/api/plan/backups", methods=["GET"], remote=REMOTE_OK, writes=READ)
def local_backups_status():
    denied = _require("view_dashboard")
    if denied:
        return denied
    payload = local_backup_scheduler.scheduler_status(WORKSPACE_ROOT, active_plan_path())
    return jsonify(payload)


@route("/api/plan/backups/config", methods=["POST"], remote=REFUSED_SERVER_PATH, writes=UNGATED)
def local_backup_config():
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    refused = _paths_refusal(body.get("backup_dir"))
    if refused:
        return refused
    payload = local_backup_scheduler.save_policy(WORKSPACE_ROOT, body)
    status = local_backup_scheduler.scheduler_status(WORKSPACE_ROOT, active_plan_path())
    status.update(payload)
    _audit("local_backup_policy_saved", {"policy": status.get("policy")})
    return jsonify(status)


_FORCED_BACKUPS = _limits.ForcedRunLimiter()


@route("/api/plan/backups/run", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def local_backup_run():
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    # A folder stored before the allowlist applied (or by hand) is checked again at run time.
    stored = local_backup_scheduler.load_policy(WORKSPACE_ROOT)["policy"]
    refused = _paths_refusal(stored.get("backup_dir"))
    if refused:
        return refused
    trigger = _limits.clean_trigger(body.get("trigger"))  # PR-14: bounded label, and forced runs are rate-limited
    if body.get("force") and (wait := _FORCED_BACKUPS.acquire()) > 0:
        resp = jsonify({"success": False, "error": "A forced backup was just made; try again shortly."})
        return resp, 429, {"Retry-After": str(int(wait) + 1)}
    payload = local_backup_scheduler.run_backup(
        WORKSPACE_ROOT,
        active_plan_path(),
        trigger=trigger,
        force=bool(body.get("force")),
    )
    _audit("local_backup_run", {"created": payload.get("created"), "trigger": trigger})
    return jsonify(payload), 200 if payload.get("success", True) else 400


@route("/api/plan/monarch-autoupdate", methods=["GET"], remote=REFUSED_MONARCH, writes=READ)
def monarch_autoupdate_status():
    denied = _require("view_dashboard")
    if denied:
        return denied
    payload = monarch_autoupdate.load_policy(WORKSPACE_ROOT)
    payload["status"] = monarch_autoupdate.load_status(WORKSPACE_ROOT)
    payload["balances_status"] = monarch_autoupdate.load_balances_status(WORKSPACE_ROOT)
    payload["extractor_freshness"] = monarch_autoupdate.get_extractor_freshness(WORKSPACE_ROOT)
    return jsonify(payload)


@route("/api/plan/monarch-autoupdate/config", methods=["POST"], remote=REFUSED_MONARCH, writes=UNGATED)
def monarch_autoupdate_config():
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    refused = _paths_refusal(body.get("source_dir"), body.get("field_map_path"))
    if refused:
        return refused
    try:
        payload = monarch_autoupdate.save_policy(WORKSPACE_ROOT, body)
    except ValueError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    # Best-effort: keep the OS-level Task Scheduler entry in sync with the
    # toggle. A failure here (non-Windows dev box, no PowerShell, missing
    # privilege) does not undo the just-saved policy -- it's surfaced to the
    # UI's status chip instead.
    registration = None
    if "enabled" in body or "run_time" in body:
        saved = payload["policy"]
        registration = monarch_autoupdate.register_scheduled_task(WORKSPACE_ROOT, saved["enabled"], saved["run_time"])
    payload["task_registration"] = registration
    _audit("monarch_autoupdate_policy_saved", {"policy": payload.get("policy"), "task_registration": registration})
    return jsonify(payload)


@route("/api/plan/monarch-autoupdate/run", methods=["POST"], remote=REFUSED_MONARCH, writes=PLAN_WRITE)
def monarch_autoupdate_run():
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    stored = monarch_autoupdate.load_policy(WORKSPACE_ROOT)["policy"]
    refused = _paths_refusal(stored.get("source_dir"), stored.get("field_map_path"))
    if refused:
        return refused
    payload = _run_monarch_autoimport(WORKSPACE_ROOT, force=bool(body.get("force", True)))
    payload["balances_status"] = monarch_autoupdate.load_balances_status(WORKSPACE_ROOT)
    _audit("monarch_autoupdate_run", {"success": payload.get("success"), "skipped": payload.get("skipped")})
    return jsonify(payload), 200 if payload.get("success", True) else 400


@route("/api/plan/exit-snapshot", methods=["POST"], remote=REFUSED_DESKTOP, writes=UNGATED)
def plan_exit_snapshot():
    """Create a versioned copy of the plan file and the local database at exit time. Keeps only the last 10 of each."""
    denied = _require("write_config")
    if denied:
        return denied
    try:
        return jsonify(_plan_file_feature_service().exit_snapshot())
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/save-as", methods=["POST"], remote=REFUSED_SERVER_PATH, writes=UNGATED)
def plan_save_as():
    """Copy the active plan file to a user-chosen path (.rpx), register it and make it active."""
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    refused = _plan_path_refusal(body.get("path"))
    if refused:
        return refused
    try:
        return jsonify(_plan_file_feature_service().save_as(body))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/load-file", methods=["POST"], remote=REFUSED_SERVER_PATH, writes=PLAN_WRITE)
def plan_load_file():
    """Open a user-chosen .rpx plan file as the active plan (``mode: "restore"`` replaces the
    active plan file's contents with it instead, validated and backed up)."""
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    refused = _plan_path_refusal(body.get("path"))
    if refused:
        return refused
    try:
        return jsonify(_plan_file_feature_service().load_file(body))
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/download", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plan_download():
    """The active plan file as an ``.rpx`` download (browser-side Save As; remote mode item 6)."""
    denied = _require("download")
    if denied:
        return denied
    if not _runtime_config().allow_downloads:
        return jsonify({"success": False, "error": "Downloads are disabled"}), 403
    wanted = str(request.args.get("plan_id") or "").strip()
    try:
        if wanted:
            data, filename = _plan_file_feature_service().download_plan(plan_manage.plan_file_for(wanted), wanted)
        else:
            data, filename = _plan_file_feature_service().download_active()
    except plan_registry.PlanRegistryError:
        return jsonify({"success": False, "error": plan_manage.NOT_FOUND}), 404
    except FileNotFoundError:
        return jsonify({"success": False, "error": "No active plan file found"}), 404
    _audit("plan_downloaded", {"bytes": len(data)})
    return _Response(data, status=200, content_type="application/octet-stream",
                     headers={"Content-Disposition": f'attachment; filename="{filename}"', "Cache-Control": "no-store"})


@route("/api/plan/upload", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_upload():
    """A plan file from the browser (browser-side Load Saved Plan; remote mode item 6).

    Body: ``{"content_base64": ..., "filename": "x.rpx", "name": optional, "mode": "open"|"restore"}``.
    Base64 inside JSON, not multipart: the worker's CSRF/Content-Type gate (``app_core
    ._csrf_and_origin_gate``) accepts only JSON or text bodies and is left as it is, the
    stdlib server has no multipart parser, and the 64 MiB body cap still bounds an upload
    (about 48 MiB of plan file after the base64 overhead). A plan file is a few MB.
    """
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    upload_body = _json_obj()
    if _limits.too_large(upload_body.get("content_base64"), _limits.MAX_PLAN_UPLOAD_B64):  # PR-11
        return jsonify({"success": False, "error": "That plan file is too large."}), 413
    try:
        payload, status = _plan_file_feature_service().upload(upload_body)
    except plan_limits.PlanLimitError as exc:
        return jsonify({"success": False, "error": str(exc)}), 409
    return jsonify(payload), status


# DemoPlanService owns Open demo / Exit demo / Reset demo (#240, WP8.4): the demo is its own plan
# file (demo.rpx, built from the input/demo seed once) beside the user's plan, one active at a
# time through the plan registry. No plan file is swapped, copied over or restored.
def _demo_csv_dir() -> Path:
    """The ``input/demo`` CSV seed beside the package (source runs only, when the shipped
    ``demo_seed.rpx`` is missing). Remote mode item 4: never read in remote mode; the demo comes
    from the shipped seed plan file alone."""
    if remote_mode.enabled():
        raise remote_mode.RemoteModeError("The demo seed plan file is missing from this install.")
    return platform_runtime.package_root() / "input" / "demo"


def _demo_plan_feature_service() -> demo_plan_service.DemoPlanService:
    return demo_plan_service.DemoPlanService(
        demo_plan_service.DemoPlanServiceContext(
            demo_dir=_demo_csv_dir,  # CSV seed (source runs)
            demo_seed=platform_runtime.demo_seed_path,  # the shipped seed plan file
            audit=_audit,
            after_switch=_after_plan_switch,
        )
    )


@route("/api/plan/demo-status", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plan_demo_status():
    """Whether the demo plan is the active plan."""
    denied = _require("read_config")
    if denied:
        return denied
    try:
        return jsonify(_demo_plan_feature_service().status_payload())
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/open-demo", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_open_demo():
    """Switch to the demo plan (demo.rpx, created from input/demo when missing)."""
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    try:
        return jsonify(_demo_plan_feature_service().open_demo_payload())
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/exit-demo", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def plan_exit_demo():
    """Switch back from the demo to the plan that was active before it."""
    denied = _require("write_config")
    if denied:
        return denied
    try:
        return jsonify(_demo_plan_feature_service().exit_demo_payload())
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/reset-demo", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_reset_demo():
    """Rebuild the demo plan file from the shipped input/demo seed."""
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    try:
        payload = _demo_plan_feature_service().reset_demo_payload()
        return jsonify(payload), (200 if payload.get("success") else 400)
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)})


@route("/api/plan/revisions", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plan_revisions():
    """Plan revisions, labelled and grouped: ``?group=recovery|history|all`` (default all).
    ``groups`` lists each group with its count; recovery is collapsed by default."""
    denied = _require("view_dashboard")
    if denied:
        return denied
    from ..active_plan import active_plan_store  # noqa: PLC0415

    group = (request.args.get("group") or "all").strip().lower()
    store = active_plan_store(readonly=True)
    try:
        everything = store.list_revisions()
    finally:
        store.close()
    shown = [r for r in everything if group == "all" or r["group"] == group]
    groups = [{"group": g, "label": lbl, "collapsed": g == "recovery", "count": sum(1 for r in everything if r["group"] == g)}
              for g, lbl in (("history", "Revisions"), ("recovery", "Recovery copies (kept)"))]
    return jsonify({"success": True, "revisions": shown, "groups": groups})


@route("/api/plan/snapshot/compare", methods=["GET", "POST"], remote=REMOTE_OK, writes=UNGATED)
def plan_snapshot_compare():
    denied = _require("view_dashboard")
    if denied:
        return denied
    payload, status = _plan_file_feature_service().snapshot_compare_payload(_json_obj())
    return jsonify(payload), status


@route("/api/plan/snapshot/restore", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_snapshot_restore():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _plan_file_feature_service().snapshot_restore_payload(_json_obj())
    return jsonify(payload), status
