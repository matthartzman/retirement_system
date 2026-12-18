"""YTD writeback from broker files: the income a broker file records goes into the YTD actuals.

Why: an Investment-role account's dividend, interest and capital-gain rows are left out of ``ytd_transactions``
(``ytd_tracking.is_broker_covered``: the broker files are their record), but the YTD summary only reads
``ytd_transactions``, so those accounts' investment income was missing from the YTD numbers. This module writes the
broker's own income rows back as YTD rows, kept in step with the imports.

What may write (only the broker's confirmed record):

- rows of an applied broker import (``broker_activity`` of an import whose status is ``applied``); a reverted
  import's rows are gone, so its YTD rows go on the next sync;
- income kinds only: dividends, interest and capital-gain distributions. Trades are not copied: a buy or reinvestment
  already updates YTD growth through the holdings lot it adds, a sale reaches the realized gains only when the owner
  confirms it in the sales queue, and a Buy or Sell row in ``ytd_transactions`` would be read again as a Monarch
  trade (sale candidates, wash-sale purchases);
- only into a YTD account whose Role is Investment and whose Mapped Investment Account is the import's plan account
  (exactly the accounts whose Monarch income rows are left out, so nothing is counted twice). Other plan accounts
  are reported as ``unmapped``.

Visible and reversible: every row it writes has a ``Monarch Id`` of ``broker:<row key>`` and the tag ``broker file``;
the YTD summary reports the rows, their total and whether they are up to date (``status``); turning the writeback off
(``set_enabled(..., False)``) removes every such row, and turning it on writes them again. Rows are derived, never
edited: a sync replaces them all, so a hand edit to one is overwritten (revert the import instead).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Mapping

from . import active_plan
from .broker_activity import BROKER_LABELS

log = logging.getLogger("retirement_system.ytd_broker_writeback")

ID_PREFIX = "broker:"
TAG = "broker file"
ENABLED_KEY = "ytd.broker_writeback"          # plan_meta: "off" turns the writeback off; anything else is on
LAST_KEY = "ytd.broker_writeback.last"        # plan_meta: the last sync, JSON
CATEGORY_BY_KIND = {
    "dividend": "Dividends & Capital Gains",
    "cap_gain_short": "Dividends & Capital Gains",
    "cap_gain_long": "Dividends & Capital Gains",
    "interest": "Interest",
}
COLUMNS = ("Date", "Merchant", "Category", "Account", "Original Statement", "Notes", "Amount", "Tags", "Owner",
           "Monarch Id")


def _base(input_dir: str | Path) -> Path:
    return Path(input_dir).parent


def is_writeback_row(row: Mapping[str, Any]) -> bool:
    """A YTD row this module wrote (and owns)."""
    return str(row.get("Monarch Id") or "").startswith(ID_PREFIX)


def _money(value: float) -> str:
    return f"{value:.2f}"


def account_targets(setup_rows: Iterable[Mapping[str, Any]]) -> dict[str, str]:
    """Plan account (lower case) -> the YTD account its broker income is written to: the first setup row with Role
    Investment whose Mapped Investment Account names it."""
    out: dict[str, str] = {}
    for r in setup_rows:
        if str(r.get("Role") or "").strip() != "Investment":
            continue
        mapped, name = str(r.get("Mapped Investment Account") or "").strip(), str(r.get("Account") or "").strip()
        if mapped and name:
            out.setdefault(mapped.lower(), name)
    return out


def desired_rows(activity: Iterable[Mapping[str, Any]], imports: Iterable[Mapping[str, Any]],
                 setup_rows: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, str]], list[str]]:
    """The YTD rows the broker activity calls for, and the plan accounts with income but no Investment setup row.
    Pure."""
    applied = {i["import_id"]: i for i in imports if i.get("status") == "applied"}
    targets = account_targets(setup_rows)
    rows: list[dict[str, str]] = []
    unmapped: list[str] = []
    for a in activity:
        category = CATEGORY_BY_KIND.get(a.get("kind"))
        imp = applied.get(a.get("import_id"))
        amount = float(a.get("amount") or 0.0)
        if category is None or imp is None or abs(amount) < 0.005 or not a.get("row_key"):
            continue
        account = str(a.get("account") or "").strip()
        target = targets.get(account.lower())
        if target is None:
            if account not in unmapped:
                unmapped.append(account)
            continue
        label = BROKER_LABELS.get(str(imp.get("broker") or ""), str(imp.get("broker") or "Broker"))
        symbol = str(a.get("symbol") or "").strip()
        rows.append({
            "Date": str(a.get("run_date") or ""),
            "Merchant": f"{label} {symbol}".strip(),
            "Category": category,
            "Account": target,
            "Original Statement": str(a.get("description") or a.get("action") or ""),
            "Notes": f"From broker file import #{imp['import_id']} ({account})",
            "Amount": _money(amount),
            "Tags": TAG,
            "Owner": "",
            "Monarch Id": ID_PREFIX + str(a["row_key"]),
        })
    rows.sort(key=lambda r: (r["Date"], r["Account"], r["Merchant"], r["Monarch Id"]))
    return rows, sorted(unmapped)


def _ident(rows: Iterable[Mapping[str, Any]]) -> list[tuple[str, ...]]:
    return sorted(tuple(str(r.get(c) or "") for c in COLUMNS) for r in rows)


def enabled(store: Any) -> bool:
    return (store.get_meta(ENABLED_KEY) or "").strip().lower() != "off"


def _plan(store: Any) -> tuple[list[dict[str, str]], list[str]]:
    if not enabled(store):
        return [], []
    return desired_rows(store.broker.activity(kinds=tuple(CATEGORY_BY_KIND)), store.broker.list_imports(),
                        store.dataset("ytd_account_setup").rows())


def _totals(rows: Iterable[Mapping[str, Any]]) -> dict[str, float]:
    by_year: dict[str, float] = {}
    for r in rows:
        year = str(r.get("Date") or "")[:4]
        try:
            by_year[year] = round(by_year.get(year, 0.0) + float(str(r.get("Amount") or "0").replace(",", "")), 2)
        except ValueError:
            continue
    return dict(sorted(by_year.items()))


def sync_store(store: Any) -> dict[str, Any]:
    """Make the plan's writeback rows match the broker activity (inside the caller's transaction). The owner's rows
    keep their order; the writeback rows are put among them by date."""
    want, unmapped = _plan(store)
    ds = store.dataset("ytd_transactions")
    existing = ds.rows()
    have = [r for r in existing if is_writeback_row(r)]
    changed = _ident(have) != _ident(want)
    if changed:
        keep = [r for r in existing if not is_writeback_row(r)]
        merged = keep + want
        # Stable by date only, so rows without a date and the owner's own order within a day are kept.
        merged.sort(key=lambda r: _sort_date(r.get("Date")))
        ds.replace_all(merged)
    have_ids = {r["Monarch Id"] for r in have}
    want_ids = {r["Monarch Id"] for r in want}
    result = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "enabled": enabled(store),
              "rows": len(want), "added": len(want_ids - have_ids), "removed": len(have_ids - want_ids),
              "changed": changed, "income_by_year": _totals(want), "unmapped": unmapped}
    store.set_meta(LAST_KEY, json.dumps(result, sort_keys=True))
    return result


def _sort_date(value: Any) -> str:
    from .ytd_tracking import format_date, parse_date  # noqa: PLC0415 - ytd_tracking imports this module lazily
    return format_date(parse_date(value)) or "9999-12-31"


def sync(input_dir: str | Path) -> dict[str, Any]:
    """Bring the writeback rows of the plan behind ``input_dir`` up to date; one transaction."""
    with active_plan.workspace_store(_base(input_dir), write=True) as store, store.transaction():
        return sync_store(store)


def sync_quietly(input_dir: str | Path) -> dict[str, Any] | None:
    """``sync`` after an operation that already committed (an import, a revert, an account-setup save): a writeback
    problem must never fail that operation. ``status`` reports the rows as out of date until the next sync."""
    try:
        return sync(input_dir)
    except Exception:  # noqa: BLE001 - derived rows; the primary write already succeeded
        log.warning("YTD broker writeback sync failed", exc_info=True)
        return None


def set_enabled(input_dir: str | Path, on: bool) -> dict[str, Any]:
    """Turn the writeback on (writes the rows) or off (removes every row it wrote)."""
    with active_plan.workspace_store(_base(input_dir), write=True) as store, store.transaction():
        store.set_meta(ENABLED_KEY, "on" if on else "off")
        return sync_store(store)


def status_from_rows(ytd_rows: Iterable[Mapping[str, Any]], store: Any | None) -> dict[str, Any]:
    """What the YTD page shows: whether the writeback is on, the rows it wrote and their income by year, whether they
    match the broker activity now (``up_to_date``), and the plan accounts whose income has nowhere to go. Read-only."""
    stored = [r for r in ytd_rows if is_writeback_row(r)]
    out: dict[str, Any] = {"enabled": True, "rows": len(stored), "income_by_year": _totals(stored),
                           "up_to_date": True, "unmapped": [], "last_sync": None}
    if store is None:
        return out
    want, unmapped = _plan(store)
    try:
        last = json.loads(store.get_meta(LAST_KEY) or "null")
    except ValueError:
        last = None
    out.update(enabled=enabled(store), up_to_date=_ident(stored) == _ident(want), unmapped=unmapped,
               pending_rows=len(want), last_sync=(last or {}).get("at") if isinstance(last, dict) else None)
    return out


def status(input_dir: str | Path) -> dict[str, Any]:
    """``status_from_rows`` for the plan behind ``input_dir``; a workspace without a plan file has no rows."""
    try:
        with active_plan.workspace_store(_base(input_dir)) as store:
            return status_from_rows(store.dataset("ytd_transactions").rows(), store)
    except Exception:  # noqa: BLE001 - no plan file yet, or an unreadable one: report nothing written
        log.debug("YTD broker writeback status unavailable", exc_info=True)
        return status_from_rows([], None)
