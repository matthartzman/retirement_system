"""Spending model, budget, taxonomy, rules and budget-line routes (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import (
    _audit,
    _read_plan_data_file,
    _require,
    _runtime_config,
    _spending_budget_save_result,
    _write_plan_data_file,
    jsonify,
    platform_runtime,
    request,
    SPENDING_BUDGET_SECTIONS,
)
from .route_helpers import _json_obj
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route
from ..active_plan import peek_plan_data
from ..server_services import spending_service

ROUTE_DOMAIN = "spending"


# ---- Spending Tracker endpoints ----
# SpendingService owns taxonomy/budget/alias/model behavior; this module keeps
# only permissions, request extraction, route decorators, and JSON serialization.
def _spending_feature_service() -> spending_service.SpendingService:
    # The spending service's root is the WORKSPACE (where the active plan and the YTD files live),
    # read fresh per request; BASE_DIR is the code folder, which in a frozen build is not it.
    return spending_service.SpendingService(
        spending_service.SpendingServiceContext(
            base_dir=platform_runtime.workspace_root(),
            read_plan_data_file=_read_plan_data_file,
            plan_data=peek_plan_data,
            audit=_audit,
        )
    )


def _json_service_result(result):
    payload, status = result
    return jsonify(payload), status


@route("/api/spending/dashboard", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_dashboard():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().dashboard_payload(request.args.get("year", type=int)))


@route("/api/spending/budget/seed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_budget_seed():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().seed_budget_payload())


@route("/api/spending/budget/load-actuals", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_budget_load_actuals():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().load_actuals_payload())


@route("/api/spending/taxonomy", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_taxonomy_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().taxonomy_payload())


@route("/api/spending/taxonomy/category", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_taxonomy_category_add():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().taxonomy_category_add_payload(_json_obj()))


@route("/api/spending/taxonomy/category/<cat_id>", methods=["PUT"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_taxonomy_category_update(cat_id):
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().taxonomy_category_update_payload(cat_id, _json_obj()))


@route("/api/spending/taxonomy/category/<cat_id>", methods=["DELETE"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_taxonomy_category_delete(cat_id):
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().taxonomy_category_delete_payload(cat_id))


@route("/api/spending/taxonomy/group", methods=["DELETE"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_taxonomy_group_delete():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().taxonomy_group_delete_payload(_json_obj()))


@route("/api/spending/rules", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_rules_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().rules_payload())


@route("/api/spending/rules/save", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_rules_save():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().save_rules_payload(_json_obj()))


@route("/api/spending/budget/taxonomy", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_budget_taxonomy_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().budget_taxonomy_payload())


@route("/api/spending/budget/taxonomy/save", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_budget_taxonomy_save():
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    return _spending_budget_save_result(lambda: _spending_feature_service().save_budget_taxonomy_payload(body))


@route("/api/spending/budget/recover", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_budget_recover():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().recover_budget_payload())


@route("/api/spending/summary", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_summary_taxonomy_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().summary_payload(request.args.get("year", type=int)))


@route("/api/spending/model", methods=["GET"], remote=REMOTE_OK, writes=READ)
def spending_model_get():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().model_payload(request.args.get("year", type=int)))


@route("/api/spending/category", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_category_create():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().category_create_payload(_json_obj()))


@route("/api/spending/category/<cat_id>", methods=["PUT"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_category_update_unified(cat_id):
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().category_update_payload(cat_id, _json_obj()))


@route("/api/spending/category/<cat_id>", methods=["DELETE"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_category_delete_unified(cat_id):
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().category_delete_payload(cat_id))


@route("/api/spending/category/<cat_id>/restore", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_category_restore_unified(cat_id):
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().category_restore_payload(cat_id))


@route("/api/spending/restore-template", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_restore_template_unified():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().restore_template_payload(_json_obj()))


@route("/api/spending/hide-unused-templates", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_hide_unused_templates_unified():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().hide_unused_templates_payload())


@route("/api/spending/alias", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_alias_add_unified():
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().alias_add_payload(_json_obj()))


@route("/api/spending/aliases", methods=["GET", "POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_aliases_unified():
    if request.method == "GET":
        denied = _require("view_dashboard")
        if denied:
            return denied
        return _json_service_result(_spending_feature_service().aliases_payload())
    denied = _require("write_config")
    if denied:
        return denied
    return _json_service_result(_spending_feature_service().save_aliases_payload(_json_obj()))


@route("/api/spending/budget", methods=["GET", "POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def spending_budget_unified():
    if request.method == "GET":
        denied = _require("view_dashboard")
        if denied:
            return denied
        return _json_service_result(_spending_feature_service().unified_budget_payload())
    denied = _require("write_config")
    if denied:
        return denied
    body = _json_obj()
    return _spending_budget_save_result(lambda: _spending_feature_service().save_unified_budget_payload(body))


def _spending_budget_feature_service() -> spending_service.SpendingService:
    return spending_service.SpendingService(
        spending_service.SpendingServiceContext(
            base_dir=platform_runtime.workspace_root(),  # the workspace (active plan), not the code folder
            read_plan_data_file=_read_plan_data_file,
            write_plan_data_file=lambda name, content: _write_plan_data_file(name, content),
            plan_data=peek_plan_data,
            audit=_audit,
        )
    )


@route("/api/spending/budget-lines", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_spending_budget_lines():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _spending_budget_feature_service().budget_lines_payload()
    payload["sections"] = SPENDING_BUDGET_SECTIONS
    return jsonify(payload), status


@route("/api/spending/budget-lines", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_spending_budget_lines():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = request.get_json(silent=True) or {}
    return _spending_budget_save_result(lambda: _spending_budget_feature_service().save_budget_lines_payload(body))


@route("/api/spending/budget-lines/defaults", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_spending_budget_lines_defaults():
    denied = _require("read_config")
    if denied:
        return denied
    payload, status = _spending_budget_feature_service().budget_lines_defaults_payload()
    return jsonify(payload), status
