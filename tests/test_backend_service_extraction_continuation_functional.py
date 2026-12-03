from pathlib import Path

from src.active_plan import read_build_results, write_build_results
from src.build_snapshot import make_build_snapshot
from src.server import app
from src.server_services import build_job_service, plan_file_service, ytd_service
from tests.route_modules import record_service


def test_route_factories_build_the_extracted_services():
    from src.server import route_helpers

    assert isinstance(route_helpers._ytd_feature_service(), ytd_service.YtdService)
    assert isinstance(route_helpers._plan_file_feature_service(), plan_file_service.PlanFileService)
    # HTTP-runtime-independence itself is asserted once, for every service
    # module, by the AST-based check in test_service_extraction_functional.py.


def test_ytd_routes_delegate_to_the_ytd_service(monkeypatch):
    svc = record_service(monkeypatch, "_ytd_feature_service", {
        "status_payload": {"success": True},
        "upload_transactions": ({"success": True}, 200),
        "bulk_save_transactions": {"success": True},
    })
    client = app.test_client()
    assert client.get("/api/ytd/status?period=2026").status_code == 200
    assert client.post("/api/ytd/transactions/upload", json={"rows": []}).status_code == 200
    assert client.put("/api/ytd/transactions/bulk", json={"rows": []}).status_code == 200
    assert svc.called() == ["status_payload", "upload_transactions", "bulk_save_transactions"]
    assert svc.calls[0][2] == {"period": "2026"}


def test_plan_routes_delegate_snapshots_to_the_plan_file_service(monkeypatch):
    svc = record_service(monkeypatch, "_plan_file_feature_service", {
        "exit_snapshot": {"success": True},
        "snapshot_compare_payload": ({"schema": "plan_snapshot_compare_v1"}, 200),
        "snapshot_restore_payload": ({"schema": "plan_snapshot_restore_v1"}, 200),
    })
    client = app.test_client()
    assert client.post("/api/plan/exit-snapshot", json={}).status_code == 200
    assert client.post("/api/plan/snapshot/compare", json={}).status_code == 200
    assert client.post("/api/plan/snapshot/restore", json={"backup_suffix": "x"}).status_code == 200
    assert svc.called() == ["exit_snapshot", "snapshot_compare_payload", "snapshot_restore_payload"]
    assert svc.calls[2][1] == ({"backup_suffix": "x"},)


def test_load_file_refuses_a_missing_saved_plan_and_audits_a_load(tmp_path, monkeypatch):
    from src import active_plan, plan_registry
    from src.server_services.plan_file_service import PlanFileService, PlanFileServiceContext

    # Load Saved Plan makes the loaded file the workspace's active plan. In a workspace of its own,
    # or every later test on this worker reads this one-row file as the plan.
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(tmp_path))
    monkeypatch.delenv(active_plan.PLAN_DB_ENV, raising=False)
    monkeypatch.delenv("RETIREMENT_SYSTEM_APP_DB", raising=False)
    plan_registry.invalidate()

    active, saved, audits = tmp_path / "plan.rpx", tmp_path / "saved.rpx", []
    _make_db(active, "active")
    service = PlanFileService(PlanFileServiceContext(plan_db=lambda: active, audit=lambda e, p: audits.append(e)))
    missing = service.load_file({"path": str(tmp_path / "nope.rpx")})
    assert missing == {"success": False, "error": "Saved plan file not found"}
    _make_db(saved, "saved")
    assert service.load_file({"path": str(saved)})["success"] is True
    assert "plan_loaded_file" in audits
    # Backup, WAL checkpoint and -wal/-shm clean-up are covered by behaviour in
    # test_replace_active_db_and_atomic_writes_regression.py.


def _make_db(path: Path, marker: str) -> None:
    """A plan file (``PlanStore``) holding one marker row: snapshots and Load operate on it."""
    from src.stores import PlanStore

    path.parent.mkdir(parents=True, exist_ok=True)
    with PlanStore.open(path) as store:
        store.set_value("Marker", "", "value", marker)


def test_plan_file_service_owns_snapshot_compare_and_restore(tmp_path):
    from src.server_services.plan_file_service import PlanFileService, PlanFileServiceContext

    active_db = tmp_path / "plan.rpx"
    source_db = tmp_path / "snapshot_source.rpx"
    output = tmp_path / "output"
    audits = []
    _make_db(active_db, "active")
    _make_db(source_db, "snapshot")
    snapshot = make_build_snapshot(output, build_id="phase3", sqlite_db_path=source_db, output_files=[])
    write_build_results("phase3", path=active_db, snapshot=snapshot)

    service = PlanFileService(PlanFileServiceContext(
        plan_db=lambda: active_db,
        audit=lambda event, payload: audits.append((event, payload)),
        output_dir=lambda: output,
    ))

    compare, compare_status = service.snapshot_compare_payload({})
    assert compare_status == 200
    assert compare["schema"] == "plan_snapshot_compare_v1"
    assert compare["database_matches"] is False

    restored, restore_status = service.snapshot_restore_payload({"backup_suffix": "phase3"})
    assert restore_status == 200
    assert restored["schema"] == "plan_snapshot_restore_v1"
    assert Path(restored["backup_database"]).exists()
    from src.stores import PlanStore

    with PlanStore.open(active_db, create=False, readonly=True) as store:
        assert store.sectioned_data()["Marker"][""]["value"] == "snapshot"
    assert read_build_results(path=active_db)["build_id"] == "phase3"  # the build results are carried over
    assert audits and audits[-1][0] == "plan_snapshot_restored"


def test_workbook_routes_keep_a_thin_build_job_adapter(monkeypatch, tmp_path):
    from src.server import workbook_routes

    registry = workbook_routes._BUILD_JOBS
    assert isinstance(registry, build_job_service.BuildJobRegistry)
    seen = {}
    monkeypatch.setattr(build_job_service, "run_build_progress_job", lambda **kw: seen.update(kw))
    workbook_routes._run_build_progress_job("job-1", "ws", "client", {}, tmp_path, 0.0, 0.0, 60, False)
    assert seen["registry"] is registry and seen["job_id"] == "job-1"

    registry.create("job-2", created_at=0.0)
    pruned = []
    monkeypatch.setattr(registry, "prune_older_than", lambda age: pruned.append(age))
    assert app.test_client().get("/api/build/progress/job-2").status_code == 200
    assert pruned == [3600]
