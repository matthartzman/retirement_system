"""Rental property routes (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _audit, _edit_active_plan, _read_active_plan, _require, _runtime_config, jsonify, request
from .route_helpers import _json_obj, _service_json
from .route_registry import READ, REMOTE_OK, route, PLAN_WRITE
from ..active_plan import peek_plan_data
from ..server_services import rental_service

ROUTE_DOMAIN = "rental"


def _rental_engine_config():
    """The active plan's engine config, for the Rental Properties page's estimate (no live pricing)."""
    from ..data_io import parse_client
    return parse_client(peek_plan_data(), "", skip_live_pricing=True)


def _rental_feature_service() -> rental_service.RentalService:
    from ..stores.ref_getters.schema_fields import field_tiers
    return rental_service.RentalService(
        rental_service.RentalServiceContext(
            edit_plan=_edit_active_plan,
            read_plan=_read_active_plan,
            load_config=_rental_engine_config,
            field_tiers=field_tiers,
            audit=_audit,
        )
    )


def _rental_write(handler):
    """Shared guard of the Rental Properties writes: permission, runtime write switch, JSON object body."""
    denied = _require("write_config")
    if denied:
        return denied
    if not _runtime_config().allow_csv_write:
        return jsonify({"success": False, "error": "CSV writes are disabled"}), 403
    body = _json_obj()
    if not isinstance(body, dict):
        return jsonify({"success": False, "error": "JSON object body required"}), 400
    return _service_json(handler(_rental_feature_service(), body))


@route("/api/rental/properties", methods=["GET"], remote=REMOTE_OK, writes=READ)
def rental_properties_list():
    """WP12.6: the stored rental properties with the page's estimate (``year``, ``magi`` query)."""
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_rental_feature_service().list_payload(request.args.get("year"), request.args.get("magi")))


@route("/api/rental/property", methods=["GET"], remote=REMOTE_OK, writes=READ)
def rental_property_get():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_rental_feature_service().get_payload(request.args.get("name")))


@route("/api/rental/home", methods=["GET"], remote=REMOTE_OK, writes=READ)
def rental_home():
    """The plan's home, to pre-fill Convert my home."""
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(_rental_feature_service().home_payload())


@route("/api/rental/property", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def rental_property_save():
    return _rental_write(lambda svc, body: svc.save_payload(body))


@route("/api/rental/property/duplicate", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def rental_property_duplicate():
    return _rental_write(lambda svc, body: svc.duplicate_payload(body))


@route("/api/rental/property/delete", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def rental_property_delete():
    return _rental_write(lambda svc, body: svc.delete_payload(body))


@route("/api/rental/improvements", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def rental_improvements_save():
    return _rental_write(lambda svc, body: svc.improvements_payload(body))


@route("/api/rental/overrides", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def rental_overrides_save():
    return _rental_write(lambda svc, body: svc.overrides_payload(body))
