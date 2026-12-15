from __future__ import annotations

"""Import the Monarch Extractor's ``output/balances.csv`` into the plan file (schema v13).

Runs after the transaction import in the 04:00 job (``monarch_autoimport_job.run``). The extractor's
file is the normalized form of Monarch's balance history (``date,account_key,account,balance``, ISO
dates, full history every run), so an import is an idempotent upsert by (date, account_key).

A file that fails a guard is rejected, recorded in ``monarch_balance_imports`` and never written, so a
partial or changed export cannot corrupt the history: wrong header, an unreadable value, a latest date
older than yesterday, a latest date after tomorrow, or an account count more than 20% below the last accepted import.
The guards are ``src.balance_guard``, shared with Financial Insight's store. A rename whose
new key repeats only part of the old key's history is held (reported, nothing deleted), not merged.
"""

import csv
import math
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from . import active_plan, balance_guard as guard, platform_runtime

EXPECTED_HEADER = ["date", "account_key", "account", "balance"]
MAX_ACCOUNT_DROP = guard.MAX_ACCOUNT_DROP


def default_source_path(base_dir: str | Path) -> Path:
    """The extractor's output file; pinned to the one place the app ships the extractor."""
    return Path(base_dir) / "Monarch Extractor" / "output" / "balances.csv"


def read_balances_csv(path: Path) -> list[tuple[str, str, str, float]]:
    """Parse and validate the extractor's balances file; raises ValueError on any problem."""
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if [h.strip() for h in (header or [])] != EXPECTED_HEADER:
            raise ValueError(f"unexpected balances header {header!r}")
        rows: list[tuple[str, str, str, float]] = []
        for line_no, row in enumerate(reader, start=2):
            if not row:
                continue
            if len(row) != 4:
                raise ValueError(f"line {line_no}: expected 4 columns, got {len(row)}")
            try:
                iso = date.fromisoformat(row[0]).isoformat()
                balance = float(row[3])
            except ValueError as exc:
                raise ValueError(f"line {line_no}: {exc}") from None
            if not math.isfinite(balance):
                raise ValueError(f"line {line_no}: non-finite balance")
            if not row[1] or not row[2]:
                raise ValueError(f"line {line_no}: empty account")
            rows.append((iso, row[1], row[2], balance))
    if not rows:
        raise ValueError("balances file contained no rows")
    return rows


def import_balances(base_dir: str | Path, csv_path: str | Path | None = None, *, today: date | None = None,
                    now: datetime | None = None) -> dict[str, Any]:
    """Validate and upsert one balances file into the plan of workspace ``base_dir``.

    Never raises for bad input; returns ``{"success": bool, "status": "ok"|"rejected"|"skipped", ...}``.
    A missing file is a quiet skip (the extractor has not produced balances yet), not a rejection.
    """
    path = Path(csv_path) if csv_path else default_source_path(base_dir)
    if not path.is_file():
        return {"success": True, "status": "skipped", "skip_reason": "no balances file"}
    try:
        rows: list[tuple[str, str, str, float]] | Exception = read_balances_csv(path)
    except (ValueError, OSError) as exc:
        rows = exc
    return import_balance_rows(base_dir, rows, source=str(path), today=today, now=now)


def import_balance_rows(base_dir: str | Path, rows: list[tuple[str, str, str, float]] | Exception, *, source: str,
                        today: date | None = None, now: datetime | None = None,
                        compare_same_source: bool = False) -> dict[str, Any]:
    """The guarded upsert of already-parsed ``(date, account_key, account, balance)`` rows (an exception: the
    parse failed and is recorded as the rejection). Used by :func:`import_balances`, the browser upload and the
    Monarch connector. ``compare_same_source``: the account-drop guard compares only with earlier accepted
    imports of this same ``source`` (the connector sees only open, connector-visible accounts, so comparing it
    with a CSV export that lists closed accounts too would always fail)."""
    today = today or platform_runtime.today()
    now = now or datetime.now(timezone.utc)
    stamp = now.isoformat(timespec="seconds")
    with active_plan.workspace_store(base_dir, write=True) as store:
        repo = store.monarch

        def reject(reason: str) -> dict[str, Any]:
            repo.record_import(stamp, source, "rejected", detail=reason)
            return {"success": False, "status": "rejected", "error": reason}

        if isinstance(rows, Exception):
            return reject(str(rows))
        if not rows:
            return reject("balances file contained no rows")
        keys = {r[1] for r in rows}
        latest = max(r[0] for r in rows)
        if reason := guard.date_rejection(latest, today, fresh=True):
            return reject(reason)
        prev = repo.last_import(ok_only=True, source=source if compare_same_source else None)
        if reason := guard.account_drop_rejection(prev["accounts"] if prev else None, len(keys)):
            return reject(reason)
        with store.transaction():
            renamed, held = repo.migrate_renames(rows)
            repo.upsert_balances(rows)
            detail = [f"renamed {old!r} -> {new!r}" for old, new in renamed]
            detail += [f"held rename {old!r} -> {new!r} ({hit} of {total} dates match)" for old, new, hit, total in held]
            repo.record_import(stamp, source, "ok", rows=len(rows), accounts=len(keys), latest_date=latest,
                               detail="; ".join(detail))
    out = {"success": True, "status": "ok", "rows": len(rows), "accounts": len(keys), "latest_date": latest,
           "renamed": renamed}
    if held:
        out["held_renames"] = [{"old": o, "new": n, "matched": h, "of": t} for o, n, h, t in held]
    return out


def future_ceiling(today: date | None = None) -> str:
    """The newest date a stored balance row may carry: tomorrow (the import guard's own ceiling)."""
    return ((today or platform_runtime.today()) + timedelta(days=1)).isoformat()


def future_dated_summary(repo: Any, today: date | None = None) -> dict[str, Any] | None:
    """What a purge would remove, or None when no stored row is dated after tomorrow."""
    ceiling = future_ceiling(today)
    rows = repo.future_rows(ceiling)
    if not rows:
        return None
    return {"rows": len(rows), "ceiling": ceiling, "dates": sorted({d for d, _ in rows}),
            "accounts": len({k for _, k in rows})}


def purge_future_rows(base_dir: str | Path, *, today: date | None = None, apply: bool = False,
                      now: datetime | None = None) -> dict[str, Any]:
    """Remove balance rows dated after tomorrow from the plan file (the counterpart of Financial Insight's
    ``purge_future_rows``). Such rows predate the import guard or came from an edited file; one 2099 row becomes
    MAX(date) and shows every other account as closed at 0, and it blocks Financial Insight's mirror of the plan.
    A dry run unless ``apply``. An applied purge is recorded as an accepted import (so nothing reports a rejection)
    naming the dates removed. Rows dated today or tomorrow are never touched."""
    now = now or datetime.now(timezone.utc)
    with active_plan.workspace_store(base_dir, write=apply) as store:
        repo = store.monarch
        found = future_dated_summary(repo, today)
        out: dict[str, Any] = {"ceiling": future_ceiling(today), "rows": found["rows"] if found else 0,
                               "dates": found["dates"] if found else [], "applied": False}
        if not apply or not found:
            return out
        with store.transaction():
            repo.delete_future_rows(found["ceiling"])
            repo.record_import(now.isoformat(timespec="seconds"), "purge future-dated rows", "ok", rows=repo.count(),
                               accounts=repo.account_count(), latest_date=repo.latest_date(),
                               detail=f"removed {found['rows']} row(s) dated after {found['ceiling']}: "
                                      + ", ".join(found["dates"][:5]))
        out.update(applied=True, latest_date=repo.latest_date())
        return out
