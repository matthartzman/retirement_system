"""Housing routes: the housing seed, state estimate, location search and ZIP lookups (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import _require, jsonify, load_active_config, request
from .route_helpers import _service_json, _strategy_asset_feature_service
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route, UNGATED
from ..server_services import strategy_asset_service

ROUTE_DOMAIN = "housing"


@route("/api/housing/seed", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def seed_housing_rows():
    denied = _require("write_config")
    if denied:
        return denied
    return _service_json(_strategy_asset_feature_service().seed_housing_payload())

@route("/api/housing/state-estimate", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def housing_state_estimate():
    denied = _require("read_config")
    if denied:
        return denied
    return _service_json(strategy_asset_service.housing_state_estimate_payload(request.get_json(force=True, silent=True) or {}))

# #330 §3.2, "Housing \"Where to live\"": off means "the UI panel is hidden;
# `src/housing/` is not invoked". Hiding the panel is half of that and it is
# the half a direct POST walks straight past, so the gate lives here too --
# these two routes are the only server-side entry into the location search.
#
# Deliberately NOT applied to `/api/housing/zip-lookup`, `/api/housing/
# top-cities`, `/api/housing/state-estimate` or `/api/housing/seed`: those are
# reference/estimate helpers the ALWAYS-ON "Home & Housing" input page calls
# (see dashboard_decomp_housing_scenarios.js), so gating them would take plan
# input away from a page this switch does not own. #330 §3.2 names the two
# search endpoints, and they are the two that run a search.
#
# The check reads the ACTIVE plan's toggles, the same `c` every other
# `module_enabled` call site reads, which is why it comes after the config
# load -- there is no toggle state before one. The search package is imported
# only once the gate passes, so an off module costs no import either.
def _housing_search_config_or_disabled():
    """``(c0, None)`` when the location search may run, ``(None, response)``
    when its module is off."""
    from ..module_catalog import module_enabled
    from ..report_compute import prepare_config_from_sectioned_data
    data, _meta = load_active_config()
    c0 = prepare_config_from_sectioned_data(data, "", optimize_roth=False)
    if not module_enabled(c0, "housing_location_search"):
        return None, (jsonify({
            "success": False,
            "error": ("Next Housing Move is turned off for this plan. "
                      "Enable it on Plan Features to run a location search."),
            "module": "housing_location_search",
        }), 403)
    return c0, None

@route("/api/housing/optimize", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def housing_optimize():
    denied = _require("read_config")
    if denied:
        return denied
    c0, disabled = _housing_search_config_or_disabled()
    if disabled:
        return disabled
    from ..housing import optimize_housing_from_request
    return _service_json(optimize_housing_from_request(c0, request.get_json(force=True, silent=True) or {}))

@route("/api/housing/zip-screen", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def housing_zip_screen():
    denied = _require("read_config")
    if denied:
        return denied
    c0, disabled = _housing_search_config_or_disabled()
    if disabled:
        return disabled
    from ..housing import zip_screen_from_request
    return _service_json(zip_screen_from_request(c0, request.get_json(force=True, silent=True) or {}))

@route("/api/housing/top-cities", methods=["GET"], remote=REMOTE_OK, writes=READ)
def housing_top_cities():
    denied = _require("read_config")
    if denied:
        return denied
    from ..housing import top_cities_payload
    return _service_json(top_cities_payload())

@route("/api/housing/zip-lookup", methods=["GET"], remote=REMOTE_OK, writes=READ)
def housing_zip_lookup():
    denied = _require("read_config")
    if denied:
        return denied
    from ..housing import zip_lookup
    return _service_json(zip_lookup(request.args.get("zip", "")))
