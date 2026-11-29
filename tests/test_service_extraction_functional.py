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


def test_route_adapters_delegate_migrated_families_to_services():
    expected = {
        ROOT / "src" / "server" / "base_routes.py": ["base_service.ping_payload", "base_service.read_prefs", "base_service.runtime_payload"],
        ROOT / "src" / "server" / "admin_routes.py": ["admin_service.build_csv_backup_zip", "admin_service.engine_assumptions_payload", "admin_service.diagnostics_payload"],
        ROOT / "src" / "server" / "workbook_routes.py": ["build_service.build_preflight_payload"],
        ROOT / "src" / "server" / "runtime_routes.py": ["build_service.read_summary_payload"],
        ROOT / "src" / "server" / "plan_config_routes.py": ["plan_forms_service.get_forms_payload"],
    }
    missing = []
    for path, tokens in expected.items():
        text = path.read_text(encoding="utf-8")
        missing.extend(f"{path.relative_to(ROOT)} missing {token}" for token in tokens if token not in text)
    assert missing == []


# Q6 (system review 2026-07-21): test_153/154/157/158/159 each repeated an
# identical "service exists + routes delegate" template per service/route
# pair -- and each said so in its own comment, since HTTP-runtime-independence
# is already covered once, for every service module, by
# test_feature_services_are_http_runtime_independent() above. This table
# generalizes that pattern across every extracted service/route pair in one
# place; each source file kept only its genuine behavior tests (instantiating
# the service and asserting real outputs) plus any registry/manifest checks,
# which are a different concern this table doesn't cover.
SERVICE_ROUTE_PAIRS = [
    {
        "service": "src/server_services/report_service.py",
        "route": "src/server/workbook_routes.py",
        "service_defines": ["def detailed_results_payload", "def downloadable_artifact", "def read_history_payload", "def append_history_payload", "def local_output_file_payload"],
        "route_calls": ["report_service.detailed_results_payload(", "report_service.downloadable_artifact(", "report_service.read_history_payload(", "report_service.append_history_payload(", "report_service.local_output_file_payload("],
        "route_forbids": ["def _history_path", "workbook_detailed_results", "workbook_detailed_index", "workbook_detailed_sheet"],
    },
    {
        "service": "src/server_services/spending_service.py",
        "route": "src/server/spending_routes.py",
        "service_defines": ["class SpendingService", "SpendingServiceContext", "def load_actuals_payload", "def unified_budget_payload", "def category_create_payload", "def alias_add_payload"],
        "route_calls": ["def _spending_feature_service()", "SpendingServiceContext", ".dashboard_payload(", ".taxonomy_payload()", ".load_actuals_payload()", ".save_unified_budget_payload("],
        "route_forbids": ["spending_tracker as st", "def _core_spending_from_plan", 'st.save_taxonomy_category(BASE_DIR', 'st.spending_summary_taxonomy(BASE_DIR'],
    },
    {
        "service": "src/server_services/config_service.py",
        "route": "src/server/plan_config_routes.py",
        "service_defines": ["class ConfigService", "ConfigServiceContext", "def config_rows_payload", "def update_config_rows_payload", "def allocation_preview_payload"],
        "route_calls": ["def _config_feature_service()", "ConfigServiceContext", ".config_backends_payload()", ".config_rows_payload()", ".allocation_preview_payload(", ".update_config_rows_payload("],
        "route_forbids": ["compute_optimal_allocation", 'row_map = {int(e["row_index"])', "Plan Data validation failed"],
    },
    {
        "service": "src/server_services/pricing_service.py",
        "route": "src/server/pricing_routes.py",
        "service_defines": ["class PriceSymbolTestRegistry", "def single_symbol_test_payload", "threading.Thread", "uuid.uuid4", "traceback.format_exc"],
        "route_calls": ["PriceSymbolTestRegistry()", "single_symbol_test_payload(", ".status_payload(job_id)"],
        "route_forbids": ["threading.Lock", "uuid.uuid4", "traceback.format_exc", "_PRICE_TEST_JOBS"],
    },
    {
        "service": "src/housing/pricing.py",  # ARC-002: the pure estimate moved out of server_services
        "route": "src/server/housing_routes.py",
        "service_defines": ["def housing_state_estimate_payload", "STATE_ESTIMATES", "population_size", "city_multipliers"],
        "route_calls": ["housing_state_estimate_payload("],
        "route_forbids": ["STATE_ESTIMATES"],
    },
    {
        "service": "src/server_services/portfolio_service.py",
        "route": "src/server/pricing_routes.py",
        "service_defines": ["def drift_payload", 'tools" / "analyze_drift.py', "subprocess.run"],
        "route_calls": ["def portfolio_drift", "portfolio_service.drift_payload("],
        "route_forbids": ['tools" / "analyze_drift.py', "portfolio_drift.json"],
    },
    {
        "service": "src/server_services/secret_service.py",
        "route": "src/server/runtime_routes.py",
        "service_defines": ["def set_secret_payload", "name and value are required", "set_secret_fn(name, value"],
        "route_calls": ["def set_secret_route", "secret_service.set_secret_payload(", '_audit("secret_set"'],
        "route_forbids": ["name and value are required"],
    },
    {
        "service": "src/server_services/base_service.py",
        "route": "src/server/runtime_routes.py",
        "service_defines": ["def status_payload", "portfolio_drift_analysis", "json_yaml_config"],
        "route_calls": ["base_service.status_payload("],
        "route_forbids": ['"portfolio_drift_analysis": True'],
    },
    {
        "service": "src/server_services/demo_plan_service.py",
        "route": "src/server/plan_routes.py",
        "service_defines": ["class DemoPlanService", "DemoPlanServiceContext", "def status_payload", "def open_demo_payload", "def exit_demo_payload"],
        "route_calls": ["def _demo_plan_feature_service()", "DemoPlanServiceContext", ".status_payload()", ".open_demo_payload()", ".exit_demo_payload()"],
        "route_forbids": [],
    },
]


def test_extracted_service_route_pairs_delegate_and_stay_runtime_independent():
    problems = []
    for pair in SERVICE_ROUTE_PAIRS:
        service_text = (ROOT / pair["service"]).read_text(encoding="utf-8")
        route_text = (ROOT / pair["route"]).read_text(encoding="utf-8")
        for token in pair["service_defines"]:
            if token not in service_text:
                problems.append(f"{pair['service']} missing {token!r}")
        for token in pair["route_calls"]:
            if token not in route_text:
                problems.append(f"{pair['route']} missing call {token!r} for {pair['service']}")
        for token in pair["route_forbids"]:
            if token in route_text:
                problems.append(f"{pair['route']} still contains {token!r} that should have moved into {pair['service']}")
    assert problems == []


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
