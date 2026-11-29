"""Price refresh, symbol tests, pricing snapshots and portfolio drift (R1128-ARC-02).

Each route states its remote-mode decision and write class in its ``route`` call (``route_registry.py``).
"""
from .app_core import (
    _audit,
    _require,
    _runtime_config,
    _system_config_path,
    _workspace_id,
    _workspace_output,
    BASE_DIR,
    jsonify,
)
from .route_helpers import _json_obj
from .route_registry import READ, REMOTE_OK, route, UNGATED
from ..portfolio_analytics import freeze_latest_pricing_snapshot, unfreeze_pricing_snapshot
from ..server_services import portfolio_service, pricing_service

ROUTE_DOMAIN = "pricing"


@route("/api/prices/refresh", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def refresh_prices():
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload = pricing_service.refresh_prices(
        base_dir=BASE_DIR,
        output_dir=_workspace_output(),
        app_db=_system_config_path(),
        max_build_seconds=_runtime_config().max_build_seconds,
    )
    _audit("prices_refreshed", {"returncode": payload.get("returncode"), "payload": payload.get("result")})
    return jsonify({k: v for k, v in payload.items() if k != "returncode"})

_PRICE_SYMBOL_TESTS = pricing_service.PriceSymbolTestRegistry()
# Pricing diagnostics ultimately call MarketDataProvider.verbose_symbol_test and
# return live_pricing_working in the route payload. The route adapters delegate
# the trace itself to pricing_service.run_price_symbol_trace.


@route("/api/prices/test-symbol", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def test_price_symbol():
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload, status = pricing_service.single_symbol_test_payload(_json_obj(), workspace_id=_workspace_id(), audit=_audit)
    return jsonify(payload), status


@route("/api/prices/test-symbol/start", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def start_price_symbol_test():
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload, status = _PRICE_SYMBOL_TESTS.start_payload(_json_obj(), workspace_id=_workspace_id())
    return jsonify(payload), status


@route("/api/prices/test-symbol/status/<job_id>", methods=["GET"], remote=REMOTE_OK, writes=READ)
def price_symbol_test_status(job_id):
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload, status = _PRICE_SYMBOL_TESTS.status_payload(job_id)
    return jsonify(payload), status


@route("/api/prices/snapshots", methods=["GET"], remote=REMOTE_OK, writes=READ)
def price_snapshots():
    denied = _require("view_dashboard")
    if denied:
        return denied
    return jsonify({"success": True, "latest": pricing_service.latest_price_snapshots(workspace_id=_workspace_id())})


@route("/api/prices/freeze", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def freeze_prices():
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload = freeze_latest_pricing_snapshot(workspace_id=_workspace_id())
    _audit("prices_frozen", {k: v for k, v in payload.items() if k != "symbols"})
    return jsonify(payload)


@route("/api/prices/unfreeze", methods=["POST"], remote=REMOTE_OK, writes=UNGATED)
def unfreeze_prices():
    denied = _require("refresh_prices")
    if denied:
        return denied
    payload = unfreeze_pricing_snapshot(workspace_id=_workspace_id())
    _audit("prices_unfrozen", payload)
    return jsonify(payload)


@route("/api/portfolio/drift", methods=["GET"], remote=REMOTE_OK, writes=READ)
def portfolio_drift():
    denied = _require("view_dashboard")
    if denied:
        return denied
    payload = portfolio_service.drift_payload(
        base_dir=BASE_DIR,
        output_dir=_workspace_output(),
        app_db=_system_config_path(),
        max_build_seconds=_runtime_config().max_build_seconds,
    )
    return jsonify({k: v for k, v in payload.items() if k != "returncode"})
