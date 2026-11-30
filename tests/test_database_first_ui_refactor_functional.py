"""Database-first workflow: server side.

The nav groups, the page's primary buttons, the System Configuration panel and the build's
saved-snapshot request run against the real dashboard modules in
tests/frontend/database_first_workflow.test.mjs.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_system_configuration_route_hands_off_to_the_admin_app(monkeypatch):
    from src.server import admin_routes, app

    monkeypatch.setattr(admin_routes, "_admin_app_running", lambda: False)
    response = app.test_client().get("/system-configuration", headers={"X-User-Role": "admin"})
    assert response.status_code == 200
    page = response.get_data(as_text=True)
    assert "Admin app" in page
    assert "removed-client-registry" not in page


def test_sqlite_remains_configured_source_of_truth():
    from src.system_config import load_system_config, system_setting
    assert system_setting(load_system_config(ROOT / "no_such_app.db"), "Runtime", "config_backend") == "SQLITE"


def test_results_explorer_uses_simplified_categories():
    from src.results_model import _categories_from_pages

    pages = [
        {"name": "Monte Carlo"},
        {"name": "Roth Conversion Optimizer"},
        {"name": "Cash Flow"},
        {"name": "Assumption Registry"},
    ]
    names = [c["name"] for c in _categories_from_pages(pages)]
    assert names == ["Reports", "Strategy", "Stress Tests", "System Configuration"]


def test_build_endpoints_reject_direct_csv_payloads():
    from src.server import app

    client = app.test_client()
    for path in ("/api/build", "/api/build/start"):
        for body in ({"csv_content": "a,b"}, {"plan_data_files": {"client_data.csv": "a,b"}}):
            payload = client.post(path, json=body, headers={"X-User-Role": "admin"}).get_json()
            assert payload["success"] is False
            assert payload["error"].startswith("Direct CSV payloads are no longer accepted by the build endpoint"), path
