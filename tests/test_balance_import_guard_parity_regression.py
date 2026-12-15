"""The plan's Monarch balance import and Financial Insight's store share one guard (R1214 W1-01, W1-02).

A row dated 2099 is refused on every planner path (extractor file, browser upload, connector seam), a partial rename is
held rather than deleted, both importers take the same accept or reject decision, and rows already poisoned can be
purged from the plan so Financial Insight's mirror of it succeeds again.
"""
from __future__ import annotations

import csv
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from financial_trends_reporter import balance_store, plan_balance_sync
from src import active_plan, balance_guard
from src import monarch_balances_import as mbi
from src import monarch_upload

TODAY = date(2026, 10, 14)
NOW = datetime(2026, 10, 14, 4, 0, tzinfo=timezone.utc)
HEADER = ["date", "account_key", "account", "balance"]


def _base(tmp_path: Path) -> Path:
    base = tmp_path / "ws"
    (base / "input").mkdir(parents=True)
    return base


def _rows(n=3, days=("2026-10-12", "2026-10-13", "2026-10-14"), prefix="acct"):
    return [(d, f"{prefix}{i}", f"Acct {i}", 100.0 * (i + 1) + k) for i in range(n) for k, d in enumerate(days)]


def _csv(path: Path, rows) -> Path:
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(HEADER)
        w.writerows(rows)
    return path


def _stored(base, fn):
    with active_plan.workspace_store(base) as store:
        return fn(store.monarch)


POISON = ("2099-01-01", "acct0", "Acct 0", 1.0)


def test_future_row_is_rejected_from_the_extractor_file(tmp_path):
    base = _base(tmp_path)
    assert mbi.import_balances(base, _csv(base / "ok.csv", _rows()), today=TODAY, now=NOW)["status"] == "ok"
    out = mbi.import_balances(base, _csv(base / "bad.csv", _rows() + [POISON]), today=TODAY, now=NOW)
    assert out["status"] == "rejected" and "future" in out["error"]
    assert _stored(base, lambda r: r.latest_date()) == "2026-10-14"


def test_future_row_is_rejected_from_the_browser_upload(tmp_path):
    base = _base(tmp_path)
    out = monarch_upload.import_balance_rows_for_upload(base, _rows() + [POISON], today=TODAY, now=NOW)
    assert out["status"] == "rejected" and "future" in out["error"]
    assert _stored(base, lambda r: r.count()) == 0


def test_future_row_is_rejected_from_the_connector_seam(tmp_path):
    base = _base(tmp_path)
    assert monarch_upload.import_balance_rows_for_upload(base, _rows(), today=TODAY, now=NOW,
                                                         source="monarch connector", compare_same_source=True)["status"] == "ok"
    out = monarch_upload.import_balance_rows_for_upload(base, _rows() + [POISON], today=TODAY, now=NOW,
                                                        source="monarch connector", compare_same_source=True)
    assert out["status"] == "rejected"
    assert _stored(base, lambda r: r.latest_date()) == "2026-10-14"


def test_tomorrow_is_still_accepted(tmp_path):
    base = _base(tmp_path)
    rows = _rows(days=("2026-10-14", "2026-10-15"))
    assert mbi.import_balance_rows(base, rows, source="t", today=TODAY, now=NOW)["status"] == "ok"


def test_a_rejected_future_import_leaves_reconciliation_on_the_real_latest_date(tmp_path):
    from src import reconcile

    base = _base(tmp_path)
    mbi.import_balance_rows(base, _rows(), source="t", today=TODAY, now=NOW)
    mbi.import_balance_rows(base, _rows() + [POISON], source="t", today=TODAY, now=NOW)
    data = reconcile.build_rows(base / "input", today=TODAY)
    assert data["latest"] == "2026-10-14" and data["future_dated"] is None


def _history(key, bal, days):
    return [(d, key, key.upper(), bal + k) for k, d in enumerate(days)]


DAYS = ("2026-10-08", "2026-10-09", "2026-10-10", "2026-10-11", "2026-10-12", "2026-10-13", "2026-10-14")


def test_a_partial_rename_is_held_and_nothing_is_deleted(tmp_path):
    base = _base(tmp_path)
    old = _history("old", 1000.0, DAYS) + _history("keep", 50.0, DAYS)
    assert mbi.import_balance_rows(base, old, source="t", today=TODAY, now=NOW)["status"] == "ok"
    # "new" repeats 6 of the 7 old rows (a partial match) while "old" disappears from the file
    new = _history("keep", 50.0, DAYS) + [r for r in _history("new", 1000.0, DAYS) if r[0] != DAYS[0]] + [(DAYS[0], "new", "NEW", 9999.0)]
    out = mbi.import_balance_rows(base, new, source="t", today=TODAY, now=NOW)
    assert out["status"] == "ok" and out["renamed"] == []
    assert [(h["old"], h["new"]) for h in out["held_renames"]] == [("old", "new")]
    assert _stored(base, lambda r: r.count()) == 14 + 7  # the old key's 7 rows survive
    assert "held rename" in _stored(base, lambda r: r.last_import())["detail"]


def test_a_full_rename_is_still_applied(tmp_path):
    base = _base(tmp_path)
    assert mbi.import_balance_rows(base, _history("old", 1000.0, DAYS) + _history("keep", 50.0, DAYS), source="t",
                                   today=TODAY, now=NOW)["status"] == "ok"
    out = mbi.import_balance_rows(base, _history("new", 1000.0, DAYS) + _history("keep", 50.0, DAYS), source="t",
                                  today=TODAY, now=NOW)
    assert out["renamed"] == [("old", "new")] and "held_renames" not in out


@pytest.mark.parametrize("batch, expect", [
    (_rows(), "ok"),
    (_rows() + [POISON], "rejected"),
    (_rows(days=("2026-10-01", "2026-10-02")), "rejected"),  # stale
    (_rows(days=("2026-10-14", "2026-10-15")), "ok"),  # tomorrow
])
def test_both_importers_make_the_same_accept_or_reject_decision(tmp_path, batch, expect):
    base = _base(tmp_path / "plan")
    plan = mbi.import_balance_rows(base, batch, source="t", today=TODAY, now=NOW)["status"]
    fi = balance_store.import_balances(tmp_path / "fi.sqlite3", _csv(tmp_path / "b.csv", batch), today=TODAY, now=NOW)["status"]
    assert plan == fi == expect


def test_both_importers_hold_the_same_partial_rename(tmp_path):
    base = _base(tmp_path / "plan")
    first = _history("old", 1000.0, DAYS) + _history("keep", 50.0, DAYS)
    second = _history("keep", 50.0, DAYS) + [r for r in _history("new", 1000.0, DAYS) if r[0] != DAYS[0]] + [(DAYS[0], "new", "NEW", 9999.0)]
    mbi.import_balance_rows(base, first, source="t", today=TODAY, now=NOW)
    plan = mbi.import_balance_rows(base, second, source="t", today=TODAY, now=NOW)
    db = tmp_path / "fi.sqlite3"
    balance_store.import_balances(db, _csv(tmp_path / "a.csv", first), today=TODAY, now=NOW)
    fi = balance_store.import_balances(db, _csv(tmp_path / "b.csv", second), today=TODAY, now=NOW)
    assert [(h["old"], h["new"]) for h in plan["held_renames"]] == [(h["old"], h["new"]) for h in fi["pending_renames"]]


def test_guard_functions_directly():
    assert balance_guard.date_rejection("2099-01-01", TODAY, fresh=False)
    assert balance_guard.date_rejection("2026-10-01", TODAY, fresh=False) is None
    assert balance_guard.date_rejection("2026-10-01", TODAY, fresh=True)
    assert balance_guard.account_drop_rejection(10, 7) and balance_guard.account_drop_rejection(10, 8) is None
    assert balance_guard.account_drop_rejection(None, 1) is None


# ---- W1-02: purge rows already dated in the future ----

def _poisoned_plan(tmp_path):
    base = _base(tmp_path)
    mbi.import_balance_rows(base, _rows(), source="t", today=TODAY, now=NOW)
    with active_plan.workspace_store(base, write=True) as store:  # as left by an import from before the guard
        store.monarch.upsert_balances([POISON])
    return base


def test_purge_previews_then_removes_future_rows_and_is_recorded(tmp_path):
    base = _poisoned_plan(tmp_path)
    assert _stored(base, lambda r: r.latest_date()) == "2099-01-01"
    preview = mbi.purge_future_rows(base, today=TODAY)
    assert preview["rows"] == 1 and preview["applied"] is False
    assert _stored(base, lambda r: r.latest_date()) == "2099-01-01"
    done = mbi.purge_future_rows(base, today=TODAY, apply=True, now=NOW)
    assert done["applied"] and done["latest_date"] == "2026-10-14"
    last = _stored(base, lambda r: r.last_import())
    assert last["status"] == "ok" and "2099-01-01" in last["detail"]
    assert mbi.purge_future_rows(base, today=TODAY)["rows"] == 0


def test_a_poisoned_plan_blocks_the_insight_mirror_until_it_is_purged(tmp_path):
    base = _poisoned_plan(tmp_path)
    db = tmp_path / "fi.sqlite3"
    assert plan_balance_sync.sync(base, db)["status"] == "rejected"
    mbi.purge_future_rows(base, today=TODAY, apply=True, now=NOW)
    assert plan_balance_sync.sync(base, db)["success"]


def test_reconciliation_payload_reports_future_rows(tmp_path):
    from src import reconcile

    base = _poisoned_plan(tmp_path)
    data = reconcile.build_rows(base / "input", as_of="2026-10-14", today=TODAY)
    assert data["future_dated"]["rows"] == 1
