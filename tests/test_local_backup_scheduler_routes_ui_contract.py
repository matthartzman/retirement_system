"""Local backup scheduler: the routes are registered and the contract is documented.

The Settings card, the run-only-when-due rule and the save/build triggers are run against the real
frontend functions in tests/frontend/local_backups_card.test.mjs.
"""
from __future__ import annotations

from pathlib import Path

from src.server import route_registry

ROOT = Path(__file__).resolve().parents[1]


def read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_backup_api_routes_are_registered_in_the_plan_routes() -> None:
    declared = route_registry.declarations()
    for method, rule in (("GET", "/api/plan/backups"), ("POST", "/api/plan/backups/run")):
        decl = declared.get((method, rule))
        assert decl is not None, f"{method} {rule} is not registered"
        assert decl.module.endswith("plan_routes")
    assert any(rule == "/api/plan/backups/config" for _method, rule in declared)


def test_backup_contract_is_documented() -> None:
    api = read("documentation/DESIGN.md")
    changelog = read("documentation/reference/GOLDEN_MASTER_CHANGELOG.md")
    assert "local_backup_scheduler_v1" in api
    assert "/api/plan/backups/run" in api
    assert "# v11 local backup scheduler" in changelog
