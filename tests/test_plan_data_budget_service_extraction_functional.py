from src.server import app
from src.server_services import holdings_service
from tests.route_modules import record_service


def test_blank_plan_factory_builds_the_extracted_service():
    from src.server import workbook_routes
    from src.server_services.blank_plan_service import BlankPlanService

    assert isinstance(workbook_routes._blank_plan_feature_service(), BlankPlanService)
    # HTTP-runtime-independence itself is asserted once, for every service
    # module, by the AST-based check in test_service_extraction_functional.py.


def test_routes_delegate_blank_plan_budget_lines_and_liabilities(monkeypatch):
    blank = record_service(monkeypatch, "_blank_plan_feature_service", {"start_blank_payload": ({"success": True}, 200)})
    budget = record_service(monkeypatch, "_spending_budget_feature_service", {
        "budget_lines_payload": ({"success": True, "lines": []}, 200),
        "save_budget_lines_payload": ({"success": True}, 200),
        "budget_lines_defaults_payload": ({"success": True, "lines": []}, 200),
    })
    liabilities = []
    monkeypatch.setattr(holdings_service, "read_liabilities", lambda **kw: liabilities.append("read") or {"content": "a,b\n"})
    monkeypatch.setattr(holdings_service, "save_liabilities", lambda **kw: liabilities.append("save") or {"bytes": 4})
    client = app.test_client()

    assert client.post("/api/plan/blank", json={"ytd_blend_enabled": 0}).status_code == 200
    assert blank.calls == [("start_blank_payload", (), {"ytd_blend_enabled": False})]
    assert client.get("/api/spending/budget-lines").status_code == 200
    assert client.post("/api/spending/budget-lines", json={"lines": []}).status_code == 200
    assert client.get("/api/spending/budget-lines/defaults").status_code == 200
    assert budget.called() == ["budget_lines_payload", "save_budget_lines_payload", "budget_lines_defaults_payload"]
    assert client.get("/api/liabilities").status_code == 200
    assert client.post("/api/liabilities", data="a,b\n").status_code == 200
    assert liabilities == ["read", "save"]


def test_spending_service_owns_budget_line_contracts(tmp_path):
    from src.server_services.spending_service import SpendingService, SpendingServiceContext

    (tmp_path / "input").mkdir()  # a workspace (plan files are only created inside one)
    written = {}

    def read_file(name):
        return None

    def write_file(name, content):
        written[name] = content
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path

    plan = {"Cashflow": {"Spending": {"annual_charitable_giving_high": "1200"}}}  # the plan's rows
    service = SpendingService(SpendingServiceContext(base_dir=tmp_path, read_plan_data_file=read_file, write_plan_data_file=write_file,
                                                     plan_data=lambda: plan))
    payload, status = service.budget_lines_defaults_payload()
    assert status == 200
    assert payload["success"] is True
    assert any(line["category_id"] == "charitable_donations" for line in payload["lines"])

    save_payload, save_status = service.save_budget_lines_payload({"lines": payload["lines"]})
    assert save_status == 200
    assert save_payload["success"] is True
    # Lines persist through the unified budget store (the plan file's spending_budget table,
    # the same one spending_tracker reads for reporting) rather than the legacy
    # budget-lines dataset, so a reload sees the saved line.
    from tests.plan_fixture import plan_dataset_rows
    budget_rows = plan_dataset_rows(tmp_path, "client_spending_budget.csv")
    assert any(r["kind"] == "line" and r["key"] == "charitable_donations" for r in budget_rows)
    reload_payload, reload_status = service.budget_lines_payload()
    assert reload_status == 200
    assert any(line["category_id"] == "charitable_donations" and line["amount_per_year"] for line in reload_payload["lines"])


def _blank_service(tmp_path, events, written, blank_calls, blank_rows=lambda **kw: 3):
    from src.server_services.blank_plan_service import BlankPlanService, BlankPlanServiceContext

    db = tmp_path / "retirement_system_v10.db"
    db.write_bytes(b"sqlite placeholder")
    plan = tmp_path / "plan.rpx"
    plan.write_bytes(b"plan placeholder")

    def write(name, content):
        written[name] = content
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path

    def blank_plan_rows(**kwargs):
        blank_calls.append(kwargs)
        return blank_rows(**kwargs)

    return BlankPlanService(BlankPlanServiceContext(
        plan_db=lambda: plan,
        read_plan_data_file=lambda name: "account,symbol\n" if name == "client_holdings.csv" else None,
        write_plan_data_file=write,
        make_blank_plan_files=lambda: {"client_holdings.csv": "account,symbol\n"},
        blank_plan_rows=blank_plan_rows,
        ensure_user_ui_plan_data_rows=lambda: None,
        audit=lambda event, details=None: events.append((event, details or {})),
    ))


def test_blank_plan_service_blank_backup_and_write_callbacks(tmp_path):
    events, written, blank_calls = [], {}, []
    service = _blank_service(tmp_path, events, written, blank_calls)

    payload, status = service.start_blank_payload()
    assert status == 200
    assert payload["success"] is True and payload["plan_values_cleared"] == 3
    assert written == {"client_holdings.csv": "account,symbol\n"}
    assert blank_calls == [{"ytd_blend_enabled": None}]
    # the plan file (its rows and dataset tables) is backed up first; the legacy database is not touched
    assert any(event == "blank_plan_backup" for event, _ in events)
    assert list(tmp_path.glob("plan.rpx.before_blank_*")) and not list(tmp_path.glob("retirement_system_v10.db.before_blank_*"))


def test_start_blank_payload_passes_the_ytd_blend_choice_to_the_plan_rows(tmp_path):
    """'Start New Plan' can carry an explicit real-actuals blend choice into the freshly blanked
    plan rows (blanking clears every value, including this flag, to an implicit-default-True blank)."""
    events, written, blank_calls = [], {}, []
    service = _blank_service(tmp_path, events, written, blank_calls)

    assert service.start_blank_payload(ytd_blend_enabled=False)[1] == 200
    assert service.start_blank_payload(ytd_blend_enabled=True)[1] == 200
    # No choice supplied (no live YTD data, prompt never fired): the blanked value is left alone;
    # the data_io.py parser defaults it to True.
    assert service.start_blank_payload(ytd_blend_enabled=None)[1] == 200
    assert blank_calls == [{"ytd_blend_enabled": False}, {"ytd_blend_enabled": True}, {"ytd_blend_enabled": None}]
    assert [e for e, _ in events if e == "blank_plan_ytd_blend_choice"] == ["blank_plan_ytd_blend_choice"] * 2
