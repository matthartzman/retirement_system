"""Opt-in local backup scheduler for the v11 desktop/local planner.

The scheduler is intentionally opportunistic: the UI or routes call it after
save/build events or when the user clicks "Back up now". It does not run a
background thread and it does not mutate plan data beyond writing retention-
limited backup copies.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
import logging
from typing import Any

_LOG = logging.getLogger("retirement_system.local_backup")

SCHEMA = "local_backup_scheduler_v1"
POLICY_SETTING = "backup_scheduler.policy"
LEGACY_SETTINGS_FILENAME = "backup_scheduler.json"  # older installs; read once
DEFAULT_BACKUP_DIR = "saved_plans/auto_backups"
DEFAULT_RETENTION_COUNT = 7
VALID_CADENCES = {"daily", "per_build"}


@dataclass(frozen=True)
class BackupPolicy:
    enabled: bool = False
    cadence: str = "daily"
    retention_count: int = DEFAULT_RETENTION_COUNT
    backup_dir: str = DEFAULT_BACKUP_DIR

    def as_dict(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "cadence": self.cadence,
            "retention_count": self.retention_count,
            "backup_dir": self.backup_dir,
        }


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def utc_stamp(dt: datetime | None = None) -> str:
    dt = dt or now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y%m%d_%H%M%S")


def iso_utc(dt: datetime | None = None) -> str:
    dt = dt or now_utc()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def settings_path(base_dir: str | Path) -> Path:
    """The ``app.db`` that holds the policy and manifests (WP8.3: no ``backup_scheduler.json``)."""
    from .app_state import app_store_path_for

    return app_store_path_for(base_dir)


def _open_store(base_dir: str | Path, *, readonly: bool = False):
    from .app_state import open_app_store

    return open_app_store(settings_path(base_dir), readonly=readonly)


def _legacy_policy_raw(base_dir: str | Path) -> dict[str, Any]:
    try:
        raw = json.loads((Path(base_dir) / "local_state" / LEGACY_SETTINGS_FILENAME).read_text(encoding="utf-8"))
        return raw.get("policy") if isinstance(raw.get("policy"), dict) else raw
    except Exception:
        return {}


def resolve_backup_dir(base_dir: str | Path, policy: dict[str, Any] | BackupPolicy | None = None) -> Path:
    raw = DEFAULT_BACKUP_DIR
    if isinstance(policy, BackupPolicy):
        raw = policy.backup_dir
    elif isinstance(policy, dict):
        raw = str(policy.get("backup_dir") or DEFAULT_BACKUP_DIR)
    from . import remote_mode  # noqa: PLC0415

    # A stored setting: in remote mode it must stay inside the workspace (remote mode item 3).
    return remote_mode.confine_path(raw, root=base_dir, what="backup folder")


def normalize_policy(data: dict[str, Any] | None = None) -> BackupPolicy:
    data = data or {}
    cadence = str(data.get("cadence") or "daily").strip().lower()
    if cadence not in VALID_CADENCES:
        cadence = "daily"
    try:
        retention = int(data.get("retention_count", DEFAULT_RETENTION_COUNT))
    except Exception:
        retention = DEFAULT_RETENTION_COUNT
    retention = max(1, min(60, retention))
    backup_dir = str(data.get("backup_dir") or DEFAULT_BACKUP_DIR).strip() or DEFAULT_BACKUP_DIR
    return BackupPolicy(
        enabled=bool(data.get("enabled", False)),
        cadence=cadence,
        retention_count=retention,
        backup_dir=backup_dir,
    )


def load_policy(base_dir: str | Path) -> dict[str, Any]:
    path = settings_path(base_dir)
    raw: dict[str, Any] = {}
    try:
        if path.exists():
            with _open_store(base_dir, readonly=True) as store:
                stored = store.get_setting(POLICY_SETTING)
            raw = stored if isinstance(stored, dict) else _legacy_policy_raw(base_dir)
        else:
            raw = _legacy_policy_raw(base_dir)
    except Exception:
        raw = {}
    policy = normalize_policy(raw)
    return {
        "schema": SCHEMA,
        "policy": policy.as_dict(),
        "settings_path": str(path),
    }


def save_policy(base_dir: str | Path, updates: dict[str, Any]) -> dict[str, Any]:
    current = load_policy(base_dir)["policy"]
    merged = dict(current)
    for key in ("enabled", "cadence", "retention_count", "backup_dir"):
        if key in updates:
            merged[key] = updates[key]
    policy = normalize_policy(merged)
    with _open_store(base_dir) as store:
        store.set_setting(POLICY_SETTING, {**policy.as_dict(), "updated_at": iso_utc()})
    return load_policy(base_dir)


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def checkpoint_sqlite(db_path: str | Path) -> tuple[int, int, int] | None:
    """``PRAGMA wal_checkpoint(FULL)`` as ``(busy, log_frames, checkpointed_frames)``, or None
    when it could not run (a plain file or a locked WAL). ``busy`` is 1 when another connection
    kept the checkpoint from finishing; the backup itself no longer depends on it (ARC-004: it
    uses the SQLite backup API), so a busy result is logged, not an error."""
    try:
        conn = sqlite3.connect(str(db_path))
        try:
            row = conn.execute("PRAGMA wal_checkpoint(FULL)").fetchone()
        finally:
            conn.close()
    except Exception:
        return None
    if row and int(row[0]) != 0:
        _LOG.warning("WAL checkpoint of %s was busy; backing up through the SQLite backup API", db_path)
    return (int(row[0]), int(row[1]), int(row[2])) if row else None


def _is_sqlite_file(path: Path) -> bool:
    try:
        with path.open("rb") as fh:
            return fh.read(16) == b"SQLite format 3\x00"
    except OSError:
        return False


def _copy_database(src: Path, target: Path) -> None:
    """A consistent snapshot of ``src`` at ``target``: the SQLite backup API for a database
    (a file copy of a live WAL database misses frames still in the -wal file and can tear
    while a writer is active); a plain copy only for a file that is not a SQLite database."""
    if not _is_sqlite_file(src):
        shutil.copy2(str(src), str(target))
        return
    from .plan_db_replace import _backup_with_api

    try:
        _backup_with_api(src, target)
    except Exception:
        target.unlink(missing_ok=True)  # never leave a half-written backup behind
        raise


def _read_manifest(path: Path) -> dict[str, Any] | None:
    """A legacy ``*.manifest.json`` next to a backup (older installs), or None."""
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("schema") == SCHEMA:
            return data
    except Exception:
        return None
    return None


def _manifest_scope(bdir: Path) -> str:
    return str(bdir)


def _import_legacy_manifests(store: Any, bdir: Path) -> None:
    """Move manifest files left by older installs into app.db (once; the files are then deleted)."""
    for manifest_path in sorted(bdir.glob("*.manifest.json")):
        data = _read_manifest(manifest_path)
        if data and data.get("filename"):
            store.put_backup_manifest(_manifest_scope(bdir), data)
            try:
                manifest_path.unlink()
            except OSError:
                pass


def list_backups(base_dir: str | Path, policy: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    policy = policy or load_policy(base_dir)["policy"]
    bdir = resolve_backup_dir(base_dir, policy)
    backups: list[dict[str, Any]] = []
    path = settings_path(base_dir)
    if not path.exists() and not bdir.exists():
        return backups
    with _open_store(base_dir) as store:
        if bdir.exists():
            _import_legacy_manifests(store, bdir)
        manifests = store.backup_manifests(_manifest_scope(bdir))
    for data in manifests:
        db_file = bdir / str(data.get("filename") or "")
        data = dict(data)
        data["path"] = str(db_file)
        data["exists"] = db_file.exists()
        backups.append(data)
    backups.sort(key=lambda x: str(x.get("created_at") or ""))
    return backups


def latest_backup(base_dir: str | Path, policy: dict[str, Any] | None = None) -> dict[str, Any] | None:
    backups = list_backups(base_dir, policy)
    return backups[-1] if backups else None


def is_due(base_dir: str | Path, policy: dict[str, Any], now: datetime | None = None) -> tuple[bool, str]:
    if not bool(policy.get("enabled")):
        return False, "disabled"
    latest = latest_backup(base_dir, policy)
    if not latest:
        return True, "no_previous_backup"
    cadence = str(policy.get("cadence") or "daily")
    if cadence == "per_build":
        return True, "per_build"
    now = now or now_utc()
    created = str(latest.get("created_at") or "")
    today = iso_utc(now)[:10]
    if not created.startswith(today):
        return True, "daily_window"
    return False, "already_backed_up_today"


def _synced_warnings(*paths: Path) -> list[str]:
    from .onedrive_guard import synced_folder_warnings  # noqa: PLC0415
    return synced_folder_warnings(list(paths))


def scheduler_status(base_dir: str | Path, db_path: str | Path, now: datetime | None = None) -> dict[str, Any]:
    loaded = load_policy(base_dir)
    policy = loaded["policy"]
    backups = list_backups(base_dir, policy)
    due, reason = is_due(base_dir, policy, now=now)
    db = Path(db_path)
    return {
        "schema": SCHEMA,
        "success": True,
        "policy": policy,
        "settings_path": loaded["settings_path"],
        "backup_dir": str(resolve_backup_dir(base_dir, policy)),
        "source_db": str(db),
        "source_db_exists": db.exists(),
        "backup_count": len(backups),
        "latest_backup": backups[-1] if backups else None,
        "due": due,
        "due_reason": reason,
        "synced_folder_warnings": _synced_warnings(db, resolve_backup_dir(base_dir, policy)),
    }


def _backup_filename(db_path: Path, stamp: str) -> str:
    stem = db_path.stem or "plan"
    return f"{stem}.auto_{stamp}.rpx"


def orphaned_backups(base_dir: str | Path, policy: dict[str, Any] | None = None) -> list[Path]:
    """Return ``.rpx`` files in the backup dir that no manifest accounts for.

    Retention walks manifests, so a backup whose manifest is missing is invisible
    to it and would survive forever.  That happens when a prune deletes the
    manifest but fails to unlink the (locked) database copy.
    """
    policy = policy or load_policy(base_dir)["policy"]
    bdir = resolve_backup_dir(base_dir, policy)
    if not bdir.exists():
        return []
    known = {str(b.get("filename") or "") for b in list_backups(base_dir, policy)}
    return sorted(p for p in bdir.glob("*.rpx") if p.name not in known)


def prune_backups(base_dir: str | Path, policy: dict[str, Any]) -> list[str]:
    retention = normalize_policy(policy).retention_count
    backups = list_backups(base_dir, policy)
    pruned: list[str] = []
    for item in backups[:-retention]:
        # Unlink the copy before its manifest: if the copy is locked we keep the
        # manifest, so the pair stays visible to the next prune instead of
        # becoming an untracked orphan.
        db_path = Path(str(item.get("path") or ""))
        if db_path.exists():
            try:
                db_path.unlink()
                pruned.append(str(db_path))
            except Exception:
                continue
        try:
            with _open_store(base_dir) as store:
                store.delete_backup_manifest(_manifest_scope(resolve_backup_dir(base_dir, policy)), str(item.get("filename") or ""))
        except Exception:
            pass
    for orphan in orphaned_backups(base_dir, policy):
        try:
            orphan.unlink()
            pruned.append(str(orphan))
        except Exception:
            pass
    return pruned


def verify_backup_file(path: str | Path, expected_sha256: str | None = None) -> dict[str, Any]:
    """Check one auto-backup without changing it: it exists, its SHA-256 matches the one recorded when it was
    made (when there is one), and it opens read-only as an intact plan file (``integrity_check`` and the plan
    file's ``application_id``). Returns ``{"path", "ok", "problems"}``; ``problems`` is empty when ``ok``."""
    from .stores.plan_store import PLAN_APPLICATION_ID  # noqa: PLC0415

    p = Path(path)
    problems: list[str] = []
    if not p.is_file():
        return {"path": str(p), "ok": False, "problems": ["the file is missing"]}
    if expected_sha256 and sha256_file(p) != str(expected_sha256).lower():
        problems.append("its SHA-256 does not match the one recorded when it was made")
    if not _is_sqlite_file(p):
        problems.append("it is not a SQLite database")
    else:
        try:
            conn = sqlite3.connect(f"file:{p.resolve().as_posix()}?mode=ro&immutable=1", uri=True)
            try:
                check = conn.execute("PRAGMA integrity_check").fetchone()
                app_id = conn.execute("PRAGMA application_id").fetchone()[0]
            finally:
                conn.close()
            if not check or check[0] != "ok":
                problems.append("SQLite integrity_check failed")
            if app_id != PLAN_APPLICATION_ID:
                problems.append("it is not a plan file")
        except sqlite3.Error as exc:
            problems.append(f"it does not open: {exc}")
    return {"path": str(p), "ok": not problems, "problems": problems}


def verify_backups(base_dir: str | Path) -> list[dict[str, Any]]:
    """``verify_backup_file`` for every recorded auto-backup of the workspace, oldest first."""
    return [{**verify_backup_file(b["path"], b.get("sha256")), "created_at": b.get("created_at")}
            for b in list_backups(base_dir)]


def restore_backup_to_folder(path: str | Path, dest_dir: str | Path, *, expected_sha256: str | None = None,
                             name: str = "plan.rpx") -> Path:
    """Copy a verified auto-backup into a NEW (absent or empty) folder as ``name`` and check the copy. It never
    replaces a live plan: the owner swaps the restored file in by hand after checking it (runbook section 9).
    Raises ``ValueError`` when the backup fails verification or the folder is not empty."""
    report = verify_backup_file(path, expected_sha256)
    if not report["ok"]:
        raise ValueError("the backup failed verification: " + "; ".join(report["problems"]))
    dest = Path(dest_dir)
    if dest.exists() and any(dest.iterdir()):
        raise ValueError(f"{dest} is not empty: restore into a new folder")
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / name
    shutil.copy2(str(path), str(target))
    if sha256_file(target) != sha256_file(path):
        target.unlink(missing_ok=True)
        raise ValueError("the restored copy does not match the backup")
    return target


def run_backup(
    base_dir: str | Path,
    db_path: str | Path,
    trigger: str = "manual",
    force: bool = False,
    now: datetime | None = None,
) -> dict[str, Any]:
    now = now or now_utc()
    status = scheduler_status(base_dir, db_path, now=now)
    policy = status["policy"]
    if not force and not status["due"]:
        return {**status, "created": False, "skipped": True, "skip_reason": status["due_reason"]}
    if not force and not bool(policy.get("enabled")):
        return {**status, "created": False, "skipped": True, "skip_reason": "disabled"}

    src = Path(db_path)
    if not src.exists():
        return {**status, "success": False, "created": False, "error": "Source SQLite database does not exist."}

    bdir = resolve_backup_dir(base_dir, policy)
    bdir.mkdir(parents=True, exist_ok=True)
    checkpoint = checkpoint_sqlite(src)
    stamp = utc_stamp(now)
    filename = _backup_filename(src, stamp)
    target = bdir / filename
    # Avoid collision in rapid tests/manual clicks.
    suffix = 1
    while target.exists():
        filename = _backup_filename(src, f"{stamp}_{suffix}")
        target = bdir / filename
        suffix += 1
    _copy_database(src, target)
    digest = sha256_file(target)
    manifest = {
        "schema": SCHEMA,
        "created_at": iso_utc(now),
        "trigger": str(trigger or "manual"),
        "filename": filename,
        "source_db": str(src),
        "size_bytes": target.stat().st_size,
        "sha256": digest,
        "policy": dict(policy),
    }
    with _open_store(base_dir) as store:
        store.put_backup_manifest(_manifest_scope(bdir), manifest)
    pruned = prune_backups(base_dir, policy)
    refreshed = scheduler_status(base_dir, db_path, now=now)
    return {
        **refreshed,
        "created": True,
        "skipped": False,
        "backup": {**manifest, "path": str(target), "exists": True},
        "pruned": pruned,
        "pruned_count": len(pruned),
    }
