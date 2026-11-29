from __future__ import annotations

"""One-time move of the legacy local database into ``app.db`` (R1128-ARC-03).

The legacy database (``local_state/retirement_system_v10.db``) held KPI snapshots, result
snapshots, build events, price history, pricing freezes, local settings and the flat
datasets' text (``client_files``). The app no longer reads it: the flat datasets are tables of
the plan file (WP6, brought over by the legacy conversion), and the snapshot and history
tables move into ``app.db`` here, once, when the app starts and finds the file beside
``app.db``.

The migration:

1. copies the legacy file to ``retirement_system_v10.db.before_legacy_migration_<stamp>``
   next to it (SQLite backup API, so the copy is consistent) before anything changes;
2. copies the rows from that backup into ``app.db`` inside one transaction;
3. checks that every legacy row is in ``app.db`` (row by row over the copied columns), and
   rolls back without marking anything when one is missing;
4. records the move in the ``app.db`` setting ``legacy_store_migration`` in the same transaction.

It never writes or deletes the legacy file. Removing it is a manual owner step
(``documentation/OPERATIONS_RUNBOOK.md``). An install that already ran the earlier lazy import
(WI-038, setting ``legacy_snapshots_imported``) is not copied again: its tables without a
natural key (build events, price history) would gain duplicates, and retention has since pruned
the snapshot tables. It gets the backup and the record only.

``client_files`` is not moved: the plan file is the source of truth for the flat datasets, and
writing older text over it would undo the owner's edits. Only the owner-run legacy conversion
(``src/legacy_conversion/``) still reads it, and the backup keeps it.
"""

from datetime import datetime, UTC
import json
import logging
import sqlite3
from pathlib import Path
from typing import Any

from .app_state import app_store_path, open_app_store
from .plan_db_replace import copy_sqlite_file

LEGACY_DB_NAME = "retirement_system_v10.db"
MIGRATION_KEY = "legacy_store_migration"
EARLIER_IMPORT_KEY = "legacy_snapshots_imported"
BACKUP_TAG = "before_legacy_migration"

# Tables copied into app.db, with the columns carried over (None: every column both sides
# have). Autoincrement ids are not copied, so those rows append after any already in app.db.
TABLES: dict[str, tuple[str, ...] | None] = {
    "local_settings": None,
    "result_snapshots": None,
    "kpi_snapshots": None,
    "build_events": ("created_at", "build_id", "stage", "event_type", "detail_json"),
    "price_snapshots": ("workspace_id", "symbol", "price", "source", "status", "as_of"),
    "pricing_snapshot_freezes": None,
}

_LOG = logging.getLogger("retirement_system.legacy_store_migration")


class LegacyMigrationError(RuntimeError):
    """The copied rows did not all arrive; nothing was committed or marked."""


def legacy_db_path(app_db: str | Path | None = None) -> Path:
    """The legacy database that sits beside ``app_db`` (the install's own by default)."""
    return Path(app_db or app_store_path()).parent / LEGACY_DB_NAME


def migration_record(app_db: str | Path | None = None) -> dict[str, Any] | None:
    """The stored record of a finished migration, or ``None``."""
    p = Path(app_db or app_store_path())
    if not p.is_file():
        return None
    with open_app_store(p, readonly=True) as store:
        rec = store.get_setting(MIGRATION_KEY, None)
    return rec if isinstance(rec, dict) and rec.get("done") else None


def _stamp(now: datetime | None) -> str:
    return (now or datetime.now(UTC)).strftime("%Y%m%d_%H%M%S")


def _backup(legacy: Path, now: datetime | None) -> Path:
    stamp = _stamp(now)
    target = legacy.with_name(f"{legacy.name}.{BACKUP_TAG}_{stamp}")
    n = 1
    while target.exists():
        target = legacy.with_name(f"{legacy.name}.{BACKUP_TAG}_{stamp}_{n}")
        n += 1
    copy_sqlite_file(legacy, target)
    return target


def _columns(con: sqlite3.Connection, schema: str, table: str) -> list[str]:
    return [r[1] for r in con.execute(f"PRAGMA {schema}.table_info({table})")]


def _plan(con: sqlite3.Connection) -> dict[str, list[str]]:
    """{table: copied columns} for every table the legacy file and app.db share."""
    out: dict[str, list[str]] = {}
    for table, cols in TABLES.items():
        if not con.execute("SELECT 1 FROM legacy.sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            continue
        have, want = set(_columns(con, "legacy", table)), _columns(con, "main", table)
        use = [c for c in (cols or want) if c in have and c in want]
        if use:
            out[table] = use
    return out


def _missing(con: sqlite3.Connection, table: str, cols: list[str]) -> int:
    """Legacy rows with no equal row in app.db over ``cols``."""
    match = " AND ".join(f"m.{c} IS l.{c}" for c in cols)
    sql = f"SELECT COUNT(*) FROM legacy.{table} AS l WHERE NOT EXISTS (SELECT 1 FROM main.{table} AS m WHERE {match})"
    return int(con.execute(sql).fetchone()[0])


def _settings_upsert(con: sqlite3.Connection, key: str, value: Any) -> None:
    # The same row AppStore.set_setting writes, inside this transaction.
    text = json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":"))
    con.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET value = excluded.value",
                (key, text))


def _copy_verify_mark(app_db: Path, source: Path, record: dict[str, Any], *, copy: bool) -> dict[str, int]:
    """Copy (when ``copy``) and verify every table, then store ``record``; one transaction."""
    con = sqlite3.connect(str(app_db))
    try:
        con.execute("ATTACH DATABASE ? AS legacy", (str(source),))
        try:
            counts: dict[str, int] = {}
            plan = _plan(con)
            con.execute("BEGIN IMMEDIATE")
            try:
                for table, cols in plan.items():
                    counts[table] = int(con.execute(f"SELECT COUNT(*) FROM legacy.{table}").fetchone()[0])
                    if not copy:
                        continue
                    names = ", ".join(cols)
                    con.execute(f"INSERT OR IGNORE INTO main.{table}({names}) SELECT {names} FROM legacy.{table}")
                    missing = _missing(con, table, cols)
                    if missing:
                        raise LegacyMigrationError(f"{missing} of {counts[table]} {table} rows did not arrive in app.db")
                _settings_upsert(con, MIGRATION_KEY, {**record, "counts": counts})
                _settings_upsert(con, EARLIER_IMPORT_KEY, True)
                con.commit()
            except BaseException:
                con.rollback()
                raise
        finally:
            con.execute("DETACH DATABASE legacy")
    finally:
        con.close()
    return counts


def migrate_legacy_store(app_db: str | Path | None = None, *, now: datetime | None = None) -> dict[str, Any]:
    """Run the one-time move for ``app_db`` (the install's own by default); idempotent.

    Returns ``{"status": "no_legacy_file" | "already_done" | "migrated", ...}``; a migrated or
    already-done result carries the stored record (backup file name, mode, per-table counts).
    Raises ``LegacyMigrationError`` when a row did not arrive (nothing is committed or marked,
    so the next start tries again).
    """
    p = Path(app_db or app_store_path())
    legacy = legacy_db_path(p)
    if not legacy.is_file() or legacy.resolve() == p.resolve():
        return {"status": "no_legacy_file"}
    from .local_store import init_local_store  # noqa: PLC0415 - local_store imports nothing from here
    init_local_store(p)  # app.db exists at the current schema
    with open_app_store(p) as store:
        done = store.get_setting(MIGRATION_KEY, None)
        earlier = bool(store.get_setting(EARLIER_IMPORT_KEY, False))
    if isinstance(done, dict) and done.get("done"):
        return {"status": "already_done", **done}
    backup = _backup(legacy, now)
    record = {
        "done": True,
        "at": (now or datetime.now(UTC)).isoformat(timespec="seconds").replace("+00:00", "Z"),
        "legacy_file": legacy.name,
        "backup": backup.name,
        "mode": "recorded_earlier_import" if earlier else "copied",
    }
    counts = _copy_verify_mark(p, backup, record, copy=not earlier)
    _LOG.info("legacy store migration %s: backup %s, rows %s", record["mode"], backup.name, counts)
    return {"status": "migrated", **record, "counts": counts}


def run_startup_legacy_store_migration() -> dict[str, Any]:
    """The startup hook: run the migration, log and swallow any failure (never stops the app)."""
    try:
        return migrate_legacy_store()
    except Exception as exc:  # noqa: BLE001 - startup must go on; the legacy file is not read either way
        _LOG.exception("legacy store migration failed; it will be tried again at the next start")
        return {"status": "failed", "error": str(exc)}
