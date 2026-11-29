"""R1128-ARC-03: the legacy ``retirement_system_v10.db`` moves into ``app.db`` once at startup.

Every test builds a synthetic legacy database in its own temp dir; nothing here resolves the
install's ``local_state/``. The migration backs the legacy file up first, copies the rows,
checks they all arrived, records the move in ``app.db``, never writes the legacy file, and runs
only once. The app itself no longer reads the legacy file: the backups and the store reads
work with no legacy file present.
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, UTC

import pytest

from src import legacy_store_migration as lsm
from src import local_store
from src.portfolio_analytics import load_latest_snapshots, pricing_freeze_status
from src.server import app
from src.stores import AppStore
from tests.plan_fixture import make_plan

NOW = datetime(2026, 11, 29, 12, 0, 0, tzinfo=UTC)
HEADERS = {"X-User-Role": "admin"}


def _legacy(path):
    con = sqlite3.connect(path)
    con.executescript("""
    CREATE TABLE kpi_snapshots(snapshot_id TEXT PRIMARY KEY, created_at TEXT NOT NULL, build_id TEXT,
        probability_of_success REAL, kpi_json TEXT NOT NULL);
    INSERT INTO kpi_snapshots VALUES('k1','2026-08-04T00:00:00Z','b1',0.9,'{"probability_of_success":0.9}');
    INSERT INTO kpi_snapshots VALUES('k2','2026-08-05T00:00:00Z','b2',0.8,'{"probability_of_success":0.8}');
    CREATE TABLE price_snapshots(snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT, workspace_id TEXT, symbol TEXT,
        price REAL, source TEXT, status TEXT, as_of TEXT);
    INSERT INTO price_snapshots(workspace_id,symbol,price,source,status,as_of) VALUES('local','VTI',250.0,'cache','OK','2026-08-01');
    CREATE TABLE pricing_snapshot_freezes(workspace_id TEXT PRIMARY KEY, active INTEGER, frozen_at TEXT, source TEXT, snapshot_json TEXT);
    INSERT INTO pricing_snapshot_freezes VALUES('local',1,'2026-08-02','x','{"symbols":{"VTI":{"price":250.0}}}');
    CREATE TABLE local_settings(key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at TEXT NOT NULL);
    INSERT INTO local_settings VALUES('plan_data_schema_version','7','2026-08-01');
    CREATE TABLE build_events(event_id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT, build_id TEXT, stage TEXT, event_type TEXT, detail_json TEXT);
    INSERT INTO build_events(created_at,build_id,stage,event_type,detail_json) VALUES('2026-08-01','b1','s','e','{}');
    INSERT INTO build_events(created_at,build_id,stage,event_type,detail_json) VALUES('2026-08-02','b2','s','e','{}');
    CREATE TABLE client_files(file_name TEXT PRIMARY KEY, content TEXT NOT NULL);
    INSERT INTO client_files VALUES('client_holdings.csv','account,symbol\nA,VTI\n');
    """)
    con.commit()
    con.close()


def _count(db, table):
    con = sqlite3.connect(db)
    try:
        return con.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
    finally:
        con.close()


@pytest.fixture
def state(tmp_path):
    local = tmp_path / "local_state"
    local.mkdir()
    legacy = local / lsm.LEGACY_DB_NAME
    _legacy(legacy)
    return local / "app.db", legacy


def test_rows_arrive_counts_match_backup_exists_and_legacy_file_is_untouched(state):
    app_db, legacy = state
    before = legacy.read_bytes()

    out = lsm.migrate_legacy_store(app_db, now=NOW)

    assert out["status"] == "migrated" and out["mode"] == "copied"
    assert out["counts"] == {"local_settings": 1, "kpi_snapshots": 2, "build_events": 2,
                             "price_snapshots": 1, "pricing_snapshot_freezes": 1}
    for table, n in out["counts"].items():
        assert _count(app_db, table) == n
    backup = legacy.with_name(f"{legacy.name}.before_legacy_migration_20261129_120000")
    assert out["backup"] == backup.name and backup.is_file()
    assert _count(backup, "client_files") == 1 and _count(backup, "kpi_snapshots") == 2
    assert legacy.read_bytes() == before
    assert "client_files" not in {r[0] for r in sqlite3.connect(app_db).execute(
        "SELECT name FROM sqlite_master WHERE type='table'")}

    assert local_store.get_kpi_snapshot("k1", db_path=app_db)["build_id"] == "b1"
    assert local_store.get_local_setting("plan_data_schema_version", 0, db_path=app_db) == 7
    assert load_latest_snapshots(db_path=app_db)["VTI"]["price"] == 250.0
    freeze = pricing_freeze_status(db_path=app_db)
    assert freeze["active"] and freeze["prices"] == {"VTI": 250.0}
    rec = lsm.migration_record(app_db)
    assert rec["backup"] == backup.name and rec["counts"] == out["counts"]


def test_a_second_run_is_a_no_op(state):
    app_db, legacy = state
    first = lsm.migrate_legacy_store(app_db, now=NOW)
    local_store.append_build_event("s", "e", {}, build_id="b3", db_path=app_db)

    second = lsm.migrate_legacy_store(app_db, now=datetime(2026, 12, 1, tzinfo=UTC))

    assert second["status"] == "already_done" and second["backup"] == first["backup"]
    assert _count(app_db, "build_events") == 3  # two migrated, one new; nothing copied twice
    assert len(list(legacy.parent.glob(f"{legacy.name}.before_legacy_migration_*"))) == 1


def test_an_install_that_ran_the_earlier_import_is_recorded_not_copied_again(state):
    app_db, legacy = state
    local_store.append_build_event("s", "e", {}, build_id="b1", db_path=app_db)
    with AppStore.open(app_db) as store:
        store.set_setting(lsm.EARLIER_IMPORT_KEY, True)

    out = lsm.migrate_legacy_store(app_db, now=NOW)

    assert out["status"] == "migrated" and out["mode"] == "recorded_earlier_import"
    assert out["counts"]["build_events"] == 2  # what the legacy file holds, for the record
    assert _count(app_db, "build_events") == 1  # no duplicates of the earlier import
    assert (legacy.parent / out["backup"]).is_file()


def test_a_row_that_did_not_arrive_rolls_back_and_leaves_the_migration_open(state, monkeypatch):
    app_db, _legacy_path = state
    monkeypatch.setattr(lsm, "_missing", lambda con, table, cols: 1)

    with pytest.raises(lsm.LegacyMigrationError):
        lsm.migrate_legacy_store(app_db, now=NOW)

    assert _count(app_db, "kpi_snapshots") == 0
    assert lsm.migration_record(app_db) is None
    monkeypatch.undo()
    assert lsm.migrate_legacy_store(app_db, now=NOW)["status"] == "migrated"  # tried again next start
    assert _count(app_db, "kpi_snapshots") == 2


def test_no_legacy_file_is_a_no_op_and_creates_nothing(tmp_path):
    app_db = tmp_path / "local_state" / "app.db"
    assert lsm.migrate_legacy_store(app_db) == {"status": "no_legacy_file"}
    assert not app_db.exists()


def test_store_reads_no_longer_import_the_legacy_file(state):
    app_db, _legacy_path = state
    assert local_store.get_kpi_snapshot("k1", db_path=app_db) is None
    assert not app_db.exists()


def test_the_startup_hook_never_raises(monkeypatch):
    def boom(*_a, **_k):
        raise lsm.LegacyMigrationError("rows missing")
    monkeypatch.setattr(lsm, "migrate_legacy_store", boom)
    assert lsm.run_startup_legacy_store_migration() == {"status": "failed", "error": "rows missing"}


@pytest.fixture
def own_workspace(tmp_path, monkeypatch):
    ws = make_plan(tmp_path / "ws")
    monkeypatch.setenv("RETIREMENT_SYSTEM_WORKSPACE_ROOT", str(ws.root))
    monkeypatch.delenv("RETIREMENT_SYSTEM_PLAN_DB", raising=False)
    return ws


def test_backups_copy_the_plan_file_with_no_legacy_file_present(own_workspace):
    assert not (own_workspace.root / "local_state" / lsm.LEGACY_DB_NAME).exists()
    client = app.test_client()
    status = client.get("/api/plan/backups", headers=HEADERS).get_json()
    assert status["source_db"] == str(own_workspace.plan_db) and status["source_db_exists"] is True

    out = client.post("/api/plan/backups/run", headers=HEADERS, json={"force": True}).get_json()

    assert out["created"] is True, out
    copied = sqlite3.connect(out["backup"]["path"])
    try:
        assert copied.execute("SELECT count(*) FROM plan_rows").fetchone()[0] > 0
    finally:
        copied.close()
    assert not (own_workspace.root / "local_state" / lsm.LEGACY_DB_NAME).exists()
