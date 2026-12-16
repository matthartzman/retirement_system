"""W4-02 (R1214-ARC-07): every recovery-copy prefix is pruned to retention_count, not only version_* and before_load_*.

Snapshot restore and Start New Plan each wrote a full plan-file copy that was never removed, and in remote mode those
hidden copies count toward the user's disk quota.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import src.server_services.plan_file_service as plan_file_service
from src.server_services.blank_plan_service import BlankPlanService, BlankPlanServiceContext
from src.server_services.plan_file_service import PlanFileService, PlanFileServiceContext, prune_recovery_copies


def _copies(folder: Path, prefix: str, count: int) -> list[Path]:
    made = []
    for i in range(count):
        p = folder / f"plan.rpx.{prefix}_20261201_{i:06d}"
        p.write_bytes(b"x")
        made.append(p)
    return made


def test_prune_keeps_exactly_the_newest_retention_count(tmp_path):
    made = _copies(tmp_path, "before_snapshot_restore", 13)
    assert prune_recovery_copies(tmp_path, "plan.rpx.before_snapshot_restore_*", 10) == 3
    left = sorted(tmp_path.glob("plan.rpx.before_snapshot_restore_*"))
    assert left == made[3:]


def test_prune_always_keeps_the_newest_copy(tmp_path):
    made = _copies(tmp_path, "before_blank", 3)
    prune_recovery_copies(tmp_path, "plan.rpx.before_blank_*", 1)
    assert sorted(tmp_path.glob("plan.rpx.before_blank_*")) == made[-1:]


def test_prune_leaves_other_prefixes_alone(tmp_path):
    _copies(tmp_path, "before_blank", 12)
    others = _copies(tmp_path, "before_load", 12)
    prune_recovery_copies(tmp_path, "plan.rpx.before_blank_*", 10)
    assert sorted(tmp_path.glob("plan.rpx.before_load_*")) == others


def test_snapshot_restore_prunes_its_before_restore_copies(tmp_path, monkeypatch):
    active = tmp_path / "plan.rpx"
    active.write_bytes(b"plan")
    made = _copies(tmp_path, "before_snapshot_restore", 12)
    monkeypatch.setattr(plan_file_service, "restore_sqlite_database_from_snapshot",
                        lambda *a, **k: {"success": True, "restored_from": "b1", "backup_database": str(made[-1])})
    service = PlanFileService(PlanFileServiceContext(plan_db=lambda: active, audit=lambda e, p: None, retention_count=10))
    monkeypatch.setattr(service, "_build_snapshot", lambda body: {"build_id": "b1"})
    payload, status = service.snapshot_restore_payload({})
    assert status == 200 and payload["pruned_backups"] == 2
    assert sorted(tmp_path.glob("plan.rpx.before_snapshot_restore_*")) == made[2:]


def test_start_new_plan_backup_prunes_older_before_blank_copies(tmp_path):
    active = tmp_path / "plan.rpx"
    sqlite3.connect(active).close()
    made = _copies(tmp_path, "before_blank", 12)
    ctx = BlankPlanServiceContext(plan_db=lambda: active, read_plan_data_file=lambda n: None,
                                  write_plan_data_file=lambda n, t: active, make_blank_plan_files=dict,
                                  blank_plan_rows=lambda **k: 0, ensure_user_ui_plan_data_rows=lambda: None)
    backup = BlankPlanService(ctx)._backup_current_database()
    left = sorted(tmp_path.glob("plan.rpx.before_blank_*"))
    assert len(left) == 10 and Path(backup) in left
    assert not set(made[:3]) & set(left)
