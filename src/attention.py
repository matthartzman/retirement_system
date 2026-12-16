"""One check for everything that needs the user to act: the left-nav "! N" tags and the Plan Status list.

Each area is a provider returning items. An item is something the user can clear by acting (updating, confirming
or dismissing it). A provider that fails is named in ``failed`` and the others still answer.

Imports cover Monarch balance and transaction runs, the data feed, and the last refused broker file (noted by
``broker_import.commit``, cleared by the next accepted one).

Item: ``{kind, step, count, reason, go: {step, tab?, sec?}, keys?, details?}``. ``keys`` present means the item can
be dismissed from the list (``POST /api/attention/dismiss``).
"""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

from . import active_plan, broker_import, dismissals, monarch_autoupdate, platform_runtime, reconcile
from .fallback_log import log_fallback

Item = dict[str, Any]


def _plural(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


def _item(kind: str, step: str, count: int, reason: str, **extra: Any) -> Item:
    return {"kind": kind, "step": step, "count": count, "reason": reason, "go": {"step": step}, **extra}


def _reconcile_items(input_dir: Path) -> list[Item]:
    data = reconcile.build_rows(input_dir)
    diffs, unmatched = reconcile.inbox(data)
    parts = []
    if diffs:
        parts.append(_plural(len(diffs), "balance difference"))
    if unmatched:
        parts.append(_plural(len(unmatched), "unmatched imported account"))
    n = len(diffs) + len(unmatched)
    if not n:
        return []
    return [_item("reconcile", "monarch_reconciliation", n,
                  f"{' and '.join(parts)} {'needs' if n == 1 else 'need'} a decision.")]


def _sales_items(input_dir: Path) -> list[Item]:
    with active_plan.workspace_store(input_dir.parent) as store:
        n = len(store.sales.list_candidates(state="unmatched"))
    if not n:
        return []
    item = _item("sales", "sales_ledger", n, f"{_plural(n, 'sale')} {'is' if n == 1 else 'are'} waiting for lots.")
    item["go"] = {"step": "sales_ledger", "tab": "fix", "sec": "queue"}
    return [item]


def _tax_text(row: dict[str, Any]) -> str:
    """One plain sentence per value (system review 2026-11-28, UX-04)."""
    name = str(row.get("constant") or "A reference value").replace("_", " ")
    status = str(row.get("status") or "").upper()
    when = f"Last checked {row['last_reviewed']}. " if row.get("last_reviewed") else ""
    if "BY_STATE" in status:
        what = "Check it against your state's current rules."
    elif "STALE" in status:
        what = f"The value is out of date for {row.get('year') or 'this year'}."
    else:
        what = "Check it against this year's official figure."
    return f"{name[:1].upper()}{name[1:]} ({row.get('category') or ''}): {when}{what}"


def _tax_items(input_dir: Path) -> list[Item]:
    from .governance import tax_law_dashboard  # noqa: PLC0415 - loads the tax tables
    year = platform_runtime.today().year  # a check is good for one calendar year
    with active_plan.workspace_store(input_dir.parent) as store:
        checked = dismissals.keys(store, "tax")
    due = {}
    for row in tax_law_dashboard():
        status = str(row.get("status") or "").upper()
        if "UNTIL_LAW_CHANGE" in status or not (row.get("blocking") or "STALE" in status or "REVIEW" in status):
            continue
        key = "|".join(str(row.get(f) or "") for f in ("constant", "year", "last_reviewed", "status")) + f"|{year}"
        if key not in checked:
            due[key] = _tax_text(row)
    n = len(due)
    if not n:
        return []
    return [_item("tax", "start", n, f"{_plural(n, 'tax or benefit value')} {'needs' if n == 1 else 'need'} a yearly check.",
                  keys=list(due), details=list(due.values()))]


def _stamp(value: Any) -> datetime | None:
    """An ISO timestamp as an aware datetime (no zone means UTC, which both writers use); None when unreadable."""
    try:
        when = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=timezone.utc)


def _part_b_items(input_dir: Path) -> list[Item]:
    """An entered Part B premium below this year's standard amount (W2-06, FIN-04). A blank row already follows the
    dated CMS rows, so only a typed-in value can be stale. It is the plan's own assumption, not an install-wide tax value."""
    from .tax_law import default_tax_law_dataset  # noqa: PLC0415 - loads the tax tables
    name, year = "part_b_base_premium_monthly", platform_runtime.today().year
    with active_plan.workspace_store(input_dir.parent) as store:
        typed = str(store.sectioned_data().get("Wellness", {}).get("Medicare", {}).get(name, "")).strip()
        dismissed = dismissals.keys(store, "assumption")
    if not typed:
        return []
    try:
        entered = float(typed.replace("$", "").replace(",", ""))
    except ValueError:
        return []
    current = float(default_tax_law_dataset().indexed_value(name, year, 0.0))
    key = f"{name}@{entered:.2f}|{year}"
    if entered >= current - 0.005 or key in dismissed:
        return []
    return [_item("assumption", "retirement_wellness", 1,
                  f"The Medicare Part B premium in your plan (${entered:,.2f} a month) is below the {year} standard amount "
                  f"(${current:,.2f}). Update it, or clear the row to use the published amount.", keys=[key])]


def _import_items(input_dir: Path) -> list[Item]:
    base = input_dir.parent
    with active_plan.workspace_store(base) as store:
        last = store.monarch.last_import()
        refused = broker_import.last_rejection(store)
        dismissed = dismissals.keys(store, "import")
    out: list[Item] = []

    def add(key: str, step: str, reason: str, **go: str) -> None:
        if key not in dismissed:
            out.append(_item("import", step, 1, reason, keys=[key]))
            out[-1]["go"].update(go)

    if refused:  # a refused broker file changed nothing; the next accepted one clears this
        name = f" ({refused['file_name']})" if refused.get("file_name") else ""
        add(f"broker@{refused['at']}", "holdings",
            f"The last broker file import{name} was rejected: {refused.get('error') or 'unknown reason'}.", tab="import")
    rejected = bool(last) and last["status"] != "ok"
    if rejected:
        add(f"balances@{last['run_at']}", "system_configuration",
            f"The last account balance import was rejected: {last['detail'] or 'unknown reason'}.")
    policy = monarch_autoupdate.load_policy(base)["policy"]
    status = monarch_autoupdate.load_balances_status(base)
    if not rejected and policy["balances"] and status and not status.get("success"):
        # A later accepted import (an upload, the connector) also clears a failed daily run.
        # The two writers use different spellings ("+00:00" and "Z"), so compare instants, not text (W2-05).
        imported, ran = _stamp(last["run_at"]) if last else None, _stamp(status.get("last_run_at"))
        if imported is None or ran is None or imported < ran:  # a stamp that cannot be read never hides the failure
            add(f"balances-job@{status.get('last_run_at')}", "system_configuration",
                f"The daily account balance import failed: {status.get('detail') or status.get('status')}.")
    status = monarch_autoupdate.load_status(base)
    if policy["transactions"] and status and not status.get("success"):
        errors = status.get("errors") or ["unknown reason"]
        add(f"transactions@{status.get('last_run_at')}", "system_configuration",
            f"The last transaction import failed: {errors[0]}.")
    if policy["enabled"]:
        fresh = monarch_autoupdate.get_extractor_freshness(base)
        failure = fresh.get("failure")
        if failure:
            add(f"feed@{failure.get('failed_at')}", "system_configuration", failure["message"])
        elif fresh.get("stale") and fresh.get("last_extract_at"):
            add(f"feed@{fresh['last_extract_at']}", "system_configuration",
                f"The data feed looks stalled: nothing new has arrived since {str(fresh['last_extract_at'])[:10]}.")
    return out


PROVIDERS: tuple[tuple[str, str, Callable[[Path], list[Item]]], ...] = (
    ("reconcile", "account balances", _reconcile_items),
    ("sales", "sales waiting for lots", _sales_items),
    ("import", "imports", _import_items),
    ("tax", "tax and benefit values", _tax_items),
    ("assumption", "plan assumptions", _part_b_items),
)


def check(input_dir: str | Path, *, skip: Iterable[str] = ()) -> dict[str, Any]:
    """``{steps: {step id: {count, reason}}, items: [...], failed: [area names]}`` for the plan behind ``input_dir``."""
    input_dir = Path(input_dir)
    items: list[Item] = []
    failed: list[str] = []
    for kind, label, provider in PROVIDERS:
        if kind in skip:
            continue
        try:
            items.extend(provider(input_dir))
        except Exception as exc:  # one broken area must not hide the others
            log_fallback(f"attention.{kind}", exc)
            failed.append(label)
    steps: dict[str, dict[str, Any]] = {}
    for item in items:
        step = steps.setdefault(item["step"], {"count": 0, "reason": ""})
        step["count"] += item["count"]
        step["reason"] = f"{step['reason']} {item['reason']}".strip()
    return {"steps": steps, "items": items, "failed": failed}


def carry_over(input_dir: str | Path, legacy: Iterable[str]) -> list[str]:
    """Ignores kept by the browser before they lived in the plan (``row id@imported number``). Stores the ones that
    match an open item of this plan and returns them, so the browser drops only those."""
    data = reconcile.build_rows(input_dir)
    open_keys = {x["dismiss_key"] for group in reconcile.inbox(data) for x in group}
    carried, keys = [], []
    for old in legacy:
        row_id, sep, value = str(old).rpartition("@")
        try:
            key = dismissals.reconcile_key(row_id, value) if sep else ""
        except ValueError:
            continue
        if key in open_keys:
            carried.append(old)
            keys.append(key)
    if keys:
        dismiss(input_dir, "reconcile", keys)
    return carried


def dismiss(input_dir: str | Path, kind: str, keys: Iterable[str]) -> None:
    with active_plan.workspace_store(Path(input_dir).parent, write=True) as store:
        dismissals.add(store, kind, keys)


def restore(input_dir: str | Path, kind: str) -> None:
    with active_plan.workspace_store(Path(input_dir).parent, write=True) as store:
        dismissals.clear(store, kind)
