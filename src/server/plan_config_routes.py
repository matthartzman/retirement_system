"""Plan rows and forms, tier and feature switches, the interview, run/validate and the recommendation helpers
(R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import (
    _audit,
    _csv_rows_payload,
    _edit_active_plan,
    _edit_active_plan_protected,
    _normalize_date_for_csv,
    _read_active_plan,
    _read_schema_map,
    _require,
    _runtime_config,
    _tcsv,
    app,
    BASE_DIR,
    jsonify,
    load_active_config,
    request,
    traceback,
)
from .route_helpers import _json_obj, _service_json
from .route_registry import READ, REMOTE_OK, route, UNGATED, PLAN_WRITE
from .. import remote_mode
from ..schema_registry import load_schema as _load_schema_registry, validate_rows as _schema_validate_rows
from ..server_services import config_service, plan_forms_service, plan_tier_service
from ..version import VERSION

ROUTE_DOMAIN = "plan_config"


def _config_feature_service() -> config_service.ConfigService:
    return config_service.ConfigService(
        config_service.ConfigServiceContext(
            version=VERSION,
            base_dir=BASE_DIR,
            edit_plan=_edit_active_plan_protected,
            read_plan=_read_active_plan,
            csv_rows_payload=_csv_rows_payload,
            read_schema_map=_read_schema_map,
            load_active_config=load_active_config,
            runtime_config=_runtime_config,
            normalize_date_for_csv=_normalize_date_for_csv,
            audit=_audit,
        )
    )

def _plan_tier_feature_service() -> plan_tier_service.PlanTierService:
    return plan_tier_service.PlanTierService(
        plan_tier_service.PlanTierServiceContext(
            edit_plan=_edit_active_plan,
            read_plan=_read_active_plan,
            audit=_audit,
        )
    )


@route("/api/config/backends", methods=["GET"], remote=REMOTE_OK, writes=READ)
def config_backends():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _config_feature_service().config_backends_payload()
    return jsonify(payload), status


@route("/api/config/rows", methods=["GET"], remote=REMOTE_OK, writes=READ)
def config_rows():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _config_feature_service().config_rows_payload()
    return jsonify(payload), status


@route("/api/plan/tier", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def plan_tier():
    """WP5.1: pick the plan's tier (``{tier}``), or with ``preview: true`` only answer what
    picking it would change. A preview reads; applying writes the plan rows."""
    body = _json_obj()
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "JSON object body required"}), 400
    denied = _require("read_config" if body.get("preview") is True else "write_config")
    if denied:
        return denied
    if body.get("preview") is not True and not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    return _service_json(_plan_tier_feature_service().apply_tier_payload(body))


@route("/api/plan/feature", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_feature():
    """WP5.1: override one feature switch (``{key, on}``) through ``module_catalog.set_feature``."""
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "JSON object body required"}), 400
    return _service_json(_plan_tier_feature_service().set_feature_payload(body))


@route("/api/plan/interview", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plan_interview_questions():
    """WP5.3: the interview's questions (the one place their wording lives)."""
    denied = _require("read_config")
    if denied:
        return denied
    from ..plan_interview import questions
    return jsonify({"success": True, "questions": questions()})


@route("/api/plan/interview", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def plan_interview():
    """WP5.3: ``{answers, apply?}`` -> the tier and switches the answers suggest; ``apply: true``
    writes them (tier preset plus extras) in one edit."""
    body = _json_obj()
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "JSON object body required"}), 400
    denied = _require("write_config" if body.get("apply") is True else "read_config")
    if denied:
        return denied
    if body.get("apply") is True and not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    return _service_json(_plan_tier_feature_service().interview_payload(body))


@route("/api/allocation-preview", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def allocation_preview():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _config_feature_service().allocation_preview_payload(_json_obj())
    return jsonify(payload), status


@route("/api/daf/recommendation", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def daf_recommendation():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _config_feature_service().daf_recommendation_payload(_json_obj())
    return jsonify(payload), status


@route("/api/qlac/recommendation", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def qlac_recommendation():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _config_feature_service().qlac_recommendation_payload(_json_obj())
    return jsonify(payload), status


@route("/api/config/rows", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def update_config_rows():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _config_feature_service().update_config_rows_payload(
        _json_obj(),
        allow_csv_write=bool(_runtime_config().allow_csv_write),
    )
    return jsonify(payload), status


@route("/api/plan", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def run_plan_from_json():
    denied = _require("build_workbook")
    if denied:
        return denied
    plan = request.get_json(silent=True)
    if not plan:
        return jsonify(status="error", error="No JSON body"), 400
    try:
        from ..server_forecast import forecast_from_plan_json
        result = forecast_from_plan_json(plan, run_mc=True)
        return jsonify(**result)
    except ValueError as exc:
        return jsonify(status="error", error=str(exc)), 422
    except Exception as exc:
        if remote_mode.enabled():
            app.logger.exception("forecast failed", exc_info=exc)
            return jsonify(status="error", error=remote_mode.GENERIC_ERROR), 500
        return jsonify(status="error", error=str(exc), trace=traceback.format_exc()), 500


@route("/api/validate", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def validate():
    denied = _require("read_config")
    if denied:
        return denied
    data = request.get_json(silent=True) or {}
    csv_content = data.get("csv_content", "")
    errors = []
    schema = {}
    try:
        schema = _load_schema_registry()
        reader_rows = list(_tcsv.dict_reader(csv_content))
        errors.extend(_schema_validate_rows(reader_rows))
    except Exception as exc:
        errors.append(f"Parse error: {exc}")
    return jsonify({"valid": not errors, "errors": errors, "fields_checked": len(schema)})


# ---- Versioned SaaS/readiness APIs ----


# Sectioned Plan Data form APIs over the active plan's rows: the same rows and edit context
# as the grid (/api/config/rows; WP4.3).
@route("/api/plan/forms", methods=["GET"], remote=REMOTE_OK, writes=READ)
def plan_forms_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return jsonify(plan_forms_service.get_forms_payload())


@route("/api/plan/forms", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_forms_post():
    denied = _require("write_config")
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    sections = body.get("sections") or body.get("data") or {}
    payload, status = plan_forms_service.save_forms_payload(
        sections, edit_plan=_edit_active_plan_protected, replace=body.get("replace") is True)
    if status == 200:
        _audit("plan_forms_saved", {"revision": payload.get("revision"), "section_count": len(sections) if isinstance(sections, dict) else 0})
    return jsonify(payload), status


@route("/api/plan/forms/<path:section_path>", methods=["PATCH"], remote=REMOTE_OK, writes=PLAN_WRITE)
def plan_forms_patch(section_path):
    denied = _require("write_config")
    if denied:
        return denied
    body = request.get_json(silent=True) or {}
    values = body.get("values") or body.get("fields") or {}
    payload, status = plan_forms_service.patch_forms_payload(section_path, values, edit_plan=_edit_active_plan_protected)
    if status == 200:
        _audit("plan_form_section_saved", {"revision": payload.get("revision"), "section": payload.get("section"), "subsection": payload.get("subsection")})
    return jsonify(payload), status
