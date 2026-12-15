"""Every planner route states its remote-mode decision and its write class where it is declared (R1128-ARC-02).

A route module registers a handler with :func:`route` instead of ``app.route``::

    ROUTE_DOMAIN = "sales"

    @route("/api/sales/<int:sale_id>/void", methods=["POST"], remote=REMOTE_OK, writes=PLAN_WRITE)
    def sales_void(sale_id): ...

``remote`` and ``writes`` are required keyword arguments, so a route cannot be added without stating both, and the
module's ``ROUTE_DOMAIN`` names the group the route is listed under in ``route_manifest.py``. The registry is then the
one source for:

* the remote-mode allow-list (``remote_allowlist.py``: ``ALLOWED``, ``REFUSED`` and ``route_allowed``);
* the operator's "CSV writes disabled" switch (``csv_write_gate.py``: every write method of a ``PLAN_WRITE`` route);
* the generated ``route_manifest.py`` and ``documentation/reference/API_ROUTES.md``
  (``tools/generate_route_manifest.py``, ``tools/generate_api_routes.py``).

Remote decision: :data:`REMOTE_OK` (served in remote mode) or a :class:`Refused` with the reason the user is given;
remote mode answers 403 for a refused route and for a registered route with no declaration. One decision covers every
method in the call; a route that needs different decisions per method is declared with one call per method.

Write class, for the methods in the call that are POST, PUT, PATCH or DELETE (reads are never gated):

* :data:`READ`: no write method, or a POST that only computes and returns a result (a preview or validation);
* :data:`PLAN_WRITE`: changes plan data; refused with 403 while the CSV-write switch is off;
* :data:`UNGATED`: a write method the switch does not cover because it changes no plan data (settings, build jobs,
  exports, computed recommendations), or because only its "apply" form writes and it checks the switch itself. Each
  one is listed in ``tests/test_csv_write_gate_contract.py``. A write route under one of
  ``csv_write_gate.GATED_PREFIXES`` cannot be ``UNGATED``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable


@dataclass(frozen=True)
class Refused:
    """Remote mode refuses the route; ``reason`` is listed in API_ROUTES.md and the allow-list contract."""

    reason: str


REMOTE_OK = "allowed"

REFUSED_PROCESS = Refused("stops or restarts the server process")
REFUSED_OPERATOR = Refused("server configuration belongs to the operator, not to a remote user")
REFUSED_MONARCH = Refused("machine-wide Monarch scheduled task and extractor (replaced per user in Phase 4)")
REFUSED_SECRETS = Refused("the OS credential store is not a remote user's (Phase 4)")
REFUSED_SERVER_PATH = Refused("takes a server-side file path; use upload and download instead")
REFUSED_SSE = Refused("event stream buffers until the build ends and pins a thread; poll the progress route")
REFUSED_SYNC_BUILD = Refused("synchronous build holds a request thread; use /api/build/start")
REFUSED_DESKTOP = Refused("desktop window exit hook")
REFUSED_FORGET = Refused("leaves an orphaned plan file that still counts toward your disk quota; use delete")
REFUSED_GATEWAY = Refused("login, logout and the CSRF session belong to the gateway")

READ = "read"
PLAN_WRITE = "plan_write"
UNGATED = "ungated"
WRITE_CLASSES = (READ, PLAN_WRITE, UNGATED)

WRITE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_IMPLICIT_METHODS = frozenset({"HEAD", "OPTIONS"})


@dataclass(frozen=True)
class RouteDeclaration:
    method: str
    rule: str
    remote: str | Refused
    writes: str
    domain: str
    module: str
    endpoint: str

    @property
    def remote_allowed(self) -> bool:
        return self.remote == REMOTE_OK

    @property
    def plan_write(self) -> bool:
        """True when the CSV-write switch refuses this (method, rule)."""
        return self.writes == PLAN_WRITE and self.method in WRITE_METHODS


_DECLARATIONS: dict[tuple[str, str], RouteDeclaration] = {}


def _check(rule: str, verbs: set[str], remote, writes: str, domain) -> None:
    if not isinstance(domain, str) or not domain:
        raise ValueError(f"{rule}: the route module must set ROUTE_DOMAIN before declaring routes")
    if remote != REMOTE_OK and not (isinstance(remote, Refused) and remote.reason):
        raise ValueError(f"{rule}: remote must be REMOTE_OK or a Refused(reason)")
    if writes not in WRITE_CLASSES:
        raise ValueError(f"{rule}: writes must be one of {WRITE_CLASSES}, not {writes!r}")
    if not verbs & WRITE_METHODS and writes != READ:
        raise ValueError(f"{rule}: a route with no write method is writes=READ")
    if writes == UNGATED and verbs & WRITE_METHODS:
        from .csv_write_gate import in_gated_area  # noqa: PLC0415 - the gate imports this module

        if in_gated_area(rule):
            raise ValueError(f"{rule}: a write route in a CSV-write gated area is PLAN_WRITE, or READ for a preview")


def route(rule: str, methods: Iterable[str] | None = None, *, remote: str | Refused, writes: str) -> Callable:
    """``app.route`` plus the route's remote-mode decision and write class (see the module docstring)."""
    verbs = {str(m).upper() for m in (methods or ["GET"])} - _IMPLICIT_METHODS

    def decorate(func: Callable) -> Callable:
        from .app_core import app  # noqa: PLC0415 - app_core imports csv_write_gate, which imports this module

        domain = func.__globals__.get("ROUTE_DOMAIN")
        _check(rule, verbs, remote, writes, domain)
        for verb in sorted(verbs):
            if (verb, rule) in _DECLARATIONS:
                raise ValueError(f"{verb} {rule} is declared twice")
        for verb in sorted(verbs):
            _DECLARATIONS[(verb, rule)] = RouteDeclaration(
                method=verb, rule=rule, remote=remote, writes=writes, domain=domain,
                module=func.__module__.rsplit(".", 1)[-1], endpoint=func.__name__,
            )
        return app.route(rule, methods=methods)(func)

    return decorate


def declarations() -> dict[tuple[str, str], RouteDeclaration]:
    """Every declared (method, rule), in registration order."""
    return dict(_DECLARATIONS)


def declaration(method: str, rule: str) -> RouteDeclaration | None:
    m = str(method or "GET").upper()
    return _DECLARATIONS.get(("GET" if m == "HEAD" else m, rule))


def match(method: str, path: str) -> RouteDeclaration | None:
    """The declaration of the route that ``method`` on the concrete ``path`` dispatches to (None when none does)."""
    from .app_core import app  # noqa: PLC0415

    found, _kwargs = app._match(path, method)
    return None if found is None else declaration(method, found.rule)


def domains() -> dict[str, list[str]]:
    """Rules grouped by ``ROUTE_DOMAIN``, each rule once, in registration order (the route manifest)."""
    out: dict[str, list[str]] = {}
    for decl in _DECLARATIONS.values():
        rules = out.setdefault(decl.domain, [])
        if decl.rule not in rules:
            rules.append(decl.rule)
    return out
