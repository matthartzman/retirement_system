from __future__ import annotations

"""Remote mode's deny-by-default route allow-list (multi-user plan, Remote mode item 2).

In remote mode (``src/remote_mode.py``) a request is served only when its ``(method, rule)``
pair is in :data:`ALLOWED`; every other registered route answers 403 "not available on the
server", and an unknown path answers 404 without dispatch. :data:`REFUSED` names every
registered route that is not allowed, with the reason, so ``tests/test_remote_mode_contract.py``
can check that each registered (method, rule) pair is classified exactly once.

Both tables are read from the route registry (R1128-ARC-02): each route states ``remote=REMOTE_OK`` or
``remote=REFUSED_...`` in its ``route`` call beside the handler (``route_registry.py``), so a route cannot be
added without a decision. A route registered with a bare ``app.route`` has no declaration and is refused.

``rule`` is the decorator's rule string exactly (``/api/sales/<int:sale_id>/void``), so the
check is made after routing, never by matching URL prefixes. HEAD follows GET; OPTIONS is
answered only for routes that are themselves allowed.
"""

from . import route_registry as _registry


def __getattr__(name: str):
    if name == "ALLOWED":
        return frozenset(key for key, d in _registry.declarations().items() if d.remote_allowed)
    if name == "REFUSED":
        return {key: d.remote.reason for key, d in _registry.declarations().items() if not d.remote_allowed}
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def _allowed(method: str, rule: str) -> bool:
    declared = _registry.declaration(method, rule)
    return bool(declared and declared.remote_allowed)


def route_allowed(method: str, rule: str) -> bool:
    """True when remote mode serves ``method`` on the registered ``rule``."""
    m = str(method or "GET").upper()
    if m == "HEAD":
        m = "GET"
    if m == "OPTIONS":
        return any(_allowed(verb, rule) for verb in ("GET", "POST", "PUT", "PATCH", "DELETE"))
    return _allowed(m, rule)


def refusal_reason(method: str, rule: str) -> str:
    declared = _registry.declaration(method, rule)
    if declared is not None and not declared.remote_allowed:
        return declared.remote.reason
    return "not on the remote-mode allow-list"
