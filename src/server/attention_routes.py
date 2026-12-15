"""The "needs your action" check and its dismissals (logic in ``src/attention.py``)."""
from .. import remote_mode
from .app_core import _audit, _require, jsonify, request
from .route_helpers import _json_obj, _ytd_input_root
from .route_registry import PLAN_WRITE, READ, REMOTE_OK, route

ROUTE_DOMAIN = "attention"


def _skipped() -> tuple[str, ...]:
    """Tax values are install-wide and reviewed in the Admin app, which only the operator can open. A remote session
    never gets them: no item, so no dead-end button and no "Mark as checked" for values it cannot check (W2-03).
    ``manage_clients`` cannot tell the two apart (every user holds it), so the worker's mode decides."""
    return ("tax",) if remote_mode.enabled() else ()


@route("/api/attention", methods=["GET"], remote=REMOTE_OK, writes=READ)
def attention_check():
    denied = _require("view_dashboard")
    if denied:
        return denied
    from .. import attention as _attention
    return jsonify({"success": True, **_attention.check(_ytd_input_root(), skip=_skipped())})


@route("/api/attention/dismiss", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
def attention_dismiss():
    denied = _require("write_config")
    if denied:
        return denied
    from .. import attention as _attention
    from ..dismissals import KINDS
    body = _json_obj()
    kind = str(body.get("kind") or "")
    keys, legacy = body.get("keys"), body.get("legacy")
    if kind not in KINDS:
        return jsonify({"success": False, "error": "unknown kind"}), 400
    if kind in _skipped():  # the list never shows these to this session, so it cannot answer for them either
        return jsonify({"success": False, "error": remote_mode.DISABLED_FEATURE, "remote_mode": True}), 403
    if body.get("restore"):
        _attention.restore(_ytd_input_root(), kind)
        _audit("attention_restored", {"kind": kind})
        return jsonify({"success": True})
    if kind == "reconcile" and isinstance(legacy, list):
        return jsonify({"success": True, "carried": _attention.carry_over(_ytd_input_root(), legacy[:500])})
    if not isinstance(keys, list) or not keys or len(keys) > 500 or not all(isinstance(k, str) and 0 < len(k) <= 300 for k in keys):
        return jsonify({"success": False, "error": "keys must be a list of short text values"}), 400
    _attention.dismiss(_ytd_input_root(), kind, keys)
    _audit("attention_dismissed", {"kind": kind, "count": len(keys)})
    return jsonify({"success": True})
