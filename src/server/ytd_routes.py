"""Year-to-date tracking routes: status, transactions and account setup (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _require, jsonify, make_response, request
from .route_helpers import _json_obj, _ytd_feature_service
from .route_registry import PLAN_WRITE, READ, REFUSED_SERVER_PATH, REMOTE_OK, route

ROUTE_DOMAIN = "ytd"


# Compatibility seam for older static tests/docs; implementation lives in
# src/server_services/ytd_service.py. Legacy route code used:
# _mirror_ytd_file_to_sqlite("ytd_account_setup.csv")
# get_client_file("ytd_account_setup.csv", ...)
# _recover_ytd_account_setup
# ytd_account_setup_recovered

@route("/api/ytd/status", methods=["GET"], remote=REMOTE_OK, writes=READ)
def ytd_status():
    denied = _require("view_dashboard")
    if denied:
        return denied
    period = request.args.get("period")
    return jsonify(_ytd_feature_service().status_payload(period=period))


@route("/api/ytd/account-setup/recover", methods=["POST"], remote=REFUSED_SERVER_PATH, writes=PLAN_WRITE)
def ytd_account_setup_recover():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().account_setup_recover_payload(_json_obj())
    return jsonify(payload), status


@route("/api/ytd/transactions/template", methods=["GET"], remote=REMOTE_OK, writes=READ)
def ytd_transactions_template():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return make_response(_ytd_feature_service().transactions_template_csv(), 200, {"Content-Type": "text/csv; charset=utf-8"})


@route("/api/ytd/transactions/preview", methods=["POST"], remote=REMOTE_OK, writes=READ)
def preview_ytd_transactions_import():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().preview_transactions_import(_json_obj())
    return jsonify(payload), status


@route("/api/ytd/transactions/upload", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transactions_upload():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().upload_transactions(_json_obj())
    return jsonify(payload), status


@route("/api/ytd/transactions", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transaction_add():
    denied = _require("write_config")
    if denied:
        return denied
    return jsonify(_ytd_feature_service().add_transaction(_json_obj()))


@route("/api/ytd/transactions/<int:index>", methods=["PUT"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transaction_update(index: int):
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().update_transaction(index, _json_obj())
    return jsonify(payload), status


@route("/api/ytd/transactions/<int:index>", methods=["DELETE"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transaction_delete(index: int):
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().delete_transaction(index)
    return jsonify(payload), status


@route("/api/ytd/transactions", methods=["DELETE"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transactions_delete_all():
    denied = _require("write_config")
    if denied:
        return denied
    return jsonify(_ytd_feature_service().delete_all_transactions())


@route("/api/ytd/account-setup", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_account_setup_save():
    denied = _require("write_config")
    if denied:
        return denied
    return jsonify(_ytd_feature_service().save_account_setup(_json_obj()))


@route("/api/ytd/account-setup/roll-forward", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_account_setup_roll_forward():
    denied = _require("write_config")
    if denied:
        return denied
    return jsonify(_ytd_feature_service().roll_forward_account_setup())


@route("/api/ytd/transactions/bulk", methods=["PUT"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_transactions_bulk_save():
    denied = _require("write_config")
    if denied:
        return denied
    return jsonify(_ytd_feature_service().bulk_save_transactions(_json_obj()))


@route("/api/ytd/broker-writeback", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def ytd_broker_writeback():
    denied = _require("write_config")
    if denied:
        return denied
    payload, status = _ytd_feature_service().broker_writeback(_json_obj())
    return jsonify(payload), status
