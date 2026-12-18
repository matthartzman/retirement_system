from __future__ import annotations

"""YTD spending, income, and growth tracking helpers.

YTD actuals are three tables of the plan file (WP6.4): ``ytd_transactions``,
``ytd_account_setup`` and ``ytd_import_history`` (the former ytd_*.csv files; columns are the
files' own, stored as text, in file order). Every function takes ``root``, a workspace ``input``
folder: the live workspace's input folder means the active plan, any other means the
``plan.rpx`` beside it.
"""

import hashlib
import io
import json
import functools
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from . import platform_runtime as _platform_runtime
from .account_numbers import mask_text as _mask_account_text
from . import plan_dates as _plan_dates
from .csv_exchange import text_csv as _tcsv
from .plan_datasets import (
    append_dataset_row_for_input_dir,
    dataset_rows_for_input_dir,
    dataset_text_for_input_dir,
    transform_dataset_rows_for_input_dir,
    write_dataset_rows_for_input_dir,
)
from typing import Any

TRANSACTION_COLUMNS = [
    "Date",
    "Merchant",
    "Category",
    "Account",
    "Original Statement",
    "Notes",
    "Amount",
    "Tags",
    "Owner",
    "Monarch Id",
]

# The original 9 columns, used for the content-hash dedup that predates the
# additive "Monarch Id" column. Keeping this list separate from
# TRANSACTION_COLUMNS means transaction_hash() never changes for rows that
# don't carry a Monarch Id (manual entries, non-Monarch CSV uploads) --
# adding "Monarch Id" to TRANSACTION_COLUMNS must not change existing
# hash-based dedup behavior for those rows.
_HASH_COLUMNS = [
    "Date",
    "Merchant",
    "Category",
    "Account",
    "Original Statement",
    "Notes",
    "Amount",
    "Tags",
    "Owner",
]

# Ticket 279: the only two the importer cannot invent. Everything else is
# descriptive or resolved downstream (unmapped categories already have a
# documented path through the taxonomy), so demanding them all rejected
# otherwise-usable exports for no gain.
REQUIRED_TRANSACTION_COLUMNS = ["Date", "Amount"]

# Current Snapshot (Financial Insight) reads these for non-liquid accounts: how the balance is taxed when
# paid out. "" = guess from the account name.
TAX_TREATMENT_LABELS = {"": "", "taxed in full": "Taxed in full", "taxed above premium": "Taxed above premium",
                        "not taxed": "Not taxed"}

ACCOUNT_SETUP_COLUMNS = [
    "Account",
    "Role",
    "Mapped Investment Account",
    "Prior Year End Date",
    "Prior Year End Balance",
    "Current Value",
    "Current Balance",
    "Notes",
    "Tax Treatment",
    "After-Tax Premium",
    # Cash an Investment account held at the prior year end, for the Financial Insight Snapshot's Cash Start.
    # Not a column of the ytd_account_setup table: the dataset keeps it as an extra column, so no schema change.
    "Prior Year End Cash",
]

IMPORT_HISTORY_COLUMNS = [
    "Loaded At",
    "Mode",
    "Rows Received",
    "Rows Added",
    "Rows Skipped",
    "Earliest Transaction Date",
    "Latest Transaction Date",
    "Notes",
    "Rows Updated",
]

ROLE_OPTIONS = [
    "Cash / spending",
    "Investment",
    "Annuity/Pension",
    "Annuity",
    "Pension",
    "Social Security",
    "Offline asset",
    "Real estate",
    "Business interest",
    "Note receivable",
    "Income source",
    "Credit card",
    "Mortgage",
    "HELOC",
    "Loan",
    "Other liability",
    "Ignore",
]

# Roles that contribute to YTD growth and net worth calculations.
# Growth = current value − prior year-end balance, summed across these roles only.
# Investment current value comes from mapped client_holdings.csv accounts.
# Annuity/Pension current value comes from the manually entered "Current Value" field.
GROWTH_ROLES = frozenset({"Investment", "Annuity/Pension", "Annuity", "Pension"})

DATE_FORMATS = ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%m-%d-%Y"]

EARNED_INCOME_RE = re.compile(r"\b(payroll|paycheck|salary|salaries|wages|bonus|commission|employer|w-?2|direct deposit)\b", re.I)
INVESTMENT_INCOME_RE = re.compile(r"\b(dividend|dividends|interest|qualified dividend|ordinary dividend|cap(?:ital)? gain distribution|yield|1099[- ]?div|1099[- ]?int)\b", re.I)
TAX_RE = re.compile(r"\b(irs|treasury|federal tax(?:es)?|state tax(?:es)?|income tax(?:es)?|estimated tax(?:es)?|tax payment|withholding|fica|medicare tax(?:es)?|social security tax(?:es)?)\b", re.I)
TRANSFER_RE = re.compile(r"\b(transfer|xfer|credit card payment|cc payment|payment thank you|autopay|investment buy|investment sell|move money|internal transfer|401\s*\(?k\)?\s+match|401\s*\(?k\)?\s+contribution|hsa contribution|health savings account contribution)\b", re.I)
INVESTMENT_DEPOSIT_RE = re.compile(r"\b(deposit|contribution|transfer in|cash in|ach in|wire in|rollover|to brokerage|to investment)\b", re.I)
INVESTMENT_WITHDRAWAL_RE = re.compile(r"\b(withdrawa?l|distribution|transfer out|cash out|ach out|wire out|from brokerage|from investment|rmd)\b", re.I)

EXCLUDED_SPENDING_CATEGORIES = {
    "buy",
    "sell",
    "transfer",
    "credit card payment",
    "401k match",
    "401k contribution",
    "401(k) match",
    "401(k) contribution",
    "hsa contribution",
}

# ATM and cash withdrawals are always spending (cash leaving the household),
# never a transfer or investment withdrawal, even though the description
# usually contains "withdrawal".
CASH_WITHDRAWAL_CATEGORIES = {"cash and atm", "cash & atm", "atm", "cash", "atm withdrawal", "cash withdrawal"}
CASH_WITHDRAWAL_RE = re.compile(r"\b(atm|cash withdrawal)\b", re.I)

ALLOWED_INCOME_CATEGORY_KINDS = {
    "paychecks": "earned_income",
    "dividends and capital gains": "investment_income",
    "other income": "other_income",
    "interest": "investment_income",
}

ALLOWED_INCOME_CATEGORIES = [
    "Paychecks",
    "<note name> Annual Note P&I",
    "Dividends and Capital Gains",
    "other Income",
    "Interest",
]


def _read_dataset(root: str | Path, name: str, columns: list[str]) -> list[dict[str, str]]:
    """Rows of the plan table ``name`` behind the workspace ``input`` folder ``root``, in file
    order, only the YTD file's own columns (as text); ``[]`` when the plan has no rows."""
    return [{col: str(raw.get(col, "") or "") for col in columns}
            for raw in dataset_rows_for_input_dir(root, name)]


def _read_rows(raw_rows: list[dict[str, Any]], columns: list[str]) -> list[dict[str, str]]:
    return [{col: str(raw.get(col, "") or "") for col in columns} for raw in raw_rows]


def _write_dataset(root: str | Path, name: str, columns: list[str], rows: list[dict[str, Any]]) -> None:
    """Replace the plan table ``name`` behind ``root`` (created when missing) with ``rows``."""
    write_dataset_rows_for_input_dir(root, name, [
        {col: str(row.get(col, "") if row.get(col, "") is not None else "") for col in columns} for row in rows
    ])


def _current_year(today: date | None = None) -> int:
    return (today or _platform_runtime.today()).year


def _is_current_year_transaction(row: dict[str, Any], *, today: date | None = None) -> bool:
    d = parse_date(row.get("Date"))
    return bool(d and d.year == _current_year(today))


def read_transactions(root: str | Path, *, current_year_only: bool = False, today: date | None = None) -> list[dict[str, str]]:
    """Return all imported transactions.

    Historically this defaulted to filtering out any transaction not dated in
    the current calendar year, which meant only current-year rows were ever
    persisted. All historical transactions are now imported and retained so
    the "Last Year / YTD" actuals toggle has real prior-year data to show.
    Pass ``current_year_only=True`` explicitly for call sites that still need
    the old current-year-only view.
    """
    rows = _read_dataset(root, "ytd_transactions", TRANSACTION_COLUMNS)
    if current_year_only:
        rows = [r for r in rows if _is_current_year_transaction(r, today=today)]
    return rows


def write_transactions(root: str | Path, rows: list[dict[str, Any]], *, current_year_only: bool = False, today: date | None = None) -> None:
    cleaned = [normalize_transaction(r) for r in rows]
    if current_year_only:
        cleaned = [r for r in cleaned if _is_current_year_transaction(r, today=today)]
    _write_dataset(root, "ytd_transactions", TRANSACTION_COLUMNS, cleaned)


def read_account_setup(root: str | Path) -> list[dict[str, str]]:
    return _read_dataset(root, "ytd_account_setup", ACCOUNT_SETUP_COLUMNS)


# What the broker files record for an Investment account. Cash that moves in or out of the account (transfers,
# contributions, employer match, fees, other income) is not in them, so Monarch's rows for it are kept.
BROKER_COVERED_CATEGORIES = frozenset({"buy", "sell", "dividends & capital gains", "interest"})


def investment_account_names(root: str | Path) -> set[str]:
    """Lower-cased names of the accounts whose Role is Investment."""
    return {r["Account"].strip().lower() for r in read_account_setup(root) if r.get("Role") == "Investment" and r.get("Account", "").strip()}


def is_broker_writeback(row: dict[str, Any]) -> bool:
    """A row written from a broker file by ``ytd_broker_writeback`` (its ``Monarch Id`` starts ``broker:``)."""
    return str(row.get("Monarch Id") or "").startswith("broker:")


def is_broker_covered(row: dict[str, Any], investment: set[str]) -> bool:
    """A Monarch / uploaded row of an Investment account that the broker files already record. The rows written
    from the broker files themselves (``is_broker_writeback``) are their record, so they are never covered."""
    return (not is_broker_writeback(row)
            and str(row.get("Account", "")).strip().lower() in investment
            and str(row.get("Category", "")).strip().lower() in BROKER_COVERED_CATEGORIES)


def purge_investment_transactions(root: str | Path) -> int:
    """Delete the stored trade, dividend and interest rows of Investment-role accounts (the broker files record
    those); their cash movements stay. Returns how many were removed."""
    names, removed = investment_account_names(root), [0]

    def _keep(rows: list[dict[str, str]]) -> list[dict[str, str]]:
        kept = [r for r in rows if not is_broker_covered(r, names)]
        removed[0] = len(rows) - len(kept)
        return kept

    if names:
        transform_dataset_rows_for_input_dir(root, "ytd_transactions", _keep)
    return removed[0]


def write_account_setup(root: str | Path, rows: list[dict[str, Any]]) -> None:
    cleaned = []
    seen = set()
    for raw in rows:
        row = normalize_account_setup(raw)
        acct = row["Account"].strip()
        if not acct:
            continue
        key = acct.lower()
        if key in seen:
            continue
        seen.add(key)
        cleaned.append(row)
    _write_dataset(root, "ytd_account_setup", ACCOUNT_SETUP_COLUMNS, cleaned)
    # A Role or Mapped Investment Account change moves where broker-file income is written.
    from . import ytd_broker_writeback  # noqa: PLC0415 - it imports this module's helpers lazily
    ytd_broker_writeback.sync_quietly(root)


def read_import_history(root: str | Path) -> list[dict[str, str]]:
    return _read_dataset(root, "ytd_import_history", IMPORT_HISTORY_COLUMNS)


def append_import_history(root: str | Path, row: dict[str, Any]) -> None:
    append_dataset_row_for_input_dir(root, "ytd_import_history", {
        col: str(row.get(col, "") if row.get(col, "") is not None else "") for col in IMPORT_HISTORY_COLUMNS
    })


def parse_date(value: Any) -> date | None:
    text = str(value or "").strip()
    if not text:
        return None
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text[:10]).date()
    except Exception:
        return None


def format_date(d: date | None) -> str:
    return d.isoformat() if d else ""


def parse_money(value: Any) -> float:
    text = str(value or "").strip()
    if not text:
        return 0.0
    neg = False
    if text.startswith("(") and text.endswith(")"):
        neg = True
        text = text[1:-1]
    text = text.replace("$", "").replace(",", "").strip()
    try:
        val = float(text)
    except Exception:
        val = 0.0
    return -abs(val) if neg else val


def parse_percent(value: Any, default: float = 0.0) -> float:
    text = str(value or "").strip()
    if not text:
        return default
    is_pct = text.endswith("%")
    text = text.replace("%", "").replace(",", "").strip()
    try:
        val = float(text)
    except Exception:
        return default
    return val / 100.0 if is_pct else val


def normalize_money(value: Any) -> str:
    val = parse_money(value)
    if abs(val) < 0.005:
        return "0"
    return f"{val:.2f}".rstrip("0").rstrip(".")


def normalize_transaction(raw: dict[str, Any]) -> dict[str, str]:
    row = {col: str(raw.get(col, "") if raw.get(col, "") is not None else "") for col in TRANSACTION_COLUMNS}
    d = parse_date(row["Date"])
    row["Date"] = format_date(d) if d else row["Date"].strip()
    row["Amount"] = normalize_money(row["Amount"])
    for col in TRANSACTION_COLUMNS:
        if col not in {"Date", "Amount"}:
            row[col] = str(row[col] or "").strip()
    return row


def normalize_account_setup(raw: dict[str, Any]) -> dict[str, str]:
    row = {col: str(raw.get(col, "") if raw.get(col, "") is not None else "") for col in ACCOUNT_SETUP_COLUMNS}
    role = row["Role"].strip() or "Cash / spending"
    role_low = role.lower().replace("_", " ").replace("-", " ")
    role_aliases = {
        "cash": "Cash / spending",
        "cash spending": "Cash / spending",
        "spending": "Cash / spending",
        "transaction": "Cash / spending",
        "investment account": "Investment",
        "investments": "Investment",
        "annuity/pension": "Annuity/Pension",
        "annuity pension": "Annuity/Pension",
        "annuity": "Annuity",
        "annuities": "Annuity",
        "pension": "Pension",
        "pensions": "Pension",
        "social security": "Social Security",
        "ss": "Social Security",
        "offline": "Offline asset",
        "offline asset": "Offline asset",
        "real estate": "Real estate",
        "property": "Real estate",
        "business": "Business interest",
        "business interest": "Business interest",
        "note": "Note receivable",
        "note receivable": "Note receivable",
        "credit card": "Credit card",
        "credit cards": "Credit card",
        "cc": "Credit card",
        "mortgage": "Mortgage",
        "heloc": "HELOC",
        "home equity line": "HELOC",
        "loan": "Loan",
        "loans": "Loan",
        "liability": "Other liability",
        "liabilities": "Other liability",
        "debt": "Other liability",
        "other liability": "Other liability",
        "income": "Income source",
        "income source": "Income source",
    }
    if "ignore" in role_low or "exclude" in role_low:
        role = "Ignore"
    elif "invest" in role_low or "brokerage" in role_low or "ira" in role_low or "401" in role_low:
        role = "Investment"
    else:
        role = role_aliases.get(role_low, role if role in ROLE_OPTIONS else "Cash / spending")
    row["Role"] = role
    d = parse_date(row["Prior Year End Date"])
    row["Prior Year End Date"] = format_date(d) if d else row["Prior Year End Date"].strip()
    row["Prior Year End Balance"] = normalize_money(row["Prior Year End Balance"])
    # Historical packages used both labels.  Keep both columns so older files
    # import cleanly, but make Current Value the canonical calculation field.
    current_raw = row.get("Current Value") or row.get("Current Balance")
    row["Current Value"] = normalize_money(current_raw)
    row["Current Balance"] = row["Current Value"]
    if row["Role"] == "Investment":
        # Investment current value is derived from mapped client_holdings.csv accounts,
        # not entered manually in account setup. Keep manual value only as a fallback
        # when no mapped holding account is available.
        pass
    for col in ["Account", "Mapped Investment Account", "Notes"]:
        row[col] = row[col].strip()
    row["Tax Treatment"] = TAX_TREATMENT_LABELS.get(row["Tax Treatment"].strip().lower(), "")
    row["After-Tax Premium"] = normalize_money(row["After-Tax Premium"]) if row["After-Tax Premium"].strip() else ""
    # Blank means not entered; only an Investment row has cash to start from.
    row["Prior Year End Cash"] = (normalize_money(row["Prior Year End Cash"])
                                  if row["Role"] == "Investment" and row["Prior Year End Cash"].strip() else "")
    return row


def csv_template() -> str:
    return _tcsv.rows_to_text([
        TRANSACTION_COLUMNS,
        ["2026-01-15", "Sample Grocery", "Groceries", "Checking", "Bank CSV", "", "-125.43", "", "Household"],
        ["2026-01-31", "Sample Refund", "Groceries", "Checking", "Bank CSV", "", "25.00", "", "Household"],
    ])


def load_transactions_from_csv_text(text: str) -> tuple[list[dict[str, str]], list[str]]:
    text = text or ""
    # A UTF-8 BOM (common from Excel/broker CSV exports, and preserved by some
    # browser FileReader/upload paths) attaches to the first header cell
    # ('Date' becomes '﻿Date'), which fails the exact-header-match check
    # below and rejects an otherwise well-formed file with "received 0" rows.
    # Same bug class as client_holdings.csv's BOM issue -- strip it here since
    # this path receives raw text (not a file we control the open() call for).
    if text.startswith("﻿"):
        text = text[1:]
    reader = _tcsv.dict_reader(text)
    if not reader.fieldnames:
        return [], ["CSV is empty or missing a header row."]
    actual = [str(x or "").strip() for x in reader.fieldnames]

    # Ticket 279. This used to demand an exact, ordered, case-sensitive match on
    # all nine columns and then report only the EXPECTED header -- so a user
    # seeing "received 0" had no way to tell whether their file had a renamed
    # column, an extra one, a different order, or different capitalization.
    #
    # Accept anything unambiguously correct (any order, any case, surrounding
    # whitespace, extra columns, absent OPTIONAL columns -- normalize_transaction
    # already fills missing keys with ""), and when it does fail, say what is
    # actually wrong.
    canon = {c.strip().lower(): c for c in TRANSACTION_COLUMNS}
    mapping: dict[str, str] = {}
    dupes: list[str] = []
    # Keyed by the ORIGINAL fieldname: DictReader keys each row by the raw
    # header text, so a stripped key here would silently drop a column whose
    # header carried surrounding whitespace.
    for name in (reader.fieldnames or []):
        name = str(name or "")
        target = canon.get(name.strip().lower())
        if target is None:
            continue  # extra column: ignored, not fatal
        if target in mapping.values():
            dupes.append(target)
        else:
            mapping[name] = target
    if dupes:
        return [], [
            "CSV has more than one column named: " + ", ".join(sorted(set(dupes)))
            + ". Remove the duplicate so the right value is imported."
        ]
    missing = [c for c in REQUIRED_TRANSACTION_COLUMNS if c not in mapping.values()]
    if missing:
        return [], [
            "CSV is missing required column(s): " + ", ".join(missing)
            + ". Header received: " + (", ".join(actual) if actual else "(none)")
            + ". Expected columns: " + ", ".join(TRANSACTION_COLUMNS)
            + " (order does not matter; extra columns are ignored; only "
            + ", ".join(REQUIRED_TRANSACTION_COLUMNS) + " are required)."
        ]

    rows = []
    errors = []
    for i, raw in enumerate(reader, start=2):
        raw = {mapping[k]: v for k, v in raw.items() if k in mapping}
        row = _mask_transaction_text(normalize_transaction(raw))
        if not row["Date"] and not row["Merchant"] and not row["Amount"]:
            continue
        d = parse_date(row["Date"])
        if not d:
            errors.append(f"Row {i}: Date is invalid or missing.")
        rows.append(row)
    return rows, errors


_FREE_TEXT_COLUMNS = ("Merchant", "Original Statement", "Notes")


def _mask_transaction_text(row: dict[str, Any]) -> dict[str, Any]:
    """Cue-word account references in the free-text columns become ``\u2026NNNN`` (account-number protection).
    Payment and trace ids carry no cue and are left alone, so de-duplication is unaffected."""
    for col in _FREE_TEXT_COLUMNS:
        if row.get(col):
            row[col] = _mask_account_text(row[col])
    return row


def transaction_hash(row: dict[str, Any]) -> str:
    # Hash the masked text so a stored (not yet redacted) row and its masked re-import still match.
    norm = _mask_transaction_text(dict(normalize_transaction(row)))
    payload = "\u241f".join(str(norm.get(col, "")) for col in _HASH_COLUMNS)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()


def incremental_window_skips(d: date | None, latest_existing: date | None, existing_years: set[int]) -> bool:
    """Incremental imports only take rows newer than the latest stored transaction,
    so edited or deleted rows are not resurrected -- but only for years already
    loaded. A year with no stored rows is a backfill (e.g. last year's history)
    and is accepted, still subject to duplicate-hash skipping."""
    return bool(latest_existing and d and d <= latest_existing and d.year in existing_years)


def import_transactions(root: str | Path, text: str, mode: str = "replace", *, today: date | None = None) -> dict[str, Any]:
    """Import transactions from CSV text.

    All rows with a valid date are imported regardless of calendar year — the
    app retains full transaction history so actuals can be viewed for either
    the current year-to-date or the prior calendar year. Rows are only
    skipped when their Date is missing/unparseable.
    """
    incoming_all, errors = load_transactions_from_csv_text(text)
    if errors:
        return {"success": False, "errors": errors[:50], "received": len(incoming_all)}
    current_year = _current_year(today)
    incoming = []
    skipped_not_current_year = 0
    for row in incoming_all:
        d = parse_date(row.get("Date"))
        if not d:
            skipped_not_current_year += 1
            continue
        incoming.append(row)
    investment = investment_account_names(root)
    skipped_investment = sum(1 for r in incoming if is_broker_covered(r, investment))
    incoming = [r for r in incoming if not is_broker_covered(r, investment)]
    mode = str(mode or "replace").strip().lower()
    existing = read_transactions(root, today=today)
    existing_hashes = {transaction_hash(r) for r in existing}
    # Broker-file rows are not part of the uploaded history: they neither move the incremental window nor go
    # away with a replace (they follow the broker imports; see ytd_broker_writeback).
    writeback = [r for r in existing if is_broker_writeback(r)]
    existing_dates = [parse_date(r.get("Date")) for r in existing if parse_date(r.get("Date")) and not is_broker_writeback(r)]
    latest_existing = max(existing_dates or [None])
    existing_years = {d.year for d in existing_dates}
    added = []
    skipped = skipped_not_current_year
    if mode in {"replace", "reload", "delete_all_and_reload"}:
        final = incoming + writeback
        added = incoming
    else:
        final = list(existing)
        for row in incoming:
            d = parse_date(row.get("Date"))
            if incremental_window_skips(d, latest_existing, existing_years):
                skipped += 1
                continue
            # Owner decision R1214 W0-05 (2026-12-16): only rows stored before this import count as duplicates.
            # Identical rows inside one file are separate purchases (two same-day coffees), as in replace mode;
            # Remove Duplicates is there for a file that really repeats itself.
            if transaction_hash(row) in existing_hashes:
                skipped += 1
                continue
            final.append(row)
            added.append(row)
    final.sort(key=lambda r: (format_date(parse_date(r.get("Date"))) or "9999-12-31", r.get("Account", ""), r.get("Merchant", "")))
    write_transactions(root, final, today=today)
    ensure_account_setup_for_transactions(root, today=today)
    purge_investment_transactions(root)
    all_dates = [parse_date(r.get("Date")) for r in final if parse_date(r.get("Date"))]
    append_import_history(root, {
        "Loaded At": datetime.now().isoformat(timespec="seconds"),
        "Mode": mode,
        "Rows Received": len(incoming_all),
        "Rows Added": len(added),
        "Rows Skipped": skipped,
        "Earliest Transaction Date": format_date(min(all_dates) if all_dates else None),
        "Latest Transaction Date": format_date(max(all_dates) if all_dates else None),
        "Notes": f"Transactions imported from UI upload. Kept {len(incoming)} row(s) with valid dates (all years); skipped {skipped_not_current_year} row(s) with missing/invalid dates; left out {skipped_investment} trade/dividend/interest row(s) of Investment accounts (broker files are their record).",
    })
    return {
        "success": True,
        "received": len(incoming_all),
        "added": len(added),
        "skipped": skipped,
        "skipped_not_current_year": skipped_not_current_year,
        "current_year": current_year,
        "total": len(final),
        "earliest": format_date(min(all_dates) if all_dates else None),
        "latest": format_date(max(all_dates) if all_dates else None),
    }


def ensure_account_setup_for_transactions(root: str | Path, *, today: date | None = None) -> list[dict[str, str]]:
    txns = read_transactions(root, today=today)
    setup = read_account_setup(root)
    by_acct = {r.get("Account", "").strip().lower(): r for r in setup if r.get("Account", "").strip()}
    changed = False
    prior_year = _current_year(today) - 1
    default_date = date(prior_year, 12, 31).isoformat()
    for acct in sorted({str(r.get("Account", "") or "").strip() for r in txns if str(r.get("Account", "") or "").strip()}):
        key = acct.lower()
        if key not in by_acct:
            by_acct[key] = normalize_account_setup({
                "Account": acct,
                "Role": "Cash / spending",
                "Mapped Investment Account": "",
                "Prior Year End Date": default_date,
                "Prior Year End Balance": "0",
                "Current Value": "0",
                "Notes": "Created from transaction upload.",
            })
            changed = True
    if changed:
        write_account_setup(root, list(by_acct.values()))
    return read_account_setup(root)


def _transaction_content_differs(a: dict[str, Any], b: dict[str, Any]) -> bool:
    return any(str(a.get(col, "")) != str(b.get(col, "")) for col in TRANSACTION_COLUMNS)


def _identity_key(row: dict[str, str]) -> tuple[str, str, str, str]:
    """Who/when/how-much of a transaction, ignoring everything a Monarch edit
    can change (category, notes, tags, owner, statement text)."""
    return (
        row.get("Date", ""),
        row.get("Account", "").strip().lower(),
        row.get("Amount", ""),
        row.get("Merchant", "").strip().lower(),
    )


def _collapse_id_twins(rows: list[dict[str, str]]) -> tuple[list[dict[str, str]], int]:
    """Drop the stale id-less copy of a transaction that now also exists with a
    Monarch id (same identity key). Collapsed only when the id-less and
    id-bearing counts for an identity are equal (a clean pairing, including
    several genuinely separate same-day/same-amount purchases); any other
    imbalance is left untouched."""
    groups: dict[tuple[str, str, str, str], list[int]] = {}
    for i, r in enumerate(rows):
        groups.setdefault(_identity_key(r), []).append(i)
    drop: set[int] = set()
    for idxs in groups.values():
        idless = [i for i in idxs if not rows[i].get("Monarch Id")]
        with_id = [i for i in idxs if rows[i].get("Monarch Id")]
        if idless and len(idless) == len(with_id):
            drop.update(idless)
    return [r for i, r in enumerate(rows) if i not in drop], len(drop)


def upsert_transactions_by_monarch_id(
    root: str | Path, incoming_rows: list[dict[str, Any]], *, today: date | None = None
) -> dict[str, Any]:
    """Merge Monarch-sourced rows into storage, keyed on a stored Monarch id.

    Unlike ``import_transactions`` (content-hash dedup, append-only), this
    upserts: a row whose "Monarch Id" already exists and whose content
    changed replaces the stored row in place; an unseen "Monarch Id" is
    added; a row with no "Monarch Id" falls back to the existing hash-based
    "add if new and after the latest existing date" behavior so a
    non-Monarch row slipping into this path can't crash the import.

    Adoption (first-run overlap): if an incoming row's Monarch id is unknown
    AND its content exactly matches one, and only one, existing id-less row
    (e.g. a transaction the user already uploaded manually, before Monarch
    auto-update was ever enabled, for the same overlap window Monarch's own
    first pull covers), that existing row is backfilled with the Monarch id
    in place rather than appended as a duplicate. Matching is exact-content
    first; failing that, a row edited in Monarch since it was stored (e.g.
    re-categorized) is adopted by its identity key (date, account, amount,
    merchant) -- but only when that key picks out exactly one id-less stored
    row for each incoming row (equal counts, paired off in order), so a
    different number of same-day purchases is never guessed at. Adopting replaces the stored row with
    Monarch's current version, so the edit lands instead of becoming a
    duplicate. Afterwards any id-less row left as a clean 1:1 twin of an
    id-bearing row is dropped.

    ``incoming_rows`` are already mapped to the internal column names (see
    the Monarch field-mapping loader) -- this function only merges, it does
    not know about Monarch's own column names.
    """
    investment = investment_account_names(root)
    normalized_incoming = [_mask_transaction_text(normalize_transaction(r)) for r in incoming_rows if not is_broker_covered(normalize_transaction(r), investment)]
    skipped_investment = len(incoming_rows) - len(normalized_incoming)
    merged: dict[str, Any] = {}

    def _merge(stored: list[dict[str, str]]) -> list[dict[str, Any]]:
        existing = [normalize_transaction(r) for r in stored]
        by_monarch_id = {r["Monarch Id"]: i for i, r in enumerate(existing) if r.get("Monarch Id")}
        existing_hashes = {transaction_hash(r) for r in existing}
        latest_existing = max([parse_date(r.get("Date")) for r in existing
                               if parse_date(r.get("Date")) and not is_broker_writeback(r)] or [None])

        # Hash -> index, but only for a hash that identifies exactly one id-less
        # existing row -- an ambiguous hash (two id-less rows with identical
        # content, e.g. two genuinely separate same-day/same-amount purchases)
        # is deliberately excluded rather than guessed at.
        idless_hash_counts: dict[str, int] = {}
        idless_hash_to_index: dict[str, int] = {}
        for i, r in enumerate(existing):
            if r.get("Monarch Id"):
                continue
            h = transaction_hash(r)
            idless_hash_counts[h] = idless_hash_counts.get(h, 0) + 1
            idless_hash_to_index[h] = i
        adoptable_hashes = {h for h, count in idless_hash_counts.items() if count == 1}

        # Identity-key adoption (see docstring): unique among id-less stored rows
        # and among incoming id-bearing rows.
        idless_key_to_index: dict[tuple[str, str, str, str], list[int]] = {}
        for i, r in enumerate(existing):
            if not r.get("Monarch Id"):
                idless_key_to_index.setdefault(_identity_key(r), []).append(i)
        incoming_key_counts: dict[tuple[str, str, str, str], int] = {}
        idless_key_totals = {k: len(v) for k, v in idless_key_to_index.items()}
        for r in normalized_incoming:
            if r.get("Monarch Id", "").strip():
                k = _identity_key(r)
                incoming_key_counts[k] = incoming_key_counts.get(k, 0) + 1

        added: list[dict[str, str]] = []
        updated: list[dict[str, str]] = []
        adopted: list[dict[str, str]] = []
        skipped = 0
        invalid_date_rows = 0

        for row in normalized_incoming:
            d = parse_date(row.get("Date"))
            if not d:
                invalid_date_rows += 1
                continue
            monarch_id = row.get("Monarch Id", "").strip()
            if monarch_id:
                idx = by_monarch_id.get(monarch_id)
                if idx is None:
                    h = transaction_hash(row)
                    adopt_idx = idless_hash_to_index.get(h) if h in adoptable_hashes else None
                    if adopt_idx is not None:
                        existing_hashes.discard(transaction_hash(existing[adopt_idx]))
                        existing[adopt_idx] = row
                        by_monarch_id[monarch_id] = adopt_idx
                        existing_hashes.add(h)
                        adoptable_hashes.discard(h)  # this id-less row is now claimed
                        adopted.append(row)
                    else:
                        key = _identity_key(row)
                        key_matches = idless_key_to_index.get(key, [])
                        if key_matches and idless_key_totals.get(key) == incoming_key_counts.get(key):
                            key_idx = key_matches.pop(0)
                            existing_hashes.discard(transaction_hash(existing[key_idx]))
                            existing[key_idx] = row
                            by_monarch_id[monarch_id] = key_idx
                            existing_hashes.add(h)
                            adopted.append(row)
                        else:
                            existing.append(row)
                            by_monarch_id[monarch_id] = len(existing) - 1
                            existing_hashes.add(transaction_hash(row))
                            added.append(row)
                elif _transaction_content_differs(existing[idx], row):
                    existing[idx] = row
                    updated.append(row)
                # else: identical content under the same Monarch id -- no-op.
            else:
                h = transaction_hash(row)
                if (latest_existing and d <= latest_existing) or h in existing_hashes:
                    skipped += 1
                    continue
                existing.append(row)
                existing_hashes.add(h)
                added.append(row)

        existing, collapsed = _collapse_id_twins(existing)
        existing.sort(key=lambda r: (format_date(parse_date(r.get("Date"))) or "9999-12-31", r.get("Account", ""), r.get("Merchant", "")))
        merged.update(added=added, updated=updated, adopted=adopted, skipped=skipped,
                      invalid_date_rows=invalid_date_rows, collapsed=collapsed, existing=existing)
        return existing

    # Read, merge and replace in ONE plan-file transaction: the headless Monarch import is a
    # separate process on the same plan file, so a UI edit in between must not be lost.
    transform_dataset_rows_for_input_dir(
        root, "ytd_transactions", lambda rows: _merge(_read_rows(rows, TRANSACTION_COLUMNS))
    )
    added, updated, adopted = merged["added"], merged["updated"], merged["adopted"]
    skipped, invalid_date_rows, collapsed = merged["skipped"], merged["invalid_date_rows"], merged["collapsed"]
    existing = merged["existing"]
    ensure_account_setup_for_transactions(root, today=today)
    purged = purge_investment_transactions(root)
    all_dates = [parse_date(r.get("Date")) for r in existing if parse_date(r.get("Date"))]
    total_skipped = skipped + invalid_date_rows + skipped_investment
    append_import_history(root, {
        "Loaded At": datetime.now().isoformat(timespec="seconds"),
        "Mode": "monarch_auto",
        "Rows Received": len(incoming_rows),
        "Rows Added": len(added),
        "Rows Skipped": total_skipped,
        "Earliest Transaction Date": format_date(min(all_dates) if all_dates else None),
        "Latest Transaction Date": format_date(max(all_dates) if all_dates else None),
        "Notes": (
            f"Monarch auto-update: {len(added)} added, {len(updated)} updated, "
            f"{len(adopted)} adopted (matched to an existing manually-entered row), "
            f"{collapsed} stale duplicate(s) removed, "
            f"{total_skipped} skipped ({skipped_investment} Investment-account trade/dividend/interest rows, which come from broker files); "
            f"{purged} stored Investment-account row(s) removed."
        ),
        "Rows Updated": str(len(updated) + len(adopted)),
    })
    return {
        "success": True,
        "received": len(incoming_rows),
        "added": len(added),
        "updated": len(updated),
        "adopted": len(adopted),
        "duplicates_removed": collapsed,
        "skipped": total_skipped,
        "skipped_investment": skipped_investment,
        "purged_investment": purged,
        "invalid_date_rows": invalid_date_rows,
        "total": len(existing),
        "earliest": format_date(min(all_dates) if all_dates else None),
        "latest": format_date(max(all_dates) if all_dates else None),
    }


def transaction_text(row: dict[str, Any]) -> str:
    return " ".join(str(row.get(k, "")) for k in ("Category", "Tags", "Merchant", "Notes", "Original Statement")).lower()


def _norm_label(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def _income_category_key(value: Any) -> str:
    text = _norm_label(value)
    text = re.sub(r"\s*&\s*", " and ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


# A note receivable's payments arrive as "<note name> Annual Note P&I", the note's own name first.
NOTE_INCOME_CATEGORY_RE = re.compile(r"\bannual note p and i$")


def income_kind_for_category(row: dict[str, Any]) -> str | None:
    """Return the YTD income bucket for explicit income categories only."""
    key = _income_category_key(row.get("Category"))
    if NOTE_INCOME_CATEGORY_RE.search(key):
        return "note_receivable_income"
    return ALLOWED_INCOME_CATEGORY_KINDS.get(key)


def is_cash_withdrawal(row: dict[str, Any]) -> bool:
    """Return True for outgoing ATM/cash withdrawals, which are always spending."""
    if parse_money(row.get("Amount")) >= 0:
        return False
    if _norm_label(row.get("Category")) in CASH_WITHDRAWAL_CATEGORIES:
        return True
    return bool(CASH_WITHDRAWAL_RE.search(" ".join(str(row.get(k, "")) for k in ("Merchant", "Original Statement"))))


def is_ignored_ytd_spending_flow(row: dict[str, Any]) -> bool:
    """Return True for bookkeeping/investment-flow rows that must not count as spending.

    The exact category check intentionally handles generic categories such as
    ``Buy`` and ``Sell`` without excluding normal merchants such as Best Buy.
    Phrase checks below catch common transfer/contribution text in statement
    descriptions even when the Category field is less specific.
    """
    if is_cash_withdrawal(row):
        return False
    category = _norm_label(row.get("Category"))
    if category in EXCLUDED_SPENDING_CATEGORIES:
        return True
    return bool(TRANSFER_RE.search(transaction_text(row)))


def classify_cash_transaction(row: dict[str, Any]) -> str:
    # Finding N9 (system review 2026-09-07, Wave 6 item W6-10): the Monarch
    # export sign convention this function assumes -- negative amount =
    # spending/debit (money left the account), positive amount = income/
    # credit/refund (money arrived) -- was never asserted anywhere in
    # tests/, only implicit in this branching. Pinned by
    # tests/test_monarch_transaction_sign_convention_contract.py.
    amount = parse_money(row.get("Amount"))
    text = transaction_text(row)
    if is_cash_withdrawal(row):
        return "spending"
    if is_ignored_ytd_spending_flow(row):
        return "transfer"
    if TAX_RE.search(text):
        return "tax"
    income_kind = income_kind_for_category(row)
    if amount > 0 and income_kind:
        return income_kind
    # Free-text Notes ("50% of carpet - deposit", "Cash in Sitges") must not turn spending into an
    # investment transfer; only the explicit invest-deposit/withdrawal override counts there.
    flow_text = " ".join(str(row.get(k, "")) for k in ("Category", "Tags", "Merchant", "Original Statement"))
    if (INVESTMENT_DEPOSIT_RE.search(flow_text) or INVESTMENT_WITHDRAWAL_RE.search(flow_text)
            or FORCED_FLOW_TAG_RE.search(str(row.get("Notes", "") or ""))):
        return "transfer"
    if amount > 0:
        # Positive flows in cash/spending accounts are treated as merchant/category
        # refunds unless their Category is one of the explicit YTD income categories.
        return "spending_refund"
    if amount < 0:
        return "spending"
    return "neutral"


# Money moved from an IRA/401k into an annuity stays in net worth but leaves the liquid balance.
# That shows in Liquid Investments and Cash (a balance drop) and must NOT appear in Investment
# Net Flows, even when the row also carries an invest-withdrawal tag or a "wire out" description.
ANNUITY_MOVE_RE = re.compile(r"\b(?:to|into)\s+(?:an?\s+)?annuit(?:y|ies)\b", re.I)

FORCED_FLOW_TAG_RE = re.compile(r"\binvest(?:ment)?[- ](deposit|withdrawal)\b", re.I)


def is_annuity_move(row: dict[str, Any]) -> bool:
    """True when the row describes a transfer into an annuity (merchant, statement, notes or tags)."""
    return bool(ANNUITY_MOVE_RE.search(" ".join(
        str(row.get(k, "") or "") for k in ("Merchant", "Original Statement", "Notes", "Tags"))))


def forced_flow_kind(row: dict[str, Any]) -> str | None:
    """``investment_deposit`` / ``investment_withdrawal`` when the row's Monarch tag (or note)
    says ``invest-deposit`` / ``invest-withdrawal``, else None. A tag the user adds beats any
    text guess, e.g. for an IRA-to-annuity wire or an HSA excess-contribution return whose
    statement text no pattern recognises."""
    if is_annuity_move(row):
        return None
    override = FORCED_FLOW_TAG_RE.search(f"{row.get('Tags', '')} {row.get('Notes', '')}")
    if not override:
        return None
    return "investment_deposit" if override.group(1).lower() == "deposit" else "investment_withdrawal"


def flow_account_for_cash_row(row: dict[str, Any], setup_map: dict[str, dict[str, Any]]) -> str:
    """The Investment account a tagged checking-side row moved money into or out of.

    Monarch often has only the checking leg of a contribution. The user names the investment
    account in the row's Notes (``Trust - Matt``); the longest Investment-role account name found
    there wins. With none named the flow is kept, labelled by the checking account it came from,
    so it still reaches the total rather than vanishing."""
    notes = str(row.get("Notes", "") or "").lower()
    named = [a for a, r in setup_map.items()
             if str(r.get("Role", "") or "") == "Investment" and a and a in notes]
    if named:
        best = max(named, key=len)
        return str(setup_map[best].get("Account") or best).strip()
    return f"Unassigned investment (via {account_label(row)})"


TAGGED_LEG_WINDOW_DAYS = 3


def _tagged_investment_legs(ytd_rows, setup_map) -> list[tuple[str, date, float, str]]:
    """``(kind, date, abs amount, account)`` for each Investment-account row carrying a flow tag."""
    legs = []
    for _idx, d, row in ytd_rows:
        account = account_label(row)
        if str(setup_map.get(account.lower(), {}).get("Role", "") or "") != "Investment":
            continue
        kind = forced_flow_kind(row)
        if kind:
            legs.append((kind, d, round(abs(parse_money(row.get("Amount"))), 2), account.lower()))
    return legs


def _investment_leg_already_counts(kind, d, amount, row, setup_map, legs) -> bool:
    """True when a tagged Investment-account row mirrors this tagged checking-side row: same
    flow kind and amount, within a few days, in the account its Notes name (any account when
    Notes name none). The user tagged both legs of one movement; it must count once."""
    target = flow_account_for_cash_row(row, setup_map).lower()
    unnamed = target.startswith("unassigned investment")
    amt = round(abs(amount), 2)
    return any(k == kind and abs(a - amt) < 0.005 and abs((ld - d).days) <= TAGGED_LEG_WINDOW_DAYS
               and (unnamed or acct == target) for k, ld, a, acct in legs)


def classify_investment_transaction(row: dict[str, Any]) -> str:
    amount = parse_money(row.get("Amount"))
    if is_broker_writeback(row):
        # Broker-file income: its category is exact and a negative row is a reversal, not a withdrawal.
        return income_kind_for_category(row) or "transfer"
    if is_annuity_move(row):
        return "transfer"
    forced = forced_flow_kind(row)
    if forced:
        return forced
    text = transaction_text(row)
    if TAX_RE.search(text):
        return "tax"
    income_kind = income_kind_for_category(row)
    if amount > 0 and income_kind:
        return income_kind
    if INVESTMENT_WITHDRAWAL_RE.search(text):
        return "investment_withdrawal"
    if INVESTMENT_DEPOSIT_RE.search(text):
        return "investment_deposit"
    if is_ignored_ytd_spending_flow(row):
        return "transfer"
    # Unclassified positive/negative investment-account cash movements are not
    # YTD income. Keep them out of the income chart and cashflow diagnostics
    # unless the category/text explicitly identifies a deposit or withdrawal.
    if amount != 0:
        return "transfer"
    return "neutral"


# A row tagged/noted like this is never counted as an investment deposit or withdrawal.
PASSTHROUGH_TAG_RE = re.compile(r"\b(invest(?:ment)?[- ]to[- ]invest(?:ment)?|pass[- ]?through)\b", re.I)
PASSTHROUGH_MATCH_WINDOW_DAYS = 30
PASSTHROUGH_NEAR_MATCH_TOLERANCE = 100.0
# Payroll-side contributions (employee deferral, employer match, 401k/403b) arrive from
# the paycheck/employer, never through checking, so they are never pass-through candidates.
PAYROLL_CONTRIBUTION_RE = re.compile(r"\b(employee deferral|employer|payroll|40[13]\s*\(?[kb]\)?)", re.I)


def account_label(row: dict[str, Any]) -> str:
    """The row's account name, with a stable placeholder for blank ones."""
    return str(row.get("Account", "") or "").strip() or "Unassigned"


def passthrough_pair_key(w_date, w_acct: str, w_amt: float, d_date, d_acct: str, d_amt: float) -> str:
    """Stable id for a withdrawal/deposit candidate pair (survives re-imports)."""
    return f"{w_date.isoformat()}|{w_acct}|{w_amt:.2f}>{d_date.isoformat()}|{d_acct}|{d_amt:.2f}"


def investment_passthrough_review(ytd_rows, setup_map, decisions=None) -> tuple[set[int], list[dict[str, Any]]]:
    """Find investment-to-investment moves routed through checking.

    Such money never leaves the investment side, so it must not count as a
    withdrawal (or a contribution). Returns ``(excluded_indexes, review)``.
    A row is excluded when:
      * the user tags it (Tags/Notes contain ``invest-to-invest`` or ``pass-through``),
        and so is its same-amount counterpart in a different Investment account;
      * auto-match: a withdrawal from one Investment account and a deposit into a
        *different* Investment account with the **same amount** within
        ``PASSTHROUGH_MATCH_WINDOW_DAYS`` days (each row matches at most once).
        Payroll-style deposits (employee deferral, employer match, 401k/403b) are
        never candidates -- they do not come through checking;
      * near-match the user approved: amounts within ``PASSTHROUGH_NEAR_MATCH_TOLERANCE``
        dollars (but not equal) in the same window. ``decisions`` maps pair keys to
        "approve"/"deny". Undecided near-matches are *not* excluded and are returned
        in ``review`` so the caller can ask; denied ones count normally and are not re-asked.
    """
    decisions = decisions or {}
    withdrawals, deposits, excluded = [], [], set()
    for idx, d, row in ytd_rows:
        account = account_label(row)
        role = str(setup_map.get(account.lower(), {}).get("Role", "") or "")
        if role != "Investment":
            continue
        kind = classify_investment_transaction(row)
        if kind not in ("investment_deposit", "investment_withdrawal"):
            continue
        tagged = bool(PASSTHROUGH_TAG_RE.search(f"{row.get('Tags', '')} {row.get('Notes', '')}"))
        if tagged:
            excluded.add(idx)
        elif kind == "investment_deposit" and PAYROLL_CONTRIBUTION_RE.search(transaction_text(row)):
            continue
        entry = (idx, d, account, round(abs(parse_money(row.get("Amount"))), 2), tagged)
        (deposits if kind == "investment_deposit" else withdrawals).append(entry)
    withdrawals.sort(key=lambda e: not e[4])  # tagged withdrawals claim their counterpart first
    used: set[int] = set()

    def best_deposit(w, tolerance):
        best = None
        for dep in deposits:
            if dep[0] in used or dep[2] == w[2]:
                continue
            diff = abs(dep[3] - w[3])
            gap = abs((dep[1] - w[1]).days)
            if gap > PASSTHROUGH_MATCH_WINDOW_DAYS or diff > tolerance + 1e-9:
                continue
            rank = (not dep[4], diff, gap)
            if best is None or rank < best[0]:
                best = (rank, dep)
        return best[1] if best else None

    unmatched = []
    for w in withdrawals:
        dep = best_deposit(w, 0.0)
        if dep:
            used.add(dep[0])
            excluded.update((w[0], dep[0]))
        else:
            unmatched.append(w)
    review: list[dict[str, Any]] = []
    seen_keys: dict[str, int] = {}
    for w in unmatched:
        if w[4]:  # already excluded by the user's tag; nothing to ask
            continue
        dep = best_deposit(w, PASSTHROUGH_NEAR_MATCH_TOLERANCE)
        if not dep:
            continue
        used.add(dep[0])
        base_key = passthrough_pair_key(w[1], w[2], w[3], dep[1], dep[2], dep[3])
        # Identical look-alike pairs (same dates/accounts/amounts) get distinct keys.
        seen_keys[base_key] = seen_keys.get(base_key, 0) + 1
        key = base_key if seen_keys[base_key] == 1 else f"{base_key}#{seen_keys[base_key]}"
        decision = decisions.get(key)
        if decision == "approve":
            excluded.update((w[0], dep[0]))
        elif decision != "deny":
            review.append({
                "key": key,
                "withdrawal": {"date": w[1].isoformat(), "account": w[2], "amount": w[3]},
                "deposit": {"date": dep[1].isoformat(), "account": dep[2], "amount": dep[3]},
                "difference": round(abs(dep[3] - w[3]), 2),
            })
    return excluded, review


def accumulate_investment_flow(flows: dict[str, dict[str, float]], account: str, kind: str, amount: float) -> None:
    """Add one classified Investment-account transaction to the per-account flow ledger.

    ``to_checking`` is money withdrawn out of the account; ``from_checking`` is money
    contributed into it. Only the two flow kinds count -- every other kind (income,
    tax, unclassified transfers) is ignored, which is exactly how the account-wide
    deposit/withdrawal totals are built, so the ledger always reconciles to them.
    """
    if kind not in ("investment_deposit", "investment_withdrawal"):
        return
    entry = flows.setdefault(account, {"to_checking": 0.0, "from_checking": 0.0})
    key = "from_checking" if kind == "investment_deposit" else "to_checking"
    entry[key] += abs(amount)


def accumulate_investment_flow_monthly(monthly: dict[str, dict[str, dict[str, float]]], account: str, d: date, kind: str, amount: float) -> None:
    """Same rule as :func:`accumulate_investment_flow`, bucketed by ``YYYY-MM``:
    ``{account: {month: {to_checking, from_checking}}}``."""
    if kind not in ("investment_deposit", "investment_withdrawal"):
        return
    entry = monthly.setdefault(account, {}).setdefault(f"{d.year:04d}-{d.month:02d}", {"to_checking": 0.0, "from_checking": 0.0})
    entry["from_checking" if kind == "investment_deposit" else "to_checking"] += abs(amount)


def investment_monthly_flows_by_account(monthly: dict[str, dict[str, dict[str, float]]]) -> dict[str, dict[str, dict[str, float]]]:
    """Rounded ``{account: {month: {to_checking, from_checking}}}``, months in order."""
    return {
        acct: {m: {k: round(v, 2) for k, v in months[m].items()} for m in sorted(months)}
        for acct, months in monthly.items()
    }


def accumulate_investment_flow_daily(daily: dict[str, dict[str, dict[str, float]]], account: str, d: date, kind: str, amount: float) -> None:
    """Same rule as :func:`accumulate_investment_flow_monthly`, bucketed by ``YYYY-MM-DD``:
    ``{account: {day: {to_checking, from_checking}}}``. Only days with a flow get a key."""
    if kind not in ("investment_deposit", "investment_withdrawal"):
        return
    entry = daily.setdefault(account, {}).setdefault(d.isoformat(), {"to_checking": 0.0, "from_checking": 0.0})
    entry["from_checking" if kind == "investment_deposit" else "to_checking"] += abs(amount)


def investment_daily_flows_by_account(daily: dict[str, dict[str, dict[str, float]]]) -> dict[str, dict[str, dict[str, float]]]:
    """Rounded ``{account: {day: {to_checking, from_checking}}}``, days in order."""
    return investment_monthly_flows_by_account(daily)


def investment_net_flows_by_account(flows: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
    """Rounded ``{account: {to_checking, from_checking, net}}``; net = withdrawals - contributions."""
    return {
        acct: {
            "to_checking": round(v["to_checking"], 2),
            "from_checking": round(v["from_checking"], 2),
            "net": round(v["to_checking"] - v["from_checking"], 2),
        }
        for acct, v in flows.items()
    }


def classify_transaction(row: dict[str, Any], *, role: str = "Cash / spending") -> str:
    if role == "Investment":
        return classify_investment_transaction(row)
    return classify_cash_transaction(row)


# The plan view read once per request: every plan-value helper below reads the plan, and a
# summary calls dozens of them. Inside a ``_plan_view_memo`` block they share one read of the
# plan file (keyed by root); the memo exists only for the block, so a write between two calls
# is never served stale.
_PLAN_VIEW_MEMO: ContextVar[dict | None] = ContextVar("ytd_plan_view_memo", default=None)


@contextmanager
def _plan_view_memo():
    if _PLAN_VIEW_MEMO.get() is not None:  # nested: the outer block owns the memo
        yield
        return
    token = _PLAN_VIEW_MEMO.set({})
    try:
        yield
    finally:
        _PLAN_VIEW_MEMO.reset(token)


def _reads_plan_once(fn):
    """Decorator for a public helper that reads many plan values: run it inside one
    ``_plan_view_memo`` so the plan file is opened and materialised once, not once per value."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        with _plan_view_memo():
            return fn(*args, **kwargs)
    return wrapper


def _plan_view(root: str | Path) -> dict[str, dict[str, dict[str, str]]]:
    """The sectioned plan rows behind ``root`` (the workspace ``input`` folder); ``{}`` when
    there is no plan file. Read-only: creates nothing. Memoised inside a ``_plan_view_memo``."""
    from .active_plan import peek_plan_data_for_input_dir
    memo = _PLAN_VIEW_MEMO.get()
    if memo is None:
        return peek_plan_data_for_input_dir(root)
    key = str(root)
    if key not in memo:
        memo[key] = peek_plan_data_for_input_dir(root)
    return memo[key]


def annual_spending_forecast(root: str | Path) -> float | None:
    """Read the plan's current core-spending base as a benchmark if available."""
    for sub, values in _plan_view(root).get("Cashflow", {}).items():
        if str(sub).strip().lower() == "spending" and "annual_spending_base_year" in values:
            return parse_money(values["annual_spending_base_year"])
    return None


@_reads_plan_once
def annual_earned_income_forecast(root: str | Path, current_year: int) -> float:
    """Return current-year earned-income forecast from plan inputs.

    Work Income supplies the annual amount, start year, and annual increase. The
    stop year is derived from Retirement Timing, so there is no separate earned-
    income end-year field to keep synchronized.
    """
    annual = parse_money(_cashflow_value(root, "Earned Income", "annual_earned_income"))
    if annual <= 0:
        return 0.0
    start = _parse_int(_cashflow_value(root, "Earned Income", "earned_income_start_year"))
    end = _last_earned_income_year_from_retirement_timing(root, current_year)
    growth = parse_percent(_cashflow_value(root, "Earned Income", "earned_income_annual_increase"), 0.0)
    if start and current_year < start:
        return 0.0
    if end and current_year > end:
        return 0.0
    years = max(0, current_year - (start or current_year))
    return annual * ((1.0 + growth) ** years)


def _real_estate_tax_category(row: dict[str, Any]) -> bool:
    cat = _norm_label(row.get("Category"))
    text = transaction_text(row)
    return cat in {"real estate taxes", "real estate tax", "property tax", "property taxes", "re taxes", "re tax"} or bool(re.search(r"\b(real estate tax|property tax|dupage co tax|county treasurer)\b", text, re.I))


def annual_real_estate_tax_from_transactions(root: str | Path, current_year: int) -> float:
    """Infer planned real-estate tax from the most recent prior-year transaction history.

    Some single-user plans leave the explicit annual_real_estate_taxes field at
    zero even though prior-year transactions contain property-tax payments.  For
    the YTD spending benchmark, use the latest complete prior-year net payments
    as a fallback so the spending chart does not show RE tax as zero.
    """
    by_year: dict[int, float] = {}
    for row in read_transactions(root, current_year_only=False):
        d = parse_date(row.get("Date"))
        if not d or d.year >= current_year:
            continue
        if not _real_estate_tax_category(row):
            continue
        amt = parse_money(row.get("Amount"))
        by_year[d.year] = by_year.get(d.year, 0.0) + (-amt)
    for yr in sorted(by_year, reverse=True):
        val = by_year.get(yr, 0.0)
        if val > 0:
            rate = real_estate_tax_adjustment_rate(root)
            years = max(0, current_year - yr)
            return val * ((1.0 + rate) ** years)
    return 0.0


def _account_current_value(row: dict[str, Any]) -> float:
    return parse_money(row.get("Current Value") or row.get("Current Balance"))


def _iter_cashflow_rows(root: str | Path):
    """Yield the plan's Cashflow rows as ``{subsection, label, value}`` dicts."""
    for sub, values in _plan_view(root).get("Cashflow", {}).items():
        for label, value in values.items():
            yield {"subsection": sub, "label": label, "value": value}


def _cashflow_value(root: str | Path, subsection: str, label: str) -> str:
    target_sub = _norm_label(subsection)
    target_label = _norm_label(label)
    for row in _iter_cashflow_rows(root):
        if _norm_label(row.get("subsection")) == target_sub and _norm_label(row.get("label")) == target_label:
            return str(row.get("value", "") or "")
    return ""


def _parse_int(value: Any) -> int | None:
    text = str(value or "").strip()
    if not text:
        return None
    try:
        return int(float(text.replace(",", "")))
    except Exception:
        return None


def _plan_start_year(root: str | Path, default: int) -> int:
    view = _plan_view(root)
    # The household and spending parts of the plan, in that order (where the legacy files read it).
    for section in ("Household", "Economic Assumptions", "Payroll Tax", "Wellness", "Social Security",
                    "State Comparison", "Cashflow", "Housing"):
        for values in view.get(section, {}).values():
            for label, value in values.items():
                if _norm_label(label) in {"plan_start", "plan_start_year", "start_year"}:
                    yr = _parse_int(value)
                    if yr:
                        return yr
    return default



def _last_earned_income_year_from_retirement_timing(root: str | Path, default: int) -> int:
    """Return the final year in which earned income should be forecast.

    Retirement timing is a date-effective boundary. If the retirement date is
    January 1, the retiree has no earned income in that calendar year. For
    later retirement dates, keep the existing annual YTD forecast behavior and
    include that calendar year.
    """
    for values in _plan_view(root).get("Household", {}).values():
        for label, raw in values.items():
            if _norm_label(label) != "member_1_retirement_date":
                continue
            # Same shared plan-date parser (and 2-digit-year century
            # rule) as data_io's retirement-date reader (WI-401).
            parts = _plan_dates.parse_plan_date(raw)
            if parts:
                y, m, d = parts
                return y - 1 if (m == 1 and d == 1) else y
            yr = _parse_int(raw)
            if yr:
                return yr
    return default


def _retirement_timing_year(root: str | Path, default: int) -> int:
    """Compatibility helper returning the calendar year of retirement."""
    last = _last_earned_income_year_from_retirement_timing(root, default)
    return last

def real_estate_tax_adjustment_rate(root: str | Path) -> float:
    return parse_percent(_cashflow_value(root, "Mortgage", "real_estate_tax_annual_adjustment_pct"), 0.0)


def annual_mortgage_spending(root: str | Path, current_year: int) -> float:
    """Return this year's planned mortgage payments from the plan's Cashflow / Mortgage rows."""
    monthly = parse_money(_cashflow_value(root, "Mortgage", "monthly_payment"))
    if monthly <= 0:
        return 0.0
    last_year = _parse_int(_cashflow_value(root, "Mortgage", "last_payment_year"))
    last_payment_date = parse_date(_cashflow_value(root, "Mortgage", "last_payment_date"))
    if last_payment_date and not last_year:
        last_year = last_payment_date.year
    if last_year and current_year > last_year:
        return 0.0
    if last_year and current_year == last_year and last_payment_date:
        return monthly * max(0, min(12, last_payment_date.month))
    return monthly * 12


@_reads_plan_once
def annual_real_estate_tax_spending(root: str | Path, current_year: int) -> float:
    """Return this year's planned real-estate taxes from the Mortgage section.

    The field is intentionally in Cashflow / Mortgage so real-estate taxes are
    modeled with housing costs instead of embedded in core lifestyle spending.
    """
    for label in ("annual_real_estate_taxes", "real_estate_taxes", "property_tax"):
        val = parse_money(_cashflow_value(root, "Mortgage", label))
        if val > 0:
            rate = real_estate_tax_adjustment_rate(root)
            years = max(0, current_year - _plan_start_year(root, current_year))
            return val * ((1.0 + rate) ** years)
    return annual_real_estate_tax_from_transactions(root, current_year)


@_reads_plan_once
def annual_large_discretionary_items(root: str | Path, current_year: int) -> list[dict[str, Any]]:
    """Current-year Large Discretionary rows (category, amount, note), for the YTD note."""
    from .large_discretionary import LD_SUBSECTION, load_ld_items

    section: dict[str, str] = {}
    for row in _iter_cashflow_rows(root):
        if _norm_label(row.get("subsection")) != _norm_label(LD_SUBSECTION):
            continue
        section[str(row.get("label", "") or "").strip()] = str(row.get("value", "") or "")
    items = load_ld_items({LD_SUBSECTION: section}, plan_end=current_year)
    return [{"category": i.category, "amount": round(i.amount, 2), "note": i.note}
            for i in items if i.year == current_year and i.amount]


def annual_large_discretionary_spending(root: str | Path, current_year: int) -> float:
    """Planned Large Discretionary spending dated in the current year (#336).

    Large Discretionary is one-time only: a row counts toward the current
    year's budget only when its year equals the current year. Legacy
    repeatable rows are migrated to one dated row per year first (an
    open-ended row runs at least through the current year).
    """
    from .large_discretionary import LD_SUBSECTION, ld_budget_for_year, load_ld_items

    section: dict[str, str] = {}
    for row in _iter_cashflow_rows(root):
        if _norm_label(row.get("subsection")) != _norm_label(LD_SUBSECTION):
            continue
        section[str(row.get("label", "") or "").strip()] = str(row.get("value", "") or "")
    items = load_ld_items({LD_SUBSECTION: section}, plan_end=current_year)
    return ld_budget_for_year(items, current_year)


@_reads_plan_once
def planned_spending_components(root: str | Path, current_year: int) -> dict[str, float]:
    core = annual_spending_forecast(root) or 0.0
    mortgage_payment = annual_mortgage_spending(root, current_year)
    real_estate_tax_adjustment_pct = real_estate_tax_adjustment_rate(root)
    real_estate_taxes = annual_real_estate_tax_spending(root, current_year)
    mortgage_and_re_tax = mortgage_payment + real_estate_taxes
    large_discretionary = annual_large_discretionary_spending(root, current_year)
    total = core + mortgage_and_re_tax + large_discretionary
    return {
        "core_spending": core,
        "mortgage": mortgage_and_re_tax,
        "mortgage_payment": mortgage_payment,
        "real_estate_taxes": real_estate_taxes,
        "real_estate_tax_annual_adjustment_pct": real_estate_tax_adjustment_pct,
        "mortgage_and_re_tax": mortgage_and_re_tax,
        "large_discretionary": large_discretionary,
        "annual_total": total,
    }



def _local_price_snapshot(root: str | Path) -> dict[str, float]:
    """Return the last known prices (the stored price snapshots) without live calls."""
    from .portfolio_analytics import load_latest_snapshots

    out: dict[str, float] = {}
    try:
        snapshots = load_latest_snapshots()
    except Exception:
        return out
    for symbol, row in snapshots.items():
        price = parse_money(row.get("price"))
        if price > 0:
            out[str(symbol).strip().upper()] = price
    return out


def investment_holding_accounts(root: str | Path) -> list[str]:
    """Return investment account names available in client_holdings.csv for UI dropdowns."""
    text = dataset_text_for_input_dir(root, "holdings")
    accounts: set[str] = set()
    if text:
        try:
            for row in _tcsv.dict_reader(text):
                acct = str(row.get("account") or row.get("Account") or "").strip()
                if acct:
                    accounts.add(acct)
        except Exception:
            pass
    return sorted(accounts, key=lambda x: x.lower())


_INCOME_STREAM_META = {"joint-and-survivor percentage", "present value horizon", "recovery age"}

def annuity_pension_accounts(root: str | Path) -> list[str]:
    """Return Income Stream subsection names (annuities/pensions) for the Mapped Account dropdown."""
    results = [sub.strip() for sub in _plan_view(root).get("Income Streams", {})
               if sub.strip() and sub.strip().lower() not in _INCOME_STREAM_META]
    return sorted(dict.fromkeys(results), key=lambda x: x.lower())


def annuity_pension_account_values(root: str | Path) -> dict[str, float]:
    """Return base (account value) for each Income Stream from the plan's Income Streams rows.

    The 'base' field is the starting account value used by the net worth model.
    Used to auto-populate Current Value when a YTD row is mapped to an income stream.
    """
    values: dict[str, float] = {}
    for sub, fields in _plan_view(root).get("Income Streams", {}).items():
        sub = sub.strip()
        if not sub or sub.lower() in _INCOME_STREAM_META:
            continue
        for label, raw in fields.items():
            if label.strip().lower() == "base":
                val = parse_money(raw)
                if val:
                    values[sub] = val
    return values


def investment_holding_account_values(root: str | Path) -> dict[str, float]:
    """Return current investment values by holding account from client_holdings.csv.

    YTD growth uses the holdings table as the source of current values so the
    account-mapping UI only needs transaction-account mapping and prior-year
    starting balances. Prefer explicit market/current/value columns when present;
    otherwise approximate lot value from shares × purchase_price, with CASH lots
    treated as dollar balances when no price is supplied.
    """
    text = dataset_text_for_input_dir(root, "holdings")
    values: dict[str, float] = {}
    if not text:
        return values
    local_prices = _local_price_snapshot(root)
    try:
        for row in _tcsv.dict_reader(text):
            acct = str(row.get("account") or row.get("Account") or "").strip()
            if not acct:
                continue
            explicit = None
            for col in ("market_value", "current_value", "value", "Current Value", "Market Value"):
                if str(row.get(col, "") or "").strip():
                    explicit = parse_money(row.get(col))
                    break
            if explicit is not None:
                lot_value = explicit
            else:
                shares = parse_money(row.get("shares") or row.get("Shares"))
                symbol = str(row.get("symbol") or row.get("Symbol") or "").strip().upper()
                price = parse_money(row.get("current_price") or row.get("Current Price") or row.get("price") or row.get("Price"))
                if price == 0 and symbol in {"CASH", "USD", "MMF", "MONEY MARKET"}:
                    price = 1.0
                if price == 0 and symbol in local_prices:
                    price = local_prices[symbol]
                if price == 0:
                    price = parse_money(row.get("purchase_price") or row.get("Purchase Price"))
                lot_value = shares * price
            values[acct] = values.get(acct, 0.0) + lot_value
    except Exception:
        return values
    return values


def transaction_accounts(root: str | Path, *, today: date | None = None) -> list[str]:
    accounts = {str(r.get("Account", "") or "").strip() for r in read_transactions(root, today=today) if str(r.get("Account", "") or "").strip()}
    return sorted(accounts, key=lambda x: x.lower())


def _account_setup_map(root: str | Path) -> dict[str, dict[str, str]]:
    return {str(r.get("Account", "") or "").strip().lower(): r for r in read_account_setup(root)}


def normalize_actuals_period(period: str | None, *, today: date | None = None) -> str:
    """``"ytd"`` (current year) or a four-digit past calendar year such as
    ``"2024"``. The ``last_year`` aliases (saved state) become last year's
    number; the current year and any future year collapse to ``"ytd"``."""
    p = str(period or "ytd").strip().lower()
    this_year = (today or _platform_runtime.today()).year
    if p in {"last_year", "prior_year", "last-year"}:
        return str(this_year - 1)
    return p if re.fullmatch(r"\d{4}", p) and int(p) < this_year else "ytd"


@_reads_plan_once
def ytd_summary(root: str | Path, *, today: date | None = None, period: str | None = None,
                passthrough_decisions: dict[str, str] | None = None) -> dict[str, Any]:
    """Return the actuals summary for the current year-to-date or a full past
    calendar year, selected via ``period`` ("ytd" default, or a four-digit
    year; "last_year" is accepted as an alias). All imported transactions (not just current-year rows)
    are read so any imported year is available."""
    today = today or _platform_runtime.today()
    period = normalize_actuals_period(period, today=today)
    report_year = today.year if period == "ytd" else int(period)
    is_last_year = report_year != today.year
    transactions = read_transactions(root, today=today)
    available_years = sorted(
        {d.year for d in (parse_date(r.get("Date")) for r in transactions) if d} | {today.year},
        reverse=True,
    )
    setup = ensure_account_setup_for_transactions(root, today=today) if transactions else read_account_setup(root)
    setup_map = _account_setup_map(root)
    parsed = []
    for idx, row in enumerate(transactions):
        d = parse_date(row.get("Date"))
        if d and d.year == report_year:
            parsed.append((idx, d, row))
    dates = [d for _, d, _ in parsed]
    current_year = report_year
    ytd_start = date(current_year, 1, 1)
    current_year_dates = [d for d in dates if d.year == current_year]
    if is_last_year:
        # A completed prior calendar year always reports through Dec 31,
        # regardless of whether transactions were recorded on that exact date.
        ytd_end = date(current_year, 12, 31)
    else:
        ytd_end = max(current_year_dates) if current_year_dates else None
    ytd_rows = [(i, d, r) for i, d, r in parsed if d >= ytd_start and (not ytd_end or d <= ytd_end)]
    ytd_days = max(1, ((ytd_end or today) - ytd_start).days + 1)
    year_days = 366 if current_year % 4 == 0 and (current_year % 100 != 0 or current_year % 400 == 0) else 365
    if is_last_year:
        # The prior year is complete, so "annualized" figures equal the actuals
        # themselves rather than an extrapolation from a partial-year window.
        ytd_days = year_days

    spending = 0.0
    earned_income = 0.0
    investment_income = 0.0
    other_income = 0.0
    note_receivable_income = 0.0
    taxes = 0.0
    transfer = 0.0
    investment_deposits = 0.0
    investment_withdrawals = 0.0
    investment_flows: dict[str, dict[str, float]] = {}
    investment_flows_monthly: dict[str, dict[str, dict[str, float]]] = {}
    investment_flows_daily: dict[str, dict[str, dict[str, float]]] = {}
    # Real estate taxes are paid in one or two lump installments a year, not
    # smoothly across it -- day-prorating a lump payment into the YTD "spending"
    # run rate wildly over- or under-states the full-year projection depending
    # on whether the payment has landed yet this year. The plan's real annual
    # RE tax figure is already modeled correctly and separately (see
    # annual_real_estate_tax_spending, forecast.spending_plan_components), so
    # RE tax transactions are tracked here for the category breakdown but kept
    # out of the day-prorated spending_annualized run rate. They (and income
    # taxes) DO count in the actual-to-date "spending" total, matching the
    # Spending Budget Tracker; "spending_excl_taxes" keeps the old core-style scope.
    real_estate_tax_actual = 0.0
    category_totals: dict[str, float] = {}
    income_category_totals: dict[str, float] = {}
    account_totals: dict[str, float] = {}
    transaction_type_totals: dict[str, float] = {}
    monthly = {m: {"spending": 0.0, "income": 0.0, "growth": None, "taxes": 0.0} for m in range(1, 13)}

    passthrough, passthrough_review = investment_passthrough_review(ytd_rows, setup_map, passthrough_decisions)
    tagged_investment_legs = _tagged_investment_legs(ytd_rows, setup_map)
    for tx_idx, d, row in ytd_rows:
        amount = parse_money(row.get("Amount"))
        account_key = str(row.get("Account", "") or "").strip().lower()
        setup_row = setup_map.get(account_key, {})
        role = str(setup_row.get("Role", "Cash / spending") or "Cash / spending")
        kind = classify_transaction(row, role=role)
        if tx_idx in passthrough:
            kind = "transfer"
        transaction_type_totals[kind] = transaction_type_totals.get(kind, 0.0) + amount

        if role == "Ignore":
            transfer += amount
            continue

        if role == "Investment":
            if kind == "investment_income":
                val = amount if is_broker_writeback(row) else abs(amount)   # a broker reversal is negative
                investment_income += val
                monthly[d.month]["income"] += val
                cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
                income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
            elif kind == "investment_deposit":
                investment_deposits += abs(amount)
                accumulate_investment_flow(investment_flows, account_label(row), kind, amount)
                accumulate_investment_flow_monthly(investment_flows_monthly, account_label(row), d, kind, amount)
                accumulate_investment_flow_daily(investment_flows_daily, account_label(row), d, kind, amount)
            elif kind == "investment_withdrawal":
                investment_withdrawals += abs(amount)
                accumulate_investment_flow(investment_flows, account_label(row), kind, amount)
                accumulate_investment_flow_monthly(investment_flows_monthly, account_label(row), d, kind, amount)
                accumulate_investment_flow_daily(investment_flows_daily, account_label(row), d, kind, amount)
            elif kind == "note_receivable_income":
                val = abs(amount)
                note_receivable_income += val
                monthly[d.month]["income"] += val
                cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
                income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
            elif kind == "tax":
                val = -amount
                taxes += val
                spending += val
                monthly[d.month]["taxes"] += val
                monthly[d.month]["spending"] += val
            else:
                transfer += amount
            continue

        # A checking-side row the user tagged invest-deposit / invest-withdrawal is a real flow
        # into or out of an Investment account whose own leg Monarch may not have.
        forced = forced_flow_kind(row)
        if forced and _investment_leg_already_counts(forced, d, amount, row, setup_map, tagged_investment_legs):
            # The investment account's own leg of this same movement is tagged too: count it once.
            transfer += amount
            continue
        if forced:
            flow_acct = flow_account_for_cash_row(row, setup_map)
            if forced == "investment_deposit":
                investment_deposits += abs(amount)
            else:
                investment_withdrawals += abs(amount)
            accumulate_investment_flow(investment_flows, flow_acct, forced, amount)
            accumulate_investment_flow_monthly(investment_flows_monthly, flow_acct, d, forced, amount)
            accumulate_investment_flow_daily(investment_flows_daily, flow_acct, d, forced, amount)
            transaction_type_totals[kind] -= amount  # re-file under the forced kind, not twice
            transaction_type_totals[forced] = transaction_type_totals.get(forced, 0.0) + amount
            continue

        if kind == "transfer":
            transfer += amount
            continue
        if kind == "tax":
            val = -amount
            taxes += val
            spending += val
            monthly[d.month]["taxes"] += val
            monthly[d.month]["spending"] += val
        elif kind == "earned_income":
            val = abs(amount)
            earned_income += val
            monthly[d.month]["income"] += val
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
        elif kind == "investment_income":
            val = abs(amount)
            investment_income += val
            monthly[d.month]["income"] += val
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
        elif kind == "note_receivable_income":
            val = abs(amount)
            note_receivable_income += val
            monthly[d.month]["income"] += val
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
        elif kind == "other_income":
            val = abs(amount)
            other_income += val
            monthly[d.month]["income"] += val
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            income_category_totals[cat] = income_category_totals.get(cat, 0.0) + val
        elif kind == "spending":
            val = abs(amount)
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            if _real_estate_tax_category(row):
                real_estate_tax_actual += val
            spending += val
            monthly[d.month]["spending"] += val
            category_totals[cat] = category_totals.get(cat, 0.0) + val
        elif kind == "spending_refund":
            val = abs(amount)
            cat = str(row.get("Category", "") or "Uncategorized").strip() or "Uncategorized"
            if _real_estate_tax_category(row):
                real_estate_tax_actual -= val
            spending -= val
            monthly[d.month]["spending"] -= val
            category_totals[cat] = category_totals.get(cat, 0.0) - val

        account = account_label(row)
        account_totals[account] = account_totals.get(account, 0.0) + amount

    total_income = earned_income + investment_income + note_receivable_income + other_income
    holding_values = investment_holding_account_values(root)
    annuity_values = annuity_pension_account_values(root)
    account_growth_rows = []
    prior_bal = 0.0
    current_bal = 0.0
    any_growth_account = False
    for r in setup:
        role = str(r.get("Role") or "").strip() or "Cash / spending"
        if role == "Ignore":
            continue
        # Growth is calculated only for Investment and Annuity/Pension account types.
        # Cash, credit cards, liabilities, and other roles are excluded — they do not
        # represent investment growth and would distort the YTD growth metric.
        if role not in GROWTH_ROLES:
            continue
        acct = str(r.get("Account") or "").strip()
        if not acct:
            continue
        prior = parse_money(r.get("Prior Year End Balance"))
        mapped = str(r.get("Mapped Investment Account") or "").strip() or acct
        # Investment accounts: current value from mapped client_holdings.csv accounts.
        # Annuity/Pension accounts: current value from mapped Income Stream base value,
        # falling back to the manually entered Current Value.
        if role == "Investment" and mapped in holding_values:
            current = holding_values[mapped]
            source = f"holdings:{mapped}"
        elif role in {"Annuity/Pension", "Annuity", "Pension"} and mapped in annuity_values:
            current = annuity_values[mapped]
            source = f"income_stream_base:{mapped}"
        else:
            current = _account_current_value(r)
            source = "account_setup_current_value"
        if abs(prior) < 0.005 and abs(current) < 0.005:
            continue
        prior_bal += prior
        current_bal += current
        any_growth_account = True
        account_growth_rows.append({
            "account": acct,
            "role": role,
            "mapped_investment_account": mapped if role in {"Investment", "Annuity/Pension", "Annuity", "Pension"} else "",
            "prior_year_end_balance": round(prior, 2),
            "current_value": round(current, 2),
            "growth": round(current - prior, 2),
            "source": source,
        })
    current_bal_value = current_bal if any_growth_account else None
    net_external_investment_cashflow = investment_deposits - investment_withdrawals
    # Current YTD growth is point-to-point across mapped account setup rows:
    # investment rows use current holdings value/prices; non-investment rows use
    # Current Value/Current Balance.  External cashflow is reported only for
    # diagnostics and is not deducted from growth.
    actual_growth = (current_bal - prior_bal) if any_growth_account else None
    growth_balance_series = []
    if any_growth_account:
        prior_dates = [parse_date(r.get("Prior Year End Date")) for r in setup if parse_date(r.get("Prior Year End Date"))]
        prior_date = max(prior_dates) if prior_dates else date(current_year - 1, 12, 31)
        growth_balance_series = [
            {
                "label": prior_date.strftime("%m/%d"),
                "date": prior_date.isoformat(),
                "balance": round(prior_bal, 2),
                "growth": 0.0,
            },
            {
                "label": "Today" if not is_last_year else today.strftime("%m/%d"),
                "date": today.isoformat(),
                "balance": round(current_bal, 2),
                "growth": round(actual_growth, 2),
            },
        ]

    spending_excl_taxes = spending - taxes - real_estate_tax_actual
    spending_annualized = spending_excl_taxes / ytd_days * year_days if ytd_rows else None
    earned_income_annual_plan = annual_earned_income_forecast(root, current_year)
    earned_income_remaining = max(0.0, earned_income_annual_plan - earned_income)
    investment_income_annualized = investment_income / ytd_days * year_days if ytd_rows else None
    other_income_annualized = other_income / ytd_days * year_days if ytd_rows else None
    income_annualized = (
        earned_income + earned_income_remaining
        + (investment_income_annualized or 0.0)
        + note_receivable_income
        + (other_income_annualized or 0.0)
    ) if ytd_rows else None
    taxes_annualized = taxes / ytd_days * year_days if ytd_rows else None
    growth_annualized = actual_growth / ytd_days * year_days if actual_growth is not None else None
    benchmark_spending = annual_spending_forecast(root)
    spending_plan_components = planned_spending_components(root, current_year)
    annual_planned_spending = spending_plan_components["annual_total"]
    # Taxes paid count as spending, but the plan inputs don't budget them, so the
    # expected figure adds taxes at their actual pace (taxes_annualized).
    spending_expected_ytd = (annual_planned_spending * (ytd_days / year_days) + taxes) if ytd_rows and annual_planned_spending else None
    monthly_series = []
    cum_sp = cum_in = cum_tax = 0.0
    for m in range(1, 13):
        cum_sp += monthly[m]["spending"]
        cum_in += monthly[m]["income"]
        cum_tax += monthly[m]["taxes"]
        month_end_days = min(year_days, (date(current_year, min(m + 1, 12), 1) - ytd_start).days if m < 12 else year_days)
        progress = max(1, month_end_days) / year_days
        monthly_series.append({
            "month": m,
            "label": date(current_year, m, 1).strftime("%b"),
            "actual_spending": round(cum_sp, 2),
            "actual_income": round(cum_in, 2),
            "actual_taxes": round(cum_tax, 2),
            "forecast_spending": round(annual_planned_spending * progress + (taxes_annualized or 0.0) * progress, 2) if annual_planned_spending else None,
            "forecast_income": round((income_annualized or 0.0) * progress, 2) if income_annualized is not None else None,
            "forecast_taxes": round((taxes_annualized or 0.0) * progress, 2) if taxes_annualized is not None else None,
            "forecast_growth": round((growth_annualized or 0.0) * progress, 2) if growth_annualized is not None else None,
        })
    return {
        "enabled": len(transactions) > 0,
        "period": period,
        "is_last_year": is_last_year,
        "available_years": available_years,
        "calendar_year": today.year,
        "transaction_count": len(transactions),
        "earliest_transaction_date": format_date(min(dates) if dates else None),
        "latest_transaction_date": format_date(max(dates) if dates else None),
        "ytd_start": ytd_start.isoformat(),
        "ytd_end": format_date(ytd_end),
        "through_date": format_date(ytd_end),
        "current_year": current_year,
        "ytd_days": ytd_days,
        "year_days": year_days,
        "actual": {
            "spending": round(spending, 2),
            "spending_excl_taxes": round(spending_excl_taxes, 2),
            "income": round(total_income, 2),
            "earned_income": round(earned_income, 2),
            "investment_income": round(investment_income, 2),
            "note_receivable_income": round(note_receivable_income, 2),
            "other_income": round(other_income, 2),
            "taxes": round(taxes, 2),
            "real_estate_taxes": round(real_estate_tax_actual, 2),
            "growth": round(actual_growth, 2) if actual_growth is not None else None,
        },
        "forecast": {
            "spending": round(spending_expected_ytd, 2) if spending_expected_ytd is not None else None,
            "spending_annualized_actual": round(spending_annualized, 2) if spending_annualized is not None else None,
            "spending_annual_plan": round(annual_planned_spending, 2),
            "income": round(income_annualized, 2) if income_annualized is not None else None,
            "earned_income_annual_plan": round(earned_income_annual_plan, 2),
            "earned_income_remaining": round(earned_income_remaining, 2),
                        "investment_income_annualized": round(investment_income_annualized, 2) if investment_income_annualized is not None else None,
            "other_income_annualized": round(other_income_annualized, 2) if other_income_annualized is not None else None,
            "note_receivable_income_non_extrapolated": round(note_receivable_income, 2),
            "taxes": round(taxes_annualized, 2) if taxes_annualized is not None else None,
            "growth": round(growth_annualized, 2) if growth_annualized is not None else None,
            "spending_plan_benchmark": round(benchmark_spending, 2) if benchmark_spending is not None else None,
            "spending_plan_components": {k: round(v, 2) for k, v in spending_plan_components.items()},
            "large_discretionary_breakdown": annual_large_discretionary_items(root, current_year),
        },
        "investment_balance": {
            "prior_year_end_balance": round(prior_bal, 2),
            "current_balance": round(current_bal_value, 2) if current_bal_value is not None else None,
            "current_balance_source": "client_holdings.csv" if current_bal is not None else None,
            "external_deposits": round(investment_deposits, 2),
            "external_withdrawals": round(investment_withdrawals, 2),
            "net_ytd_investment_cashflow": round(net_external_investment_cashflow, 2),
            "net_flows_by_account": investment_net_flows_by_account(investment_flows),
            "monthly_flows_by_account": investment_monthly_flows_by_account(investment_flows_monthly),
            "daily_flows_by_account": investment_daily_flows_by_account(investment_flows_daily),
            "excluded_passthrough_rows": len(passthrough),
            "passthrough_review": passthrough_review,
            "investment_income_transactions": round(investment_income, 2),
            "actual_growth_available": current_bal_value is not None,
            "growth_method": "mapped_accounts_current_value_minus_prior_year_end_balance",
            "account_growth_rows": account_growth_rows,
        },
        "cashflow_components": {
            "earned_income": round(earned_income, 2),
            "investment_income": round(investment_income, 2),
            "note_receivable_income": round(note_receivable_income, 2),
            "other_income": round(other_income, 2),
            "taxes": round(taxes, 2),
            "transfers": round(transfer, 2),
        },
        "transaction_type_totals": sorted([{"type": k, "amount": round(v, 2)} for k, v in transaction_type_totals.items()], key=lambda x: x["type"]),
        "allowed_income_categories": ALLOWED_INCOME_CATEGORIES,
        "category_totals": sorted([{"category": k, "amount": round(v, 2)} for k, v in category_totals.items() if round(v, 2) > 0], key=lambda x: -x["amount"]),
        "income_category_totals": sorted([{"category": k, "amount": round(v, 2)} for k, v in income_category_totals.items() if round(v, 2) > 0], key=lambda x: -x["amount"]),
        "account_totals": sorted([{"account": k, "amount": round(v, 2)} for k, v in account_totals.items()], key=lambda x: x["account"]),
        "growth_series": growth_balance_series,
        "series": monthly_series,
        "accounts": setup,
        "role_options": ROLE_OPTIONS,
        "transaction_accounts": transaction_accounts(root, today=today),
        "investment_holding_accounts": investment_holding_accounts(root),
        "annuity_pension_accounts": annuity_pension_accounts(root),
        "broker_writeback": _broker_writeback_status(root),
    }


def _broker_writeback_status(root: str | Path) -> dict[str, Any]:
    from . import ytd_broker_writeback  # noqa: PLC0415 - it imports this module's helpers lazily
    return ytd_broker_writeback.status(root)


@_reads_plan_once
def status_payload(root: str | Path, *, period: str | None = None) -> dict[str, Any]:
    return {
        "success": True,
        "transactions": [{"index": i, **r} for i, r in enumerate(read_transactions(root))],
        "account_setup": read_account_setup(root),
        "import_history": read_import_history(root),
        "summary": ytd_summary(root, period=period),
        "expected_transaction_columns": TRANSACTION_COLUMNS,
        "transaction_template_csv": csv_template(),
        "transaction_accounts": transaction_accounts(root),
        "investment_holding_accounts": investment_holding_accounts(root),
    }
