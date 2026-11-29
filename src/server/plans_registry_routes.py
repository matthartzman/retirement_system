"""The plan registry (``/api/plans*``: list, switch, rename, create, duplicate, delete, forget) and the one-time
conversion of an old desktop install (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _audit, _require, jsonify, Path, platform_runtime
from .route_helpers import _after_plan_switch, _json_obj, _service_json
from .route_registry import PLAN_WRITE, READ, REFUSED_CONVERSION, REFUSED_FORGET, REMOTE_OK, route, UNGATED
from .. import plan_limits, plan_manage, plan_registry, remote_mode
from ..active_plan import active_plan_path
from ..server_services import conversion_service

ROUTE_DOMAIN = "plan_registry"


# ---------------------------------------------------------------- plan registry (WP8.4)
def _plan_registry_result(fn):
    try:
        return jsonify({"success": True, **(fn() or {})})
    except plan_registry.PlanRegistryError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    except plan_limits.PlanLimitError as exc:
        return jsonify({"success": False, "error": str(exc)}), 409
    except Exception as exc:  # noqa: BLE001
        return jsonify({"success": False, "error": str(exc)}), 500


def _plans_payload():
    plans = plan_registry.list_plans()
    if remote_mode.enabled():  # a remote user never sees server paths
        plans = [{k: v for k, v in p.items() if k != "path"} for p in plans]
    active = next((p for p in plans if p["active"]), None)
    return {"plans": plans, "active": active, "demo_active": bool(active and active["kind"] == "demo"),
            "limits": plan_limits.usage(), "manageable": remote_mode.enabled()}


def _build_running() -> bool:
    from .workbook_routes import _BUILD_JOBS  # noqa: PLC0415 - the build registry lives with the build routes

    return bool(_BUILD_JOBS.has_running())


_CONVERSION_SERVICE = None


def _conversion_feature_service() -> conversion_service.ConversionService:
    global _CONVERSION_SERVICE
    if _CONVERSION_SERVICE is None:
        _CONVERSION_SERVICE = conversion_service.ConversionService(
            platform_runtime.workspace_root, after_run=lambda: _after_plan_switch(active_plan_path()), audit=_audit)
    return _CONVERSION_SERVICE


@route("/api/conversion/status", methods=["GET"], remote=REFUSED_CONVERSION, writes=READ)
def conversion_status():
    """First-launch conversion: is one needed, what was found, the last result (names and counts only)."""
    denied = _require("read_config")
    if denied:
        return denied
    return jsonify({"success": True, **_conversion_feature_service().status()})


@route("/api/conversion/check", methods=["POST"], remote=REFUSED_CONVERSION, writes=UNGATED)
def conversion_check():
    """Dry run: what a conversion would do. Writes nothing."""
    denied = _require("write_config")
    if denied:
        return denied
    return _service_json(_conversion_feature_service().start(_json_obj(), dry_run=True))


@route("/api/conversion/run", methods=["POST"], remote=REFUSED_CONVERSION, writes=UNGATED)
def conversion_run():
    """Start the one-time conversion (backup, staging, verification, swap); poll the status route."""
    denied = _require("write_config")
    if denied:
        return denied
    return _service_json(_conversion_feature_service().start(_json_obj(), dry_run=False))


@route("/api/plans", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plans_list():
    """The registered plan files, the active one first-class (plan switcher)."""
    denied = _require("read_config")
    if denied:
        return denied
    return _plan_registry_result(_plans_payload)


def _plan_id_from_body():
    plan_id = str((_json_obj()).get("plan_id") or "").strip()
    if not plan_id:
        raise plan_registry.PlanRegistryError("plan_id is required")
    return plan_id


@route("/api/plans/switch", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plans_switch():
    """Make a registered plan the active plan (no file is copied or replaced)."""
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        rec = plan_registry.activate(_plan_id_from_body())
        _after_plan_switch(Path(rec["path"]))
        _audit("plan_switched", {"plan_id": rec["plan_id"]})
        return _plans_payload()

    return _plan_registry_result(run)


@route("/api/plans/rename", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plans_rename():
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        plan_manage.rename_plan(_plan_id_from_body(), (_json_obj()).get("name"))
        return _plans_payload()

    return _plan_registry_result(run)


@route("/api/plans/create", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plans_create():
    """A new plan from the sample (``from: demo``) or with the household cleared (``blank``); it becomes the active plan."""
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        body = _json_obj()
        rec = plan_manage.create_plan(body.get("name"), body.get("from"))
        rec = plan_registry.activate(rec["plan_id"], check=False)
        _after_plan_switch(Path(rec["path"]))
        _audit("plan_created", {"plan_id": rec["plan_id"], "source": body.get("from")})
        return {**_plans_payload(), "plan": _public_plan(rec)}

    return _plan_registry_result(run)


@route("/api/plans/duplicate", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plans_duplicate():
    """An independent copy of a plan. The active plan does not change."""
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        body = _json_obj()
        rec = plan_manage.duplicate_plan(_plan_id_from_body(), body.get("name"))
        _audit("plan_duplicated", {"plan_id": rec["plan_id"]})
        return {**_plans_payload(), "plan": _public_plan(rec)}

    return _plan_registry_result(run)


@route("/api/plans/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plans_delete():
    """Hard-delete a plan (file, outputs and registry row). Needs the plan name typed as ``confirm_name``."""
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        body = _json_obj()
        plan_id = _plan_id_from_body()
        plan_manage.delete_plan(plan_id, confirm_name=body.get("confirm_name"), build_running=_build_running())
        _audit("plan_deleted", {"plan_id": plan_id})
        return _plans_payload()

    return _plan_registry_result(run)


def _public_plan(rec):
    return {k: rec.get(k) for k in ("plan_id", "name", "kind", "last_opened")}


@route("/api/plans/forget", methods=["POST"], remote=REFUSED_FORGET, writes=PLAN_WRITE)
def plans_forget():
    """Remove a plan from the list (its file is left where it is)."""
    denied = _require("write_config")
    if denied:
        return denied

    def run():
        plan_registry.forget(_plan_id_from_body())
        return _plans_payload()

    return _plan_registry_result(run)
