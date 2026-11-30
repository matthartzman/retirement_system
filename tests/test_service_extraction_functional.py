from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SERVICE_DIR = ROOT / "src" / "server_services"


def _imports_for(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    imports: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
    return imports


def test_feature_services_are_http_runtime_independent():
    offenders = []
    for path in SERVICE_DIR.glob("*.py"):
        if path.name == "__init__.py":
            continue
        text = path.read_text(encoding="utf-8")
        for imported in _imports_for(path):
            root = imported.split(".", 1)[0]
            if root in {"flask", "werkzeug"} or imported.startswith("src.http_runtime") or imported.startswith("..http_runtime"):
                offenders.append(f"{path.relative_to(ROOT)} imports {imported}")
        for forbidden in ["jsonify(", "request.", "@app.route", "send_file(", "send_from_directory("]:
            if forbidden in text:
                offenders.append(f"{path.relative_to(ROOT)} contains HTTP adapter token {forbidden}")
    assert offenders == []


class _Stub:
    """Stands in for one service function: records each call, returns ``result``."""

    def __init__(self, result):
        self.result = result
        self.calls: list[tuple[tuple, dict]] = []

    def __call__(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return self.result


def _stub(monkeypatch, module, name: str, result) -> _Stub:
    """Replace ``module.name`` (which must exist) with a recording stub."""
    stub = _Stub(result)
    monkeypatch.setattr(module, name, stub)
    return stub


def _client():
    from src.server import app

    return app.test_client()


_ADMIN = {"X-User-Role": "admin"}


# Each extracted service/route pair is checked by calling the route with the service replaced by a recorder:
# the route must hand the request to the service. That also proves the old inline code is gone from the route,
# so the former "route_forbids" text checks are not repeated. HTTP-runtime-independence of every service module
# stays a source gate (test_feature_services_are_http_runtime_independent above).


def test_base_admin_build_and_forms_routes_delegate_to_their_services(monkeypatch):
    from src.server_services import admin_service, base_service, build_service, plan_forms_service

    stubs = {
        "/api/ping": _stub(monkeypatch, base_service, "ping_payload", {"success": True}),
        "/api/prefs": _stub(monkeypatch, base_service, "read_prefs", {"success": True, "prefs": {}}),
        "/api/runtime": _stub(monkeypatch, base_service, "runtime_payload", {"success": True}),
        "/api/admin/diagnostics": _stub(monkeypatch, admin_service, "diagnostics_payload", {"success": True}),
        "/api/plan/engine-assumptions": _stub(monkeypatch, admin_service, "engine_assumptions_payload", {"success": True}),
        "/api/admin/csv-backup": _stub(monkeypatch, admin_service, "build_csv_backup_zip", (b"PK", "backup.zip")),
        "/api/build/preflight": _stub(monkeypatch, build_service, "build_preflight_payload", {"blockers": []}),
        "/api/summary": _stub(monkeypatch, build_service, "read_summary_payload", ({"success": True}, 200)),
        "/api/plan/forms": _stub(monkeypatch, plan_forms_service, "get_forms_payload", {"success": True}),
    }
    client = _client()
    for path, stub in stubs.items():
        assert client.get(path, headers=_ADMIN).status_code == 200, path
        assert len(stub.calls) == 1, path


def test_report_routes_delegate_to_the_report_service(monkeypatch):
    from src.server_services import report_service

    detailed = _stub(monkeypatch, report_service, "detailed_results_payload", ({"success": True}, 200))
    history = _stub(monkeypatch, report_service, "read_history_payload", ({"success": True, "history": []}, 200))
    append = _stub(monkeypatch, report_service, "append_history_payload", ({"success": True}, 200))
    local_file = _stub(monkeypatch, report_service, "local_output_file_payload", ({"success": False, "error": "missing"}, 404))
    artifact = _stub(monkeypatch, report_service, "downloadable_artifact", ({"success": False, "error": "missing"}, 404))
    client = _client()

    assert client.get("/api/detailed-results?index=1").status_code == 200
    assert detailed.calls[0][1]["mode"] == "index"
    assert client.get("/api/detailed-results?sheet=Cash").status_code == 200
    assert detailed.calls[1][1]["mode"] == "sheet" and detailed.calls[1][1]["sheet_name"] == "Cash"
    assert client.get("/api/history").status_code == 200 and len(history.calls) == 1
    assert client.post("/api/history", json={"note": "n"}).status_code == 200
    assert append.calls[0][0][1] == {"note": "n"}
    assert client.get("/files/report.txt").status_code == 404
    assert local_file.calls[0][0][1] == "report.txt"
    assert client.get("/api/xlsx").status_code == 404
    assert artifact.calls[0][0][0] == "retirement_plan.xlsx"


def test_spending_routes_delegate_to_the_spending_service(monkeypatch):
    from src.server import spending_routes
    from src.server_services import spending_service
    from tests.route_modules import record_service

    assert isinstance(spending_routes._spending_feature_service(), spending_service.SpendingService)
    ok = ({"success": True}, 200)
    svc = record_service(monkeypatch, "_spending_feature_service", {
        "dashboard_payload": ok, "taxonomy_payload": ok, "load_actuals_payload": ok,
        "unified_budget_payload": ok, "save_unified_budget_payload": ok,
    })
    client = _client()
    assert client.get("/api/spending/dashboard?year=2026").status_code == 200
    assert client.get("/api/spending/taxonomy").status_code == 200
    assert client.post("/api/spending/budget/load-actuals", json={}).status_code == 200
    assert client.get("/api/spending/budget").status_code == 200
    assert client.post("/api/spending/budget", json={"lines": []}).status_code == 200
    assert svc.called() == [
        "dashboard_payload", "taxonomy_payload", "load_actuals_payload",
        "unified_budget_payload", "save_unified_budget_payload",
    ]
    assert svc.calls[0][1] == (2026,)
    assert svc.calls[4][1] == ({"lines": []},)


def test_config_routes_delegate_to_the_config_service(monkeypatch):
    from src.server import plan_config_routes
    from src.server_services import config_service
    from tests.route_modules import record_service

    assert isinstance(plan_config_routes._config_feature_service(), config_service.ConfigService)
    ok = ({"success": True}, 200)
    svc = record_service(monkeypatch, "_config_feature_service", {
        "config_backends_payload": ok, "config_rows_payload": ok,
        "allocation_preview_payload": ok, "update_config_rows_payload": ok,
    })
    client = _client()
    assert client.get("/api/config/backends").status_code == 200
    assert client.get("/api/config/rows").status_code == 200
    assert client.post("/api/allocation-preview", json={"risk": "x"}).status_code == 200
    assert client.post("/api/config/rows", json={"updates": []}).status_code == 200
    assert svc.called() == [
        "config_backends_payload", "config_rows_payload", "allocation_preview_payload", "update_config_rows_payload",
    ]
    assert svc.calls[2][1] == ({"risk": "x"},)
    assert svc.calls[3][1] == ({"updates": []},) and "allow_csv_write" in svc.calls[3][2]


def test_pricing_and_drift_routes_delegate_to_their_services(monkeypatch):
    from src.server import pricing_routes
    from src.server_services import portfolio_service, pricing_service
    from tests.route_modules import ServiceRecorder

    assert isinstance(pricing_routes._PRICE_SYMBOL_TESTS, pricing_service.PriceSymbolTestRegistry)
    single = _stub(monkeypatch, pricing_service, "single_symbol_test_payload", ({"success": True}, 200))
    jobs = ServiceRecorder({"start_payload": ({"job_id": "j1"}, 200), "status_payload": ({"status": "done"}, 200)})
    monkeypatch.setattr(pricing_routes, "_PRICE_SYMBOL_TESTS", jobs)
    drift = _stub(monkeypatch, portfolio_service, "drift_payload", {"success": True, "returncode": 0})
    client = _client()

    assert client.post("/api/prices/test-symbol", json={"symbol": "VTI"}).status_code == 200
    assert single.calls[0][0][0] == {"symbol": "VTI"}
    assert client.post("/api/prices/test-symbol/start", json={"symbol": "VTI"}).status_code == 200
    assert client.get("/api/prices/test-symbol/status/j1").status_code == 200
    assert jobs.called() == ["start_payload", "status_payload"] and jobs.calls[1][1] == ("j1",)
    drift_response = client.get("/api/portfolio/drift")
    assert len(drift.calls) == 1
    assert drift_response.get_json() == {"success": True}  # the route drops the subprocess return code


def test_housing_state_estimate_route_delegates_to_the_pure_estimate(monkeypatch):
    from src.housing import pricing as housing_pricing
    from src.server_services import strategy_asset_service

    # ARC-002: the pure estimate lives in src.housing.pricing; the service re-exports it.
    assert strategy_asset_service.housing_state_estimate_payload is housing_pricing.housing_state_estimate_payload
    stub = _stub(monkeypatch, strategy_asset_service, "housing_state_estimate_payload", ({"success": True}, 200))
    assert _client().post("/api/housing/state-estimate", json={"state": "IL"}).status_code == 200
    assert stub.calls[0][0][0] == {"state": "IL"}
    # The estimate itself is tested by behaviour in test_pricing_housing_service_extraction_functional.py.


def test_secret_and_status_routes_delegate_to_their_services(monkeypatch):
    from src.server import runtime_routes
    from src.server_services import base_service, secret_service
    from tests.route_modules import patch_route_modules

    audits = []
    patch_route_modules(monkeypatch, "_audit", lambda event, payload=None: audits.append(event))
    secret = _stub(monkeypatch, secret_service, "set_secret_payload", ({"success": True, "name": "K"}, 200))
    status = _stub(monkeypatch, base_service, "status_payload", {"success": True})
    client = _client()

    assert client.post("/api/secrets", json={"name": "K", "value": "v"}, headers=_ADMIN).status_code == 200
    assert secret.calls[0][0][0] == {"name": "K", "value": "v"}
    assert secret.calls[0][1]["set_secret_fn"] is runtime_routes._set_secret_value
    assert "secret_set" in audits
    assert client.get("/api/status").status_code == 200 and len(status.calls) == 1


def test_secret_service_requires_name_and_value():
    from src.server_services import secret_service

    stored = []
    payload, status = secret_service.set_secret_payload({"name": "K"}, workspace_id="w", set_secret_fn=lambda *a, **k: stored.append(a))
    assert (status, payload["error"]) == (400, "name and value are required") and stored == []
    payload, status = secret_service.set_secret_payload({"name": "K", "value": "v"}, workspace_id="w", set_secret_fn=lambda *a, **k: stored.append(a))
    assert status == 200 and stored == [("K", "v")]


def test_status_payload_reports_its_feature_flags(tmp_path):
    from types import SimpleNamespace

    from src.server_services import base_service

    payload = base_service.status_payload(version="v", cfg=SimpleNamespace(app_mode="LOCAL"), base_dir=tmp_path, output_dir=tmp_path)
    assert payload["features"]["json_yaml_config"] is True
    assert payload["features"]["portfolio_drift_analysis"] is True


def test_demo_plan_routes_delegate_to_the_demo_plan_service(monkeypatch):
    from src.server import plan_routes
    from src.server_services import demo_plan_service
    from tests.route_modules import record_service

    assert isinstance(plan_routes._demo_plan_feature_service(), demo_plan_service.DemoPlanService)
    svc = record_service(monkeypatch, "_demo_plan_feature_service", {
        "status_payload": {"success": True, "demo": False},
        "open_demo_payload": {"success": True},
        "exit_demo_payload": {"success": True},
    })
    client = _client()
    assert client.get("/api/plan/demo-status").get_json() == {"success": True, "demo": False}
    assert client.post("/api/plan/open-demo", json={}).status_code == 200
    assert client.post("/api/plan/exit-demo", json={}).status_code == 200
    assert svc.called() == ["status_payload", "open_demo_payload", "exit_demo_payload"]


def test_service_unit_payloads_are_plain_data(tmp_path):
    from src.server_services import admin_service, base_service, build_service

    prefs = base_service.read_prefs(tmp_path)
    assert prefs == {"success": True, "prefs": {}}
    payload, status = base_service.save_prefs(tmp_path, {"theme": "dark"})
    assert status == 200 and payload["success"] is True
    assert base_service.read_prefs(tmp_path)["prefs"] == {"theme": "dark"}  # WP8.3: stored in app.db
    assert not (tmp_path / "data" / "prefs.json").exists()

    from src.system_config import set_system_settings
    app_db = tmp_path / "app.db"
    set_system_settings({("A", "B", "C"): "D"}, app_db)
    rows = admin_service.system_config_payload(app_db)["rows"]
    assert ["A", "B", "C", "D", "", ""] in rows
    assert rows[0][:4] == ["section", "subsection", "label", "value"]

    meta = build_service.file_meta(app_db)
    assert meta["exists"] is True and meta["bytes"] > 0


def test_stdlib_route_smoke_after_service_extraction():
    from src.server import create_app

    client = create_app().test_client()
    ping = client.get("/api/ping", headers={"X-User-Role": "admin"})
    assert ping.status_code == 200
    assert ping.get_json()["success"] is True

    prefs = client.get("/api/prefs", headers={"X-User-Role": "admin"})
    assert prefs.status_code == 200
    assert prefs.get_json()["success"] is True

    engine = client.get("/api/plan/engine-assumptions", headers={"X-User-Role": "admin"})
    assert engine.status_code == 200
    assert engine.get_json()["rows"][0][:3] == ["section", "subsection", "label"]


def test_auth_session_and_login_return_csrf_token():
    from src.server import create_app

    client = create_app().test_client()

    session = client.get("/api/auth/session")
    assert session.status_code == 200
    session_payload = session.get_json()
    assert session_payload["success"] is True
    assert session_payload["authenticated"] is True
    assert session_payload["csrf_token"]

    login = client.post("/api/auth/login")
    assert login.status_code == 200
    login_payload = login.get_json()
    assert login_payload["success"] is True
    assert login_payload["csrf_token"]


def test_admin_csv_backup_zip_is_the_plan_set_export(tmp_path, monkeypatch):
    import io
    import zipfile

    from src.active_plan import PLAN_DB_ENV, active_plan_store
    from src.server_services import admin_service

    monkeypatch.setenv(PLAN_DB_ENV, str(tmp_path / "plan.rpx"))
    with active_plan_store():  # creates the empty plan file
        pass
    data, name = admin_service.build_csv_backup_zip(tmp_path)
    assert name.startswith("plan_data_csv_backup_") and name.endswith(".zip")
    assert "manifest.json" in zipfile.ZipFile(io.BytesIO(data)).namelist()


def test_admin_csv_backup_route_returns_zip_attachment():
    from src.server import create_app

    client = create_app().test_client()
    resp = client.get("/api/admin/csv-backup", headers={"X-User-Role": "admin"})
    assert resp.status_code == 200
    assert resp.content_type.startswith("application/zip")
    assert "attachment" in resp.headers.get("Content-Disposition", "")
    assert resp.headers.get("Content-Disposition", "").endswith('.zip"')
