"""Strategy and asset schedules: discretionary expenses, adjustments, forced conversions, buffers, tax and residency
schedules, other assets, notes, insurance, estate, capital-market overrides and the wellness seed (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _require, _runtime_config, jsonify
from .route_helpers import _json_obj, _service_json, _strategy_asset_feature_service
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route

ROUTE_DOMAIN = "strategy_assets"


@route("/api/large-discretionary-expenses", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_large_discretionary_expenses():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().large_discretionary_payload())

@route("/api/large-discretionary-expenses", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_large_discretionary_expenses():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_large_discretionary_payload(body))

@route("/api/spending-adjustments", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_spending_adjustments():
    """#335: Spending Model Adjustments table (Cashflow / Spending Adjustments)."""
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().spending_adjustments_payload())

@route("/api/spending-adjustments", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_spending_adjustments():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_spending_adjustments_payload(body))

@route("/api/forced-roth-conversions", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_forced_roth_conversions():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().forced_roth_conversions_payload())

@route("/api/forced-roth-conversions", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_forced_roth_conversions():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_forced_roth_conversions_payload(body))

@route("/api/liquidity-buffers", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_liquidity_buffers():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().liquidity_buffers_payload())

@route("/api/liquidity-buffers", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_liquidity_buffers():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_liquidity_buffers_payload(body))

@route("/api/home-sale-splits", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_home_sale_splits():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().home_sale_splits_payload())

@route("/api/home-sale-splits", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_home_sale_splits():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_home_sale_splits_payload(body))

@route("/api/tax-assumptions", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_tax_assumptions():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().tax_assumptions_payload())

@route("/api/tax-assumptions", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_tax_assumptions():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_tax_assumptions_payload(body))

@route("/api/residency-schedule", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_residency_schedule():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().residency_schedule_payload())

@route("/api/residency-schedule", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_residency_schedule():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_residency_schedule_payload(body))

@route("/api/withdrawal-account-order", methods=["GET"], remote=REMOTE_OK, writes=READ)
def get_withdrawal_account_order():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().withdrawal_account_order_payload())

@route("/api/withdrawal-account-order", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_withdrawal_account_order():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_withdrawal_account_order_payload(body))

@route("/api/other-asset/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_other_asset_item():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_other_asset_payload(body))

@route("/api/other-asset/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def delete_other_asset_item():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().delete_other_asset_payload(body))

@route("/api/note-receivable/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_note_receivable():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_note_receivable_payload(body))

@route("/api/note-receivable/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def delete_note_receivable():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().delete_note_receivable_payload(body))

@route("/api/education-529/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_education_529_section():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    return _service_json(_strategy_asset_feature_service().add_education_529_payload())

@route("/api/estate-state-options", methods=["GET"], remote=REMOTE_OK, writes=READ)
def estate_state_options():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().estate_state_options_payload())

@route("/api/estate-state/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_estate_state():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_estate_state_payload(body))

@route("/api/trust-account/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_trust_account():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_trust_account_payload(body))

@route("/api/insurance-policy/add", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_insurance_policy():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_insurance_policy_payload(body))

@route("/api/insurance-policy/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def delete_insurance_policy():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().delete_insurance_policy_payload(body))

@route("/api/life-illustration/seed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def add_life_illustration():
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().add_life_illustration_payload(body))

def _save_override_rows(kind: str, audit_event: str):
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    return _service_json(_strategy_asset_feature_service().save_override_rows_payload(kind=kind, body=body, audit_event=audit_event))


# Plan-side override tables over the read-only reference data (plan_overrides; plan_rows sections).
@route("/api/capital-market/assumptions", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def import_capital_market_assumptions():
    return _save_override_rows("capital_market", "capital_market_assumptions_saved")

@route("/api/capital-market/correlations", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def import_asset_correlations():
    return _save_override_rows("correlations", "asset_correlations_saved")

@route("/api/capital-market/real-loss-curves", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def save_real_loss_curves():
    return _save_override_rows("real_loss", "real_loss_curves_saved")

@route("/api/wellness/seed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def seed_wellness_oop_rows():
    denied = _require("write_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().seed_healthcare_oop_payload())
