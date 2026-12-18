from __future__ import annotations

"""Read-only import preview helpers for large CSV adapters.

These helpers intentionally do not write workspace files.  Server routes and the
browser UI can call them before a transaction or holdings import so the user sees
row counts, date ranges, duplicate candidates, and mapping warnings before the
current working copy changes.
"""

import io
from datetime import date
from pathlib import Path
from .csv_exchange import text_csv as _tcsv
from typing import Any

try:  # package import
    from . import ytd_tracking as ytd
except ImportError:  # pragma: no cover - direct execution fallback
    import ytd_tracking as ytd  # type: ignore

HOLDINGS_COLUMNS = ["account", "symbol", "purchase_date", "shares", "purchase_price", "lot_type", "note"]


def _csv_dict_rows(text: str, *, required_columns: list[str] | None = None) -> tuple[list[dict[str, str]], list[str], list[str]]:
    reader = _tcsv.dict_reader(text)
    if not reader.fieldnames:
        return [], [], ["CSV is empty or missing a header row."]
    header = [str(x or "").strip() for x in reader.fieldnames]
    errors: list[str] = []
    if required_columns:
        missing = [c for c in required_columns if c not in header]
        if missing:
            errors.append("CSV is missing required column(s): " + ", ".join(missing))
    rows: list[dict[str, str]] = []
    for raw in reader:
        row = {k: str(v or "").strip() for k, v in raw.items() if k is not None}
        if any(str(v or "").strip() for v in row.values()):
            rows.append(row)
    return rows, header, errors


def _date_range(rows: list[dict[str, Any]], field: str) -> dict[str, str | None]:
    dates = []
    for row in rows:
        parsed = ytd.parse_date(row.get(field))
        if parsed:
            dates.append(parsed)
    return {"earliest": ytd.format_date(min(dates) if dates else None), "latest": ytd.format_date(max(dates) if dates else None)}


def _load_known_categories(input_root: str | Path) -> set[str]:
    from .plan_datasets import dataset_rows_for_input_dir  # noqa: PLC0415

    root = Path(input_root)
    known: set[str] = set()
    # The spending taxonomy is a table of the workspace's plan file (WP6.3a).
    for row in dataset_rows_for_input_dir(root, "spending_taxonomy"):
        for col in ("label", "category_id"):
            value = str(row.get(col, "") or "").strip()
            if value:
                known.add(value.lower())
    # The category map is a table of the same plan file (WP6.3c).
    for row in dataset_rows_for_input_dir(root, "spending_category_map"):
        value = str(row.get("category", "") or "").strip()
        if value:
            known.add(value.lower())
    return known


def preview_ytd_transactions_import(input_root: str | Path, text: str, mode: str = "replace", *, today: date | None = None) -> dict[str, Any]:
    """Return a side-effect-free preview of a YTD transaction CSV import.

    All rows with a valid Date are counted as importable regardless of
    calendar year — full transaction history is retained so actuals can be
    viewed for either the current year-to-date or the prior calendar year.
    """
    incoming_all, errors = ytd.load_transactions_from_csv_text(text or "")
    current_year = today.year if today else date.today().year
    mode = str(mode or "replace").strip().lower()
    if errors:
        return {
            "success": False,
            "schema": "import_preview_v1",
            "kind": "ytd_transactions",
            "mode": mode,
            "errors": errors[:50],
            "received": len(incoming_all),
            "current_year": current_year,
            "will_write": False,
        }

    input_root = Path(input_root)
    existing = ytd.read_transactions(input_root, today=today)
    existing_hashes = {ytd.transaction_hash(r) for r in existing}
    seen_upload_hashes: set[str] = set()
    duplicate_existing = 0
    duplicate_within_upload = 0
    non_current_year = 0
    valid_current_year: list[dict[str, str]] = []
    invalid_date_rows = 0
    # As ytd.import_transactions: broker-file rows stay through a replace and do not move the incremental window.
    kept_writeback = sum(1 for r in existing if ytd.is_broker_writeback(r))
    existing_dates = [ytd.parse_date(r.get("Date")) for r in existing
                      if ytd.parse_date(r.get("Date")) and not ytd.is_broker_writeback(r)]
    latest_existing = max(existing_dates or [None])
    existing_years = {d.year for d in existing_dates}
    skipped_by_incremental_window = 0

    for row in incoming_all:
        d = ytd.parse_date(row.get("Date"))
        if not d:
            invalid_date_rows += 1
            continue
        h = ytd.transaction_hash(row)
        if h in existing_hashes:
            duplicate_existing += 1
        if h in seen_upload_hashes:
            duplicate_within_upload += 1
        seen_upload_hashes.add(h)
        if mode not in {"replace", "reload", "delete_all_and_reload"} and ytd.incremental_window_skips(d, latest_existing, existing_years):
            skipped_by_incremental_window += 1
        valid_current_year.append(row)

    if mode in {"replace", "reload", "delete_all_and_reload"}:
        rows_added = len(valid_current_year)
        rows_skipped = non_current_year + invalid_date_rows
        total_after = len(valid_current_year) + kept_writeback
        rows_replaced = len(existing) - kept_writeback
    else:
        would_add = 0
        for row in valid_current_year:  # as ytd.import_transactions: only stored rows are duplicates (W0-05)
            d = ytd.parse_date(row.get("Date"))
            if ytd.incremental_window_skips(d, latest_existing, existing_years):
                continue
            if ytd.transaction_hash(row) in existing_hashes:
                continue
            would_add += 1
        rows_added = would_add
        rows_skipped = len(incoming_all) - would_add
        total_after = len(existing) + would_add
        rows_replaced = 0

    known_categories = _load_known_categories(input_root)
    incoming_categories = sorted({str(r.get("Category", "") or "").strip() for r in valid_current_year if str(r.get("Category", "") or "").strip()})
    unmapped = [cat for cat in incoming_categories if cat.lower() not in known_categories]
    current_accounts = {str(r.get("Account", "") or "").strip() for r in existing if str(r.get("Account", "") or "").strip()}
    upload_accounts = {str(r.get("Account", "") or "").strip() for r in valid_current_year if str(r.get("Account", "") or "").strip()}

    return {
        "success": True,
        "schema": "import_preview_v1",
        "kind": "ytd_transactions",
        "mode": mode,
        "will_write": False,
        "current_year": current_year,
        "received": len(incoming_all),
        "current_rows": len(existing),
        "valid_current_year_rows": len(valid_current_year),
        "rows_added": rows_added,
        "rows_replaced": rows_replaced,
        "rows_skipped": rows_skipped,
        "total_after": total_after,
        "date_range": _date_range(valid_current_year, "Date"),
        "duplicate_candidates": {
            "matching_existing_rows": duplicate_existing,
            "within_upload_rows": duplicate_within_upload,
            "total": duplicate_existing + duplicate_within_upload,
        },
        "incremental_window_skips": skipped_by_incremental_window,
        "skipped_not_current_year": non_current_year,
        "invalid_date_rows": invalid_date_rows,
        "account_summary": {
            "incoming_accounts": sorted(upload_accounts),
            "new_accounts": sorted(upload_accounts - current_accounts),
        },
        "unmapped_categories": unmapped[:100],
        "unmapped_category_count": len(unmapped),
        "warnings": _ytd_preview_warnings(non_current_year, duplicate_existing, len(unmapped), skipped_by_incremental_window, mode,
                                          within_upload=duplicate_within_upload),
    }


def _ytd_preview_warnings(non_current_year: int, duplicate_count: int, unmapped_count: int, incremental_window_skips: int, mode: str,
                          within_upload: int = 0) -> list[str]:
    warnings: list[str] = []
    replace = mode in {"replace", "reload", "delete_all_and_reload"}
    if non_current_year:
        warnings.append(f"{non_current_year} row(s) are outside the current reporting year and will be skipped.")
    if duplicate_count and not replace:  # Replace all drops the stored rows, so a match there loses nothing
        warnings.append(f"{duplicate_count} row(s) match transactions already stored and will be skipped.")
    if within_upload:
        warnings.append(f"{within_upload} row(s) repeat another row of this file exactly. They are kept as separate purchases; "
                        "use Remove Duplicates afterwards if the file repeats itself.")
    if unmapped_count:
        warnings.append(f"{unmapped_count} incoming categor{'y is' if unmapped_count == 1 else 'ies are'} not currently mapped in spending categories.")
    if mode not in {"replace", "reload", "delete_all_and_reload"} and incremental_window_skips:
        warnings.append(f"{incremental_window_skips} row(s) are on or before the latest existing transaction date (in a year already loaded) and will be skipped in incremental mode; rows from years with no stored data are added.")
    return warnings


def _safe_float(value: Any) -> float | None:
    try:
        text = str(value or "").replace("$", "").replace(",", "").strip()
        if text == "":
            return None
        return float(text)
    except (TypeError, ValueError):
        return None


def _holding_key(row: dict[str, Any]) -> tuple[str, str, str, str, str]:
    return (
        str(row.get("account", "") or "").strip().lower(),
        str(row.get("symbol", "") or "").strip().upper(),
        ytd.format_date(ytd.parse_date(row.get("purchase_date"))) or str(row.get("purchase_date", "") or "").strip(),
        str(row.get("shares", "") or "").replace(",", "").strip(),
        str(row.get("purchase_price", "") or "").replace("$", "").replace(",", "").strip(),
    )


_REPLACE_MODES = {"replace", "reload", "delete_all_and_reload"}
_SHARE_EPS = 1e-6
_BASIS_REL_TOL = 0.01


def _lots_by_identity(rows: list[dict[str, Any]]) -> dict[tuple[str, str, str, float], dict[str, Any]]:
    """Sum shares per lot identity (account, symbol, purchase date, price); unusable rows are skipped."""
    lots: dict[tuple[str, str, str, float], dict[str, Any]] = {}
    for row in rows:
        account = str(row.get("account", "") or "").strip()
        symbol = str(row.get("symbol", "") or "").strip().upper()
        shares = _safe_float(row.get("shares"))
        price = _safe_float(row.get("purchase_price"))
        if not account or not symbol or symbol == "CASH" or shares is None or price is None or shares <= 0:
            continue
        pdate = ytd.format_date(ytd.parse_date(row.get("purchase_date"))) or str(row.get("purchase_date", "") or "").strip()
        key = (account.lower(), symbol, pdate, round(price, 4))
        lot = lots.setdefault(key, {"account": account, "symbol": symbol, "purchase_date": pdate, "purchase_price": price, "shares": 0.0})
        lot["shares"] += shares
    return lots


def detect_sold_lots(current_rows: list[dict[str, Any]], incoming_rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Lots in ``current_rows`` that are gone or smaller in ``incoming_rows`` (a replace import), as candidate sales.

    Pure. A vanished lot whose symbol and purchase date reappear in the same account with a different price but
    the same total basis is a split (``possible_corporate_actions``); one that reappears in another account is a
    transfer (``possible_transfers``). Neither is a candidate. Nothing is inferred about price or proceeds.
    """
    cur = _lots_by_identity(current_rows)
    inc = _lots_by_identity(incoming_rows)
    candidates: list[dict[str, Any]] = []
    transfers: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    for key, lot in sorted(cur.items()):
        kept = inc.get(key, {}).get("shares", 0.0)
        sold = lot["shares"] - kept
        if sold <= _SHARE_EPS:
            continue
        account, symbol, pdate, _price = key
        basis = lot["shares"] * lot["purchase_price"]
        if kept <= _SHARE_EPS:
            reborn = [v for k, v in inc.items() if k[:3] == key[:3] and k not in cur]
            new_basis = sum(v["shares"] * v["purchase_price"] for v in reborn)
            if reborn and abs(new_basis - basis) <= _BASIS_REL_TOL * basis:
                actions.append({"account": lot["account"], "symbol": symbol, "purchase_date": pdate,
                                "old_shares": lot["shares"], "new_shares": sum(v["shares"] for v in reborn)})
                continue
        moved = next((v for k, v in sorted(inc.items())
                      if k[0] != account and k[1:] == key[1:] and v["shares"] - cur.get(k, {}).get("shares", 0.0) >= sold - _SHARE_EPS), None)
        if moved is not None:
            transfers.append({"symbol": symbol, "purchase_date": pdate, "shares": sold,
                              "from_account": lot["account"], "to_account": moved["account"]})
            continue
        candidates.append({"account": lot["account"], "symbol": symbol, "purchase_date": pdate,
                           "purchase_price": lot["purchase_price"], "shares": sold,
                           "kind": "disappeared" if kept <= _SHARE_EPS else "reduced",
                           "remaining_shares": max(kept, 0.0)})
    return {"candidates": candidates, "possible_transfers": transfers, "possible_corporate_actions": actions}


def _symbol_set(rows: list[dict[str, str]]) -> set[str]:
    return {str(r.get("symbol", "") or "").strip().upper() for r in rows if str(r.get("symbol", "") or "").strip()}


def _load_security_master_symbols() -> set[str]:
    from .stores.ref_getters.security_master import security_master_rows
    return {sym for sym in (str(r.get("symbol", "") or r.get("Symbol", "") or "").strip().upper()
                            for r in security_master_rows()) if sym}


def preview_holdings_import(current_text: str, incoming_text: str, *, project_root: str | Path | None = None, mode: str = "replace") -> dict[str, Any]:
    """Return a side-effect-free preview of a holdings CSV import."""
    incoming_rows, header, errors = _csv_dict_rows(incoming_text or "", required_columns=["account", "symbol", "shares", "purchase_price"])
    current_rows, _current_header, _current_errors = _csv_dict_rows(current_text or "", required_columns=["account", "symbol", "shares", "purchase_price"])
    mode = str(mode or "replace").strip().lower()
    if errors:
        return {
            "success": False,
            "schema": "import_preview_v1",
            "kind": "holdings",
            "mode": mode,
            "header": header,
            "errors": errors[:50],
            "received": len(incoming_rows),
            "will_write": False,
        }

    existing_keys = {_holding_key(r) for r in current_rows}
    seen_upload_keys: set[tuple[str, str, str, str, str]] = set()
    duplicate_existing = 0
    duplicate_within_upload = 0
    invalid_share_rows = 0
    invalid_price_rows = 0
    missing_account_rows = 0
    missing_symbol_rows = 0
    date_warnings = 0
    total_market_value = 0.0
    accounts: set[str] = set()

    for row in incoming_rows:
        account = str(row.get("account", "") or "").strip()
        symbol = str(row.get("symbol", "") or "").strip().upper()
        if not account:
            missing_account_rows += 1
        else:
            accounts.add(account)
        if not symbol:
            missing_symbol_rows += 1
        shares = _safe_float(row.get("shares"))
        price = _safe_float(row.get("purchase_price"))
        if shares is None:
            invalid_share_rows += 1
        if price is None:
            invalid_price_rows += 1
        if shares is not None and price is not None:
            total_market_value += shares * price
        if row.get("purchase_date") and not ytd.parse_date(row.get("purchase_date")):
            date_warnings += 1
        key = _holding_key(row)
        if key in existing_keys:
            duplicate_existing += 1
        if key in seen_upload_keys:
            duplicate_within_upload += 1
        seen_upload_keys.add(key)

    current_accounts = {str(r.get("account", "") or "").strip() for r in current_rows if str(r.get("account", "") or "").strip()}
    incoming_symbols = _symbol_set(incoming_rows)
    known_symbols = _load_security_master_symbols()
    symbols_not_in_master = sorted(s for s in incoming_symbols if s not in known_symbols and s != "CASH") if known_symbols else []
    warnings: list[str] = []
    if duplicate_existing or duplicate_within_upload:
        warnings.append(f"{duplicate_existing + duplicate_within_upload} duplicate candidate lot(s) were detected before import.")
    if missing_account_rows or missing_symbol_rows:
        warnings.append(f"{missing_account_rows + missing_symbol_rows} row(s) are missing account or symbol values.")
    if invalid_share_rows or invalid_price_rows:
        warnings.append(f"{invalid_share_rows + invalid_price_rows} row(s) have missing or non-numeric share/price values.")
    if date_warnings:
        warnings.append(f"{date_warnings} row(s) have purchase dates that could not be normalized.")
    if symbols_not_in_master:
        warnings.append(f"{len(symbols_not_in_master)} symbol(s) are not in the security master; pricing may fall back to cache/provider behavior.")

    if mode in _REPLACE_MODES:
        found = detect_sold_lots(current_rows, incoming_rows)
    else:
        found = {"candidates": [], "possible_transfers": [], "possible_corporate_actions": []}
    if found["candidates"]:
        warnings.append(f"{len(found['candidates'])} lot(s) look sold: they are missing or smaller in this file. They will be queued for you to confirm; nothing is recorded as a sale automatically.")
    if found["possible_transfers"]:
        warnings.append(f"{len(found['possible_transfers'])} lot(s) moved to another account and are treated as transfers, not sales.")
    if found["possible_corporate_actions"]:
        warnings.append(f"{len(found['possible_corporate_actions'])} lot(s) look like a split or other corporate action, not a sale.")

    rows_added = len(incoming_rows) if mode in {"replace", "reload", "delete_all_and_reload"} else max(0, len(incoming_rows) - duplicate_existing - duplicate_within_upload)
    total_after = len(incoming_rows) if mode in {"replace", "reload", "delete_all_and_reload"} else len(current_rows) + rows_added

    return {
        "success": True,
        "schema": "import_preview_v1",
        "kind": "holdings",
        "mode": mode,
        "will_write": False,
        "header": header,
        "received": len(incoming_rows),
        "current_rows": len(current_rows),
        "rows_added": rows_added,
        "rows_replaced": len(current_rows) if mode in {"replace", "reload", "delete_all_and_reload"} else 0,
        "total_after": total_after,
        "date_range": _date_range(incoming_rows, "purchase_date"),
        "duplicate_candidates": {
            "matching_existing_rows": duplicate_existing,
            "within_upload_rows": duplicate_within_upload,
            "total": duplicate_existing + duplicate_within_upload,
        },
        "account_summary": {
            "incoming_accounts": sorted(accounts),
            "new_accounts": sorted(accounts - current_accounts),
        },
        "symbol_summary": {
            "incoming_symbols": sorted(incoming_symbols),
            "symbols_not_in_security_master": symbols_not_in_master[:100],
        },
        "data_quality": {
            "missing_account_rows": missing_account_rows,
            "missing_symbol_rows": missing_symbol_rows,
            "invalid_share_rows": invalid_share_rows,
            "invalid_price_rows": invalid_price_rows,
            "unparseable_date_rows": date_warnings,
        },
        "estimated_cost_basis": round(total_market_value, 2),
        "potential_sales": {"count": len(found["candidates"]), **found},
        "warnings": warnings,
    }
