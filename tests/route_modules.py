"""The planner route modules after the domain split (R1128-ARC-02), for tests written against the old layout.

``plan_routes.py`` and ``workbook_routes.py`` were split into domain modules that each bind, through explicit imports,
the helper names their handlers read (``_ytd_input_root``, ``_audit``, ``_require`` ...). A test that used to patch a
name on ``plan_routes`` patches it on every split module that binds it with :func:`patch_route_modules`, and a test
that read handler source reads :func:`route_source`.
"""
from __future__ import annotations

from importlib import import_module
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Every module holding code that was in plan_routes.py or workbook_routes.py before the split.
SPLIT_MODULES = (
    "route_helpers", "plan_routes", "workbook_routes", "runtime_routes", "holdings_routes", "pricing_routes",
    "plan_config_routes", "rental_routes", "strategy_asset_routes", "housing_routes", "ytd_routes", "sales_routes",
    "cash_routes", "reconcile_routes", "spending_routes", "plans_registry_routes",
    "attention_routes",
)


def patch_route_modules(monkeypatch, name: str, value) -> None:
    """``monkeypatch.setattr`` on every split module that binds ``name`` (at least one must)."""
    hit = False
    for short in SPLIT_MODULES:
        module = import_module(f"src.server.{short}")
        if hasattr(module, name):
            monkeypatch.setattr(module, name, value)
            hit = True
    assert hit, f"no route module binds {name}"


class ServiceRecorder:
    """A stand-in feature service: records each method call and returns a canned result.

    ``returns`` maps a method name to what it returns; a route that unpacks ``payload, status`` needs a tuple.
    """

    def __init__(self, returns: dict):
        self.returns = returns
        self.calls: list[tuple[str, tuple, dict]] = []

    def __getattr__(self, name: str):
        if name not in self.returns:
            raise AttributeError(name)

        def method(*args, **kwargs):
            self.calls.append((name, args, kwargs))
            return self.returns[name]

        return method

    def called(self) -> list[str]:
        return [name for name, _, _ in self.calls]


def record_service(monkeypatch, factory: str, returns: dict) -> ServiceRecorder:
    """Replace the route-side service factory ``factory`` (e.g. ``_ytd_feature_service``) with a recorder."""
    recorder = ServiceRecorder(returns)
    patch_route_modules(monkeypatch, factory, lambda: recorder)
    return recorder


def route_source(*modules: str) -> str:
    """The source text of the named split modules (all of them when none is named), joined."""
    names = modules or SPLIT_MODULES
    return "\n".join((ROOT / "src" / "server" / f"{short}.py").read_text(encoding="utf-8") for short in names)
