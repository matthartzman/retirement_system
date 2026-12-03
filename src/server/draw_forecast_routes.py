"""Portfolio Draw Forecast route (design section 8.3).

``GET /api/draw-forecast`` is read-only: it reads the newest saved result snapshot and never runs the engine. The
request values ``window_months`` and ``cover_months`` are not saved here; the page saves them through the existing
settings write path. Each route states its remote-mode decision and write class in its ``route`` call.
"""
from .app_core import _require, jsonify, request
from .route_registry import READ, REMOTE_OK, route
from ..server_services import draw_forecast_service as _svc

ROUTE_DOMAIN = "draw_forecast"


@route("/api/draw-forecast", methods=["GET"], remote=REMOTE_OK, writes=READ)
def draw_forecast():
    denied = _require("view_dashboard")
    if denied:
        return denied
    try:
        window = _svc.check_range("window_months", request.args.get("window_months"), *_svc.WINDOW_RANGE, None)
        cover = _svc.check_range("cover_months", request.args.get("cover_months"), *_svc.COVER_RANGE, None)
    except _svc.RangeError as exc:
        return jsonify({"success": False, "error": str(exc)}), 400
    return jsonify(_svc.build_payload(window_months=window, cover_months=cover))
