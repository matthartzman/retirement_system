from pathlib import Path


def read(path: str) -> str:
    return Path(path).read_text(encoding="utf-8")


# The "service exists" + "routes delegate" checks that used to live here are
# generalized (system review 2026-07-21, Q6) into SERVICE_ROUTE_PAIRS in
# test_service_extraction_functional.py, alongside every other extracted service's
# equivalent pair. Only this file's manifest/packaging test remains.


def test_manifest_contracts_and_packaging_include_new_services():
    from src.api_contracts import contract_summary
    from src.server.route_manifest import ROUTE_MODULES

    # route_manifest.py is generated from the route registry, grouped by each module's ROUTE_DOMAIN (R1128-ARC-02)
    routes = {rule for rules in ROUTE_MODULES.values() for rule in rules}
    assert {"/api/portfolio/drift", "/api/secrets"} <= routes
    schemas = {(c["route"], c["method"]): c["schema"] for c in contract_summary()}
    assert schemas[("/api/portfolio/drift", "GET")] == "portfolio_drift_v1"
    assert schemas[("/api/secrets", "POST")] == "secret_set_v1"
    assert schemas[("/api/status", "GET")] == "runtime_status_v1"
    # The packaging tools list the service files by name (tools/, not app source).
    package = read("tools/build_release_package.py")
    validator = read("tools/validate_clean_overlay.py")
    assert "portfolio_service.py" in package
    assert "secret_service.py" in package
    assert "portfolio_service.py" in validator
    assert "secret_service.py" in validator
