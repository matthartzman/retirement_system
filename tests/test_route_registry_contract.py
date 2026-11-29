"""The route registry (R1128-ARC-02): every planner route states its remote-mode decision and write class where it is
declared, and the allow-list, the CSV-write gate and the generated manifest read those declarations."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from src.server import app, route_registry
from src.server.route_registry import PLAN_WRITE, READ, REMOTE_OK, UNGATED, Refused, route

pytestmark = pytest.mark.contract

ROOT = Path(__file__).resolve().parents[1]
ROUTE_DOMAIN = "test_registry"  # read by route() from the declaring module's globals
MAX_ROUTE_FILE_LINES = 800


def _registered() -> set[tuple[str, str]]:
    return {(m, r.rule) for r in app.url_map.iter_rules() for m in r.methods if m not in {"HEAD", "OPTIONS"}}


def test_every_registered_route_is_declared_and_every_declaration_is_registered():
    assert set(route_registry.declarations()) == _registered()


def test_no_route_module_registers_a_bare_app_route():
    for path in sorted((ROOT / "src" / "server").glob("*.py")):
        if re.search(r"^\s*@app\.route\(", path.read_text(encoding="utf-8"), re.M):
            pytest.fail(f"{path.name} registers a route without route(): its remote decision and write class are unstated")


def test_route_files_stay_under_the_size_limit():
    sizes = {p.name: len(p.read_text(encoding="utf-8").splitlines()) for p in (ROOT / "src" / "server").glob("*_routes.py")}
    assert {name: n for name, n in sizes.items() if n >= MAX_ROUTE_FILE_LINES} == {}


def test_route_manifest_is_generated_from_the_registry():
    sys.path.insert(0, str(ROOT / "tools"))
    try:
        import generate_route_manifest
    finally:
        sys.path.pop(0)
    current = (ROOT / "src" / "server" / "route_manifest.py").read_text(encoding="utf-8").replace("\r\n", "\n")
    assert current == generate_route_manifest.render(), "run python tools/generate_route_manifest.py"


def test_the_decision_and_the_write_class_are_required():
    with pytest.raises(TypeError):
        route("/api/test-registry/missing", methods=["POST"], writes=PLAN_WRITE)
    with pytest.raises(TypeError):
        route("/api/test-registry/missing", methods=["POST"], remote=REMOTE_OK)


@pytest.mark.parametrize("rule,methods,remote,writes", [
    ("/api/test-registry/a", ["GET"], REMOTE_OK, PLAN_WRITE),           # a read cannot be gated
    ("/api/test-registry/b", ["POST"], REMOTE_OK, "write"),              # unknown write class
    ("/api/test-registry/c", ["POST"], "yes", READ),                     # neither REMOTE_OK nor Refused
    ("/api/test-registry/d", ["POST"], Refused(""), READ),               # a refusal needs a reason
    ("/api/sales/test-registry", ["POST"], REMOTE_OK, UNGATED),          # gated area: PLAN_WRITE or READ only
    ("/api/ping", ["GET"], REMOTE_OK, READ),                             # already declared
])
def test_inconsistent_declarations_are_refused_before_registration(rule, methods, remote, writes):
    before = len(app.routes)

    def handler():
        return "never registered"

    with pytest.raises(ValueError):
        route(rule, methods=methods, remote=remote, writes=writes)(handler)
    assert len(app.routes) == before


def test_gate_and_allow_list_follow_the_declarations():
    from src.server import csv_write_gate, remote_allowlist

    for (method, rule), declared in route_registry.declarations().items():
        assert remote_allowlist.route_allowed(method, rule) is declared.remote_allowed
        if declared.plan_write:
            assert declared.writes == PLAN_WRITE and method in csv_write_gate.WRITE_METHODS
    assert remote_allowlist.ALLOWED.isdisjoint(remote_allowlist.REFUSED)
