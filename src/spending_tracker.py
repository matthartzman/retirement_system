"""Spending tracker — groups YTD transactions into budgetable categories.

Sits on top of the transaction data imported by the YTD tracking module.
Adds a category-to-group mapping layer, budget allocation by group
(as % of core spending), annualized forecasting, and variance metrics.

Tracking types:
  core           — counts toward core spending budget
  model_managed  — tracked separately by the projection model
  income         — income, not spending
  transfer       — excluded entirely
  business       — business expenses, tracked separately from personal
"""
from __future__ import annotations

import os
from datetime import date, datetime
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import platform_runtime as _platform_runtime  # WI-403: frozen-date seam for every "today" read

__all__ = [
    'load_transactions',
    'load_transactions_extended',
    'load_budget',
    'save_budget',
    'load_category_map',
    'save_category_map',
    'load_taxonomy',
    'taxonomy_flat',
    'group_actuals',
    'budget_by_group',
    'load_mapping_rules',
    'save_mapping_rules',
    'apply_mapping_rules',
]

_TRACKING_CORE = "core"
_TRACKING_MODEL_TYPES = {"housing", "wellness", "travel", "large_disc"}
_TRACKING_INCOME = "income"
_TRACKING_TRANSFER = "transfer"
_TRACKING_BUSINESS = "business"

_CORE_GROUPS = frozenset({
    "Gifts & Donations", "Auto & Transport", "Housing",
    "Bills & Utilities", "Food & Dining", "Lifestyle",
    "Shopping", "Children", "Education", "Wellness",
    "Financial", "Other",
})


def _root(root: Path | None = None) -> Path:
    if root is not None:
        return Path(root)
    base = os.environ.get("RETIREMENT_SYSTEM_BASE_DIR")
    if base:
        return Path(base)
    from .platform_runtime import workspace_root
    return workspace_root()


def _parse_date(s: str) -> date:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%m-%d-%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"Unparseable date: {s}")


def _safe_float(s: str) -> float:
    try:
        return float(s.replace(",", "").replace("$", "").strip())
    except (ValueError, TypeError, AttributeError):
        return 0.0


# ------------------------------------------------------------------
# Data loading
# ------------------------------------------------------------------

def _ytd_transaction_rows(root: Path | None) -> list[dict]:
    """The rows of the plan's ``ytd_transactions`` table (workspace ``root``; file order, text
    cells; ``[]`` when the plan has none)."""
    from .plan_datasets import workspace_dataset_rows  # noqa: PLC0415 - keeps the module import light

    return workspace_dataset_rows(_root(root), "ytd_transactions")


def load_transactions(root: Path | None = None, year: int | None = None) -> list[dict]:
    """Load the plan's YTD transactions, optionally filtered to a calendar year."""
    rows: list[dict] = []
    for row in _ytd_transaction_rows(root):
        try:
            dt = _parse_date((row.get("Date") or "").strip())
            if year is not None and dt.year != year:
                continue
            amount = _safe_float(row.get("Amount", "0"))
        except (ValueError, TypeError):
            continue
        rows.append({
            "date": dt,
            "merchant": (row.get("Merchant") or "").strip(),
            "category": (row.get("Category") or "").strip(),
            "account": (row.get("Account") or "").strip(),
            "amount": amount,
            "owner": (row.get("Owner") or "").strip(),
        })
    return rows


def _annualization_period_days(txns, year: int, today: date | None = None) -> int:
    """Days of `year` the transaction data actually covers: Jan 1 -> last txn.

    Ticket 287. Annualizing observed spending is a run-rate extrapolation, so
    the denominator has to be the span the DATA covers, not the span the
    CALENDAR covers. With the log imported through Jul 31 and today Aug 12,
    dividing by 224 elapsed days rather than 212 understates the run rate by
    ~5%, and the error grows with every day the import lags.

    `ytd_tracking.py` (~1002-1016) already applies this rule, which is why the
    YTD Tracking page and Spending Analysis reported different annualized
    figures for one household. Both exceptions it makes are kept here:

    * A COMPLETED prior year is full data, not a partial period -- extrapolating
      it would inflate history that needs no extrapolation.
    * The period is clamped at `today`, so one mis-keyed future date (a
      2026-12-31 typo) cannot stretch the denominator and silently drive the
      factor toward 1.0 -- the same understatement this ticket fixes, arriving
      from the other direction.

    Deliberately distinct from `ytd_projection_blend._remaining_fraction`,
    which stays today-anchored because "how much of the year is left to spend"
    depends on the calendar, not on whether anyone imported transactions.
    """
    today = today or _platform_runtime.today()
    jan1 = date(year, 1, 1)
    dec31 = date(year, 12, 31)
    if year < today.year:
        return (dec31 - jan1).days + 1
    dates = [d for d in (t.get("date") for t in (txns or [])) if isinstance(d, date) and d.year == year]
    end = max(dates) if dates else today
    end = min(end, today, dec31)
    return max(1, (end - jan1).days + 1)


_GROUP_BUDGET_HEADER = ["group", "budget_pct", "budget_override", "notes"]


def load_budget(root: Path | None = None) -> dict[str, dict]:
    """The plan's ``spending_group_budget`` table → {group: {budget_pct, budget_override, notes}}."""
    result: dict[str, dict] = {}
    for row in _plan_spending_rows(root, "group_budget"):
        group = (row.get("group") or "").strip()
        if not group:
            continue
        result[group] = {
            "budget_pct": _safe_float(row.get("budget_pct", "")),
            "budget_override": _safe_float(row.get("budget_override", "")),
            "notes": (row.get("notes") or "").strip(),
        }
    return result


def save_budget(root: Path | None, budget: dict[str, dict]) -> None:
    """Replace the plan's ``spending_group_budget`` table."""
    rows = []
    for group in sorted(budget):
        b = budget[group]
        rows.append({
            "group": group,
            "budget_pct": f"{b.get('budget_pct', 0):.1f}" if b.get("budget_pct") else "",
            "budget_override": f"{b.get('budget_override', 0):.0f}" if b.get("budget_override") else "",
            "notes": b.get("notes", ""),
        })
    _write_plan_spending_rows(root, "group_budget", _GROUP_BUDGET_HEADER, rows)


# ------------------------------------------------------------------
# Computation
# ------------------------------------------------------------------

def group_actuals(root: Path | None = None, year: int | None = None) -> dict:
    """Aggregate outflow transactions by group using the category map.

    Returns core-only totals for budgeting, plus model_managed and
    business breakouts for reference.
    """
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year

    cat_map = load_category_map(r)
    txns = load_transactions(r, year)

    # Ticket 287: extrapolate over the period the data covers, not the calendar.
    days_elapsed = _annualization_period_days(txns, year)
    annual_factor = 365.0 / days_elapsed

    groups: dict[str, dict[str, Any]] = {}
    model_managed: dict[str, dict[str, float]] = {}
    business_total = 0.0
    unmapped: set[str] = set()

    def _accum(g: dict, cat: str, merchant: str, spend: float) -> None:
        g["actual"] += spend
        cd = g["categories"].setdefault(cat, {"total": 0.0, "merchants": {}})
        cd["total"] += spend
        md = cd["merchants"].setdefault(merchant or "(no merchant)", {"total": 0.0, "count": 0})
        md["total"] += spend
        md["count"] += 1

    for txn in txns:
        amount = txn["amount"]
        if amount >= 0:
            continue
        spend = abs(amount)
        cat = txn["category"]
        merchant = txn.get("merchant", "") or ""
        cat_lower = cat.lower()
        mapping = cat_map.get(cat_lower)

        if mapping is None:
            unmapped.add(cat)
            mapping = {"group": "Other", "supergroup": "Expenses",
                       "tracking": _TRACKING_CORE, "category": cat}

        tracking = mapping["tracking"]
        if tracking in (_TRACKING_TRANSFER, _TRACKING_INCOME):
            continue
        if tracking in _TRACKING_MODEL_TYPES:
            t = tracking
            if t not in model_managed:
                model_managed[t] = {}
            cat = mapping.get("category", "")
            model_managed[t][cat] = model_managed[t].get(cat, 0) + spend
            continue
        if tracking == _TRACKING_BUSINESS:
            business_total += spend
            g = groups.setdefault("Business", {"actual": 0.0, "categories": {}, "is_business": True})
            _accum(g, cat, merchant, spend)
            continue

        group_name = mapping["group"]
        g = groups.setdefault(group_name, {"actual": 0.0, "categories": {}, "is_business": False})
        _accum(g, cat, merchant, spend)

    total_core = sum(g["actual"] for g in groups.values() if not g.get("is_business"))

    def _serialize_cats(cat_dict: dict) -> list[dict]:
        result = []
        for c, cd in sorted(cat_dict.items(), key=lambda x: -x[1]["total"]):
            merchants = [{"merchant": m, "actual": round(md["total"], 2), "count": md["count"]}
                         for m, md in sorted(cd["merchants"].items(), key=lambda x: -x[1]["total"])]
            result.append({"category": c, "actual": round(cd["total"], 2), "merchants": merchants})
        return result

    result_groups = []
    for gn in sorted(groups):
        g = groups[gn]
        result_groups.append({
            "group": gn,
            "actual": round(g["actual"], 2),
            "annualized": round(g["actual"] * annual_factor, 2),
            "is_business": g.get("is_business", False),
            "categories": _serialize_cats(g["categories"]),
        })

    return {
        "groups": result_groups,
        "total_core_actual": round(total_core, 2),
        "total_core_annualized": round(total_core * annual_factor, 2),
        "business_actual": round(business_total, 2),
        "business_annualized": round(business_total * annual_factor, 2),
        "days_elapsed": days_elapsed,
        "annualization_factor": round(annual_factor, 4),
        "unmapped_categories": sorted(unmapped),
        "model_managed": {k: {cat: round(v, 2) for cat, v in cats.items()} for k, cats in model_managed.items()},
    }


def budget_by_group(root: Path | None = None, core_spending: float = 0) -> dict:
    """Compute budget amounts from percentages x model core spending."""
    r = _root(root)
    budget = load_budget(r)
    groups: dict[str, dict] = {}
    total = 0.0
    for group_name, b in budget.items():
        if b.get("budget_override"):
            amount = b["budget_override"]
        elif b.get("budget_pct") and core_spending > 0:
            amount = round(core_spending * b["budget_pct"] / 100, 2)
        else:
            amount = 0.0
        groups[group_name] = {
            "budget_pct": b.get("budget_pct", 0),
            "budget_amount": amount,
            "budget_override": b.get("budget_override", 0),
        }
        total += amount

    return {
        "groups": groups,
        "total_budget": round(total, 2),
        "model_core_spending": core_spending,
    }


def seed_budget_from_actuals(root: Path | None = None, year: int | None = None,
                             core_spending: float = 0) -> dict[str, dict]:
    """Initialize the plan's group budget table from transaction history proportions."""
    r = _root(root)
    actuals = group_actuals(r, year)
    total = actuals["total_core_annualized"]
    if total <= 0:
        return {}
    budget: dict[str, dict] = {}
    for g in actuals["groups"]:
        if g.get("is_business"):
            continue
        pct = round(g["annualized"] / total * 100, 1)
        budget[g["group"]] = {
            "budget_pct": pct,
            "budget_override": 0.0,
            "notes": f"Seeded from {actuals['days_elapsed']}d actuals",
        }
    save_budget(r, budget)
    return budget


# ==================================================================
# Taxonomy  —  3-tier (Tracking Type → Group → Category)
# ==================================================================

#: Canonical display order for the 7 tracking types. Wellness and Housing
#: sort last (moved 2026-09) -- both have their own dedicated detail pages
#: elsewhere in the app, so pushing them past the categories entered directly
#: on the Spending Model page keeps that page's own content up front.
TRACKING_TYPE_ORDER = [
    "Income", "Taxes", "Core Expenses", "Travel", "Large Discretionary",
    "Business", "Wellness", "Housing",
]

#: Map legacy flat-tracking strings to canonical tracking-type names.
_LEGACY_TRACKING_MAP = {
    "core": "Core Expenses",
    "housing": "Housing",
    "wellness": "Wellness",
    "travel": "Travel",
    "large_disc": "Large Discretionary",
    "business": "Business",
    "model_managed": "Housing",
}


# ------------------------------------------------------------------
# Mapping rules  (keyword -> category_id)
# ------------------------------------------------------------------

# ------------------------------------------------------------------
# Extended transaction loader
# ------------------------------------------------------------------

def load_transactions_extended(root=None, year=None):
    """Load the plan's YTD transactions including taxonomy columns if present (columns beyond
    the YTD set are kept per row by the table)."""
    rows = []
    from .ytd_tracking import investment_account_names
    invest = investment_account_names(_root(root) / "input")
    for row in _ytd_transaction_rows(root):
        try:
            dt     = _parse_date((row.get("Date") or "").strip())
            if year is not None and dt.year != year:
                continue
            amount = _safe_float(row.get("Amount","0"))
        except (ValueError, TypeError):
            continue
        rows.append({
            "date":               dt,
            "merchant":           (row.get("Merchant")        or "").strip(),
            "category":           (row.get("Category")        or "").strip(),
            "account":            (row.get("Account")         or "").strip(),
            "amount":             amount,
            "owner":              (row.get("Owner")           or "").strip(),
            "mapped_category_id": (row.get("MappedCategoryId") or "").strip(),
            "confirmed":          (row.get("Confirmed") or "").strip().lower() in ("1","true","yes"),
            "notes":              (row.get("Notes") or "").strip(),
            "statement":          (row.get("Original Statement") or "").strip(),
            "tags":               (row.get("Tags") or "").strip(),
            "investment":         (row.get("Account") or "").strip().lower() in invest,
        })
    return rows


def _shared_ytd_class(txn: dict) -> str:
    """Classify a loaded transaction with the YTD panel's classifier.

    Single source of truth so the Spending Budget Tracker and This Year
    Performance agree on which rows are transfers (excluded) versus spending.
    """
    from .ytd_tracking import classify_cash_transaction
    if txn.get("investment"):
        # Cash inside an investment account (fees, misc income, transfers, contributions) is not household spending or
        # income; an external withdrawal reaches spending once, as the deposit row in the checking account (cash plan 4.6).
        return "transfer"
    return classify_cash_transaction({
        "Category": txn.get("category", ""), "Merchant": txn.get("merchant", ""),
        "Notes": txn.get("notes", ""), "Tags": txn.get("tags", ""),
        "Original Statement": txn.get("statement", ""), "Amount": txn.get("amount", 0),
    })


# ------------------------------------------------------------------
# Budget by category_id
# ------------------------------------------------------------------

# ------------------------------------------------------------------
# Taxonomy-aware spending summary
# ------------------------------------------------------------------


# ==================================================================
# Unified spending taxonomy / alias / budget model (2026-06-24 spec)
# ==================================================================
# The functions below keep the old public function names as compatibility shims while moving
# storage toward:
#   - taxonomy (plan file table ``spending_taxonomy``, WP6.3a; was client_spending_taxonomy.csv):
#     tracking_type, group, category_id, label, origin, status, notes
#   - aliases (plan file table ``spending_aliases``, WP6.3a; was client_spending_aliases.csv):
#     match_value, match_field, exact, priority, category_id, source
#   - budget (plan file table ``spending_budget``, WP6.3b; was client_spending_budget.csv):
#     kind, key, label, annual_budget, start_year, end_year, one_time_year, notes, ...
# The taxonomy and aliases live in the plan of the workspace ``root`` (the active plan for the
# live workspace, else ``<root>/plan.rpx``; ``active_plan.plan_path_for_workspace``).

import re as _unified_re

_TAXONOMY_HEADER = ["tracking_type", "group", "category_id", "label", "origin", "status", "notes"]
_ALIAS_HEADER = ["match_value", "match_field", "exact", "priority", "category_id", "source"]
_BUDGET_HEADER = ["kind", "key", "label", "annual_budget", "start_year", "end_year", "one_time_year", "notes", "_mode", "line_section", "line_mode", "no_annualize"]
_EXCLUDED_TRACKING_TYPES_FOR_SPEND_BASE = {"Income", "Transfer", "Business", "Housing", "Wellness", "Taxes"}
_TIME_BOUNDED_TRACKING_TYPES = {"Travel", "Large Discretionary", "Taxes"}
# Lumpy/one-time categories -- paid in one or a few installments a year
# rather than smoothly, so scaling the observed-so-far amount by
# days-elapsed can overstate (or understate) the annualized figure several-
# fold depending on when in the year the payment landed. Dangerous
# specifically because this figure is what "Load annualized current spend"
# (spending_service.load_actuals_payload) writes directly into the
# household's annual budget, with no undo.
#
# This is the DEFAULT only. A category or group's own budget row
# ("no_annualize" in the plan's spending_budget table, toggled from the Budgeting
# UI -- see _row_no_annualize/_resolve_no_annualize below) always overrides
# it, so a household can flag any other lumpy line item (or un-flag one of
# these defaults) without a code change. Category id is used here rather
# than the whole "Housing" tracking type, which also has genuinely smooth
# monthly costs (mortgage, utilities) that should stay day-prorated by
# default.
_TIME_BOUNDED_CATEGORY_IDS = {"real_estate_taxes"}
_TRANSFER_NAMES = {"Transfer", "Transfers"}


def _parse_bool_or_none(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if value is None:
        return None
    text = str(value).strip().upper()
    if text in ("TRUE", "YES", "1"):
        return True
    if text in ("FALSE", "NO", "0"):
        return False
    return None


def _row_no_annualize(row: dict | None) -> bool | None:
    if not row:
        return None
    return _parse_bool_or_none(row.get("no_annualize"))


def _resolve_no_annualize(
    *, tt: str, cid: str, cat_row: dict | None, group_row: dict | None,
) -> bool:
    """Whether this category's actual-to-date should be reported as-is
    (True) instead of scaled by the elapsed-time annual_factor (False).

    Resolution order: the category's own budget-row toggle, then the
    group's (so a group-level budget -- "maybe all budgeted at group level
    vs. detail" -- only needs the toggle set once), then the built-in
    tracking-type/category-id defaults above.
    """
    override = _row_no_annualize(cat_row)
    if override is None:
        override = _row_no_annualize(group_row)
    if override is not None:
        return override
    return tt == "Income" or tt in _TIME_BOUNDED_TRACKING_TYPES or cid in _TIME_BOUNDED_CATEGORY_IDS


def slugify_category(value: str, max_len: int = 64) -> str:
    """Stable lowercase category-id slug used by migration/promote flows."""
    raw = str(value or "").strip().lower()
    slug = _unified_re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    return (slug[:max_len].strip("_") or "uncategorized")


def _csv_bool(value: Any, default: bool = False) -> bool:
    if value is None or value == "":
        return default
    return str(value).strip().lower() in {"1", "true", "yes", "y", "on"}


def _safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(str(value or "").replace(",", "").strip()))
    except Exception:
        return default


def _normalize_tracking_type(value: str) -> str:
    raw = str(value or "").strip()
    if not raw:
        return "Core Expenses"
    lower = raw.lower()
    if lower in _LEGACY_TRACKING_MAP:
        return _LEGACY_TRACKING_MAP[lower]
    if lower in {"large discretionary expenses", "large discretionary"}:
        return "Large Discretionary"
    if lower in {"business expenses", "business"}:
        return "Business"
    if lower in {"transfer", "transfers"}:
        return "Transfer"
    for tt in TRACKING_TYPE_ORDER + ["Transfer"]:
        if lower == tt.lower():
            return tt
    return raw


def _normalize_spending_group_assignment(tracking_type: str, group: str, category_id: str, label: str) -> tuple[str, str]:
    """Apply current category architecture to legacy/stale taxonomy rows."""
    tt = _normalize_tracking_type(tracking_type)
    grp = (group or "Other").strip()
    cid = (category_id or "").strip().lower()
    lab = (label or "").strip().lower()

    # income_taxes was originally promoted from the legacy Transfer/Financial
    # bucket during the unified-spending migration. Force it onto its own
    # "Taxes" tracking type regardless of what a household's CSV still has
    # stored, so it stops being silently excluded as a transfer. This is a
    # read-time normalization (like the entertainment_recreation rule below),
    # not a one-time migration script, so it self-heals every plan.
    #
    # Matched on label as well as category_id (like entertainment_recreation
    # below): a household can end up with a second "Income Taxes"-labeled
    # category under a different internal id (e.g. manually re-added at some
    # point while the original was still misbehaving) whose transactions
    # would otherwise still be silently dropped even after this fix, with no
    # visible sign beyond an undercounted total -- every transaction still
    # displays the same "Income Taxes" category text either way.
    if cid == "income_taxes" or lab in {"income taxes", "income tax"}:
        return "Taxes", "Taxes"

    # Cross-cutting group consolidation requested in the spending architecture follow-ups.
    if grp in {"Food / Dining", "Food & Dining"}:
        grp = "Food & Dining"
    if grp in {"Gifts & Donations", "Gifts / Charity", "Gifts Charity"}:
        grp = "Gifts Charity"
    if grp in {"Travel & Lifestyle", "Lifestyle", "Travel Detail"} and tt == "Travel":
        grp = "Travel"
    if grp == "Transportation":
        grp = "Auto & Transport"

    if cid in {"entertainment_recreation", "entertainment_and_recreation"} or lab in {"entertainment & recreation", "entertainment/recreation", "entertainment and recreation"}:
        return "Travel", "Travel"

    if tt == "Housing":
        housing_groups = {
            "mortgage": "Mortgage",
            "rent": "Mortgage",
            "real_estate_taxes": "Real Estate Taxes",
            "ho_insurance": "Other",
            "homeowners_insurance": "Other",
            "garbage": "Utilities",
            "gas_electric": "Utilities",
            "internet_cable": "Utilities",
            "phone": "Utilities",
            "sewer": "Utilities",
            "water": "Utilities",
            "dry_cleaners": "Utilities",
            "pest_control": "Utilities",
            "home_improvement": "Home Improvement",
            "other_improvement": "Home Improvement",
            "home_maintenance": "Maintenance",
            "furniture_home_decor_kitchenware": "Other",
            "house_cleaning": "Other",
            "lawn_service_garden_flowers": "Other",
            "sprinkler_maintenance": "Other",
        }
        if cid in housing_groups:
            return "Housing", housing_groups[cid]
        if grp == "Bills & Utilities":
            return "Housing", "Utilities"
        if grp == "Housing":
            return "Housing", "Other"

    # Business is shown as one tracking type with the requested business categories underneath it.
    if tt == "Business":
        return "Business", "Business"

    premium_ids = {"pre65_wellness_premium", "wellness_premium", "medicare_part_b", "medicare_part_d", "medigap_premium", "aca_marketplace_premium", "cobra_premium", "employer_health_premium"}
    if tt == "Wellness" and cid in premium_ids:
        return "Wellness", "Healthcare Premium"
    if tt == "Wellness" and cid in {"annual_oop_max", "annual_oop_estimate_today"}:
        return "Wellness", "Medical Cap Reference"

    health_tokens = ("dentist", "dental", "vision", "medical", "health", "pharmacy", "drug", "rx", "otc", "dermatologist", "doctor", "hospital", "therapy", "medicare", "premium")
    if tt == "Core Expenses" and (grp == "Wellness" or any(tok in cid or tok in lab for tok in health_tokens)):
        if "dental" in cid or "dentist" in cid or "dental" in lab or "dentist" in lab:
            return "Wellness", "Dental"
        if "vision" in cid or "vision" in lab or "eye" in cid or "eye" in lab:
            return "Wellness", "Vision"
        if any(tok in cid or tok in lab for tok in ("drug", "rx", "pharmacy", "otc")):
            return "Wellness", "Drugs - Rx/OTC"
        if any(tok in cid or tok in lab for tok in ("premium", "medicare")):
            return "Wellness", "Healthcare Premium"
        return "Wellness", "Medical"
    return tt, grp


def _plan_spending_rows(root, name: str) -> list[dict]:
    """Rows of spending dataset ``name`` (``"taxonomy"``, ``"aliases"``, ``"budget"`` ...) in the plan of
    workspace ``root``."""
    from .plan_datasets import workspace_dataset_rows  # noqa: PLC0415 - keeps the module import light

    return workspace_dataset_rows(_root(root), f"spending_{name}")


def _month_field(row) -> dict[str, str]:
    """``{"one_time_month": "1".."12"}`` for a one-time purchase that carries a month, else ``{}``. The column is
    optional: rows without it are stored exactly as before."""
    text = str((row or {}).get("one_time_month") or "").strip()
    return {"one_time_month": str(int(text))} if text.isdigit() and 1 <= int(text) <= 12 else {}


def _write_plan_spending_rows(root, name: str, header: list[str], rows: list[dict]) -> None:
    """Replace spending dataset ``name`` in the plan of workspace ``root`` with ``rows``
    (only the ``header`` columns, as text)."""
    from .plan_datasets import write_workspace_dataset_rows  # noqa: PLC0415

    clean = [{**{k: ("" if row.get(k) is None else str(row.get(k))) for k in header}, **_month_field(row)}
             for row in rows]
    write_workspace_dataset_rows(_root(root), f"spending_{name}", clean)


def _plan_recovery_seed_rows(root) -> list[dict]:
    """Rows of the recovery seed of the plan of workspace ``root`` (a plan revision; ``[]`` when none)."""
    from .plan_datasets import workspace_recovery_seed_rows  # noqa: PLC0415

    return workspace_recovery_seed_rows(_root(root))


def _taxonomy_rows(root=None, include_deleted: bool = True) -> list[dict]:
    """Return normalized taxonomy rows of the plan's ``spending_taxonomy`` table.

    The legacy section/subsection/label/value file layout was converted once by the one-time
    legacy converter (removed in Wave 5)."""
    out: list[dict] = []
    for row in _plan_spending_rows(root, "taxonomy"):
        tt = _normalize_tracking_type(row.get("tracking_type"))
        grp = (row.get("group") or "Other").strip()
        cid = (row.get("category_id") or "").strip()
        label = (row.get("label") or cid).strip()
        origin = (row.get("origin") or "template").strip().lower() or "template"
        status = (row.get("status") or "active").strip().lower() or "active"
        notes = (row.get("notes") or "").strip()
        if not (tt and grp and cid):
            continue
        if status not in {"active", "deleted"}:
            status = "active"
        if origin not in {"template", "transaction", "custom"}:
            origin = "custom"
        tt, grp = _normalize_spending_group_assignment(tt, grp, cid, label)
        normalized = {
            "tracking_type": tt,
            "group": grp,
            "category_id": cid,
            "label": label,
            "origin": origin,
            "status": status,
            "notes": notes,
        }
        if include_deleted or status != "deleted":
            out.append(normalized)
    return out


def _write_taxonomy_rows(root, rows: list[dict]) -> None:
    normalized: list[dict] = []
    seen: set[str] = set()
    for row in rows:
        cid = (row.get("category_id") or row.get("id") or "").strip()
        if not cid or cid in seen:
            continue
        seen.add(cid)
        label = (row.get("label") or cid).strip()
        tt, grp = _normalize_spending_group_assignment(row.get("tracking_type"), row.get("group"), cid, label)
        normalized.append({
            "tracking_type": tt,
            "group": grp,
            "category_id": cid,
            "label": label,
            "origin": (row.get("origin") or "custom").strip().lower() or "custom",
            "status": (row.get("status") or "active").strip().lower() or "active",
            "notes": (row.get("notes") or "").strip(),
        })
    order = {tt: i for i, tt in enumerate(TRACKING_TYPE_ORDER + ["Transfer"])}
    normalized.sort(key=lambda r: (order.get(r["tracking_type"], 999), r["group"].lower(), r["label"].lower(), r["category_id"]))
    _write_plan_spending_rows(root, "taxonomy", _TAXONOMY_HEADER, normalized)


def load_taxonomy(root=None, include_deleted: bool = False):
    """Load canonical taxonomy as Tracking Type -> Group -> active categories.

    Back-compat: accepts the legacy section/subsection/label/value header.
    """
    result: dict[str, dict] = {}
    for row in _taxonomy_rows(root, include_deleted=include_deleted):
        if not include_deleted and row.get("status") == "deleted":
            continue
        tt = row["tracking_type"]
        grp = row["group"]
        result.setdefault(tt, {"label": tt, "groups": {}})
        result[tt]["groups"].setdefault(grp, {"label": grp, "categories": []})
        result[tt]["groups"][grp]["categories"].append({
            "id": row["category_id"],
            "label": row["label"],
            "notes": row.get("notes", ""),
            "origin": row.get("origin", "custom"),
            "status": row.get("status", "active"),
        })
    for tdata in result.values():
        for gdata in tdata["groups"].values():
            gdata["categories"].sort(key=lambda c: (c.get("label") or c.get("id") or "").lower())
    return result


def taxonomy_flat(root=None, include_deleted: bool = False):
    """Flat index: category_id -> {id, label, group, tracking_type, origin, status}."""
    flat: dict[str, dict] = {}
    for row in _taxonomy_rows(root, include_deleted=include_deleted):
        if not include_deleted and row.get("status") == "deleted":
            continue
        flat[row["category_id"]] = {
            "id": row["category_id"],
            "label": row["label"],
            "group": row["group"],
            "tracking_type": row["tracking_type"],
            "origin": row.get("origin", "custom"),
            "status": row.get("status", "active"),
            "notes": row.get("notes", ""),
        }
    return flat


def _unique_category_id(root, wanted: str) -> str:
    flat = taxonomy_flat(root, include_deleted=True)
    base = slugify_category(wanted)
    cid = base
    n = 2
    while cid in flat:
        cid = f"{base}_{n}"
        n += 1
    return cid


def save_taxonomy_category(root, tracking_type, group, cat_id, label, notes="", origin="custom", status="active"):
    rows = _taxonomy_rows(root, include_deleted=True)
    if any(r["category_id"] == cat_id for r in rows):
        raise ValueError(f"Category id '{cat_id}' already exists")
    rows.append({
        "tracking_type": _normalize_tracking_type(tracking_type),
        "group": (group or "Other").strip(),
        "category_id": (cat_id or "").strip(),
        "label": (label or cat_id or "").strip(),
        "origin": origin or "custom",
        "status": status or "active",
        "notes": notes or "",
    })
    _write_taxonomy_rows(root, rows)


def update_taxonomy_category(root, cat_id, label=None, notes=None, tracking_type=None, group=None):
    rows = _taxonomy_rows(root, include_deleted=True)
    found = False
    for row in rows:
        if row["category_id"] == cat_id:
            found = True
            if label is not None and str(label).strip():
                row["label"] = str(label).strip()
            if notes is not None:
                row["notes"] = str(notes or "").strip()
            if tracking_type is not None and str(tracking_type).strip():
                row["tracking_type"] = _normalize_tracking_type(tracking_type)
            if group is not None and str(group).strip():
                row["group"] = str(group).strip()
            break
    if found:
        _write_taxonomy_rows(root, rows)
    return found


def delete_taxonomy_category(root, cat_id):
    """Soft-delete a category row. Deleted template categories are restorable."""
    rows = _taxonomy_rows(root, include_deleted=True)
    found = False
    for row in rows:
        if row["category_id"] == cat_id:
            row["status"] = "deleted"
            found = True
            break
    if found:
        _write_taxonomy_rows(root, rows)
    return found


def delete_taxonomy_group(root, tracking_type: str, group: str) -> bool:
    """Delete an empty taxonomy group. Groups are implicit, so active categories block deletion."""
    tt = _normalize_tracking_type(tracking_type)
    grp = (group or "").strip()
    if not grp:
        return False
    rows = _taxonomy_rows(root, include_deleted=True)
    normalized = []
    active_count = 0
    removable_count = 0
    for row in rows:
        row_tt, row_grp = _normalize_spending_group_assignment(row.get("tracking_type"), row.get("group"), row.get("category_id"), row.get("label"))
        same_group = row_tt == tt and row_grp == grp
        if same_group and row.get("status") != "deleted":
            active_count += 1
        if same_group and row.get("status") == "deleted":
            removable_count += 1
            continue
        normalized.append(row)
    if active_count:
        raise ValueError("Group must have no active categories before it can be deleted")
    if removable_count:
        _write_taxonomy_rows(root, normalized)
    return True


def restore_taxonomy_category(root, cat_id):
    rows = _taxonomy_rows(root, include_deleted=True)
    found = False
    for row in rows:
        if row["category_id"] == cat_id:
            row["status"] = "active"
            found = True
            break
    if found:
        _write_taxonomy_rows(root, rows)
        budget = load_unified_budget(root)
        if not any(b.get("kind") == "category" and b.get("key") == cat_id for b in budget):
            budget.append({"kind": "category", "key": cat_id, "label": taxonomy_flat(root, True).get(cat_id, {}).get("label", cat_id), "annual_budget": 0, "start_year": "", "end_year": "", "one_time_year": "", "notes": "Restored at $0"})
            save_unified_budget(root, budget)
    return found


def restore_template_categories(root):
    """Restore every soft-deleted template category and ensure it has a $0 budget row."""
    rows = _taxonomy_rows(root, include_deleted=True)
    restored = []
    for row in rows:
        if row.get("origin") == "template" and row.get("status") == "deleted":
            row["status"] = "active"
            restored.append(row["category_id"])
    if restored:
        _write_taxonomy_rows(root, rows)
        budget = load_unified_budget(root)
        existing = {b.get("key") for b in budget if b.get("kind") == "category"}
        flat_all = taxonomy_flat(root, include_deleted=True)
        for cid in restored:
            if cid not in existing:
                budget.append({"kind": "category", "key": cid, "label": flat_all.get(cid, {}).get("label", cid), "annual_budget": 0, "start_year": "", "end_year": "", "one_time_year": "", "notes": "Restored template category at $0"})
        save_unified_budget(root, budget)
    return restored


def restore_template_group(root, tracking_type: str, group: str):
    """Restore soft-deleted template categories for one Tracking Type/Group at $0."""
    tt = _normalize_tracking_type(tracking_type)
    grp = str(group or "").strip()
    rows = _taxonomy_rows(root, include_deleted=True)
    restored = []
    for row in rows:
        if (row.get("origin") == "template" and row.get("status") == "deleted"
                and row.get("tracking_type") == tt and row.get("group") == grp):
            row["status"] = "active"
            restored.append(row["category_id"])
    if restored:
        _write_taxonomy_rows(root, rows)
        budget = load_unified_budget(root)
        existing = {b.get("key") for b in budget if b.get("kind") == "category"}
        flat_all = taxonomy_flat(root, include_deleted=True)
        for cid in restored:
            if cid not in existing:
                budget.append({"kind": "category", "key": cid, "label": flat_all.get(cid, {}).get("label", cid), "annual_budget": 0, "start_year": "", "end_year": "", "one_time_year": "", "notes": "Loaded template category at $0"})
        save_unified_budget(root, budget)
    return restored


def hide_unused_template_categories(root):
    """Soft-delete unused template rows so a new budget starts from transaction/custom categories.

    Template rows stay active when they already have aliases, category/group/line budget
    dollars, or detail lines. They can later be loaded by group.
    """
    rows = _taxonomy_rows(root, include_deleted=True)
    aliases = load_aliases(root)
    alias_ids = {a.get("category_id") for a in aliases if a.get("category_id")}
    budget_rows = load_unified_budget(root)
    budget_ids = {b.get("key") for b in budget_rows if b.get("kind") in {"category", "line"} and (_safe_float(str(b.get("annual_budget", 0))) != 0 or b.get("kind") == "line")}
    changed = []
    for row in rows:
        cid = row.get("category_id")
        if row.get("origin") == "template" and row.get("status") == "active" and cid not in alias_ids and cid not in budget_ids:
            row["status"] = "deleted"
            changed.append(cid)
    if changed:
        _write_taxonomy_rows(root, rows)
    return changed


def save_aliases(root, aliases: list[dict]) -> None:
    rows = []
    seen = set()
    for a in aliases or []:
        mv = str(a.get("match_value") or a.get("keyword") or "").strip()
        cid = str(a.get("category_id") or "").strip()
        if not (mv and cid):
            continue
        row = {
            "match_value": mv,
            "match_field": (a.get("match_field") or "category").strip().lower() or "category",
            "exact": "1" if _csv_bool(a.get("exact"), True) else "0",
            "priority": str(_safe_int(a.get("priority"), 50)),
            "category_id": cid,
            "source": (a.get("source") or "user").strip().lower() or "user",
        }
        key = (row["match_value"].lower(), row["match_field"], row["exact"], row["category_id"])
        if key in seen:
            continue
        seen.add(key)
        rows.append(row)
    rows.sort(key=lambda r: (-_safe_int(r["priority"], 50), r["match_value"].lower(), r["category_id"]))
    _write_plan_spending_rows(root, "aliases", _ALIAS_HEADER, rows)


def add_alias(root, match_value, category_id, match_field="category", exact=True, priority=90, source="user"):
    flat = taxonomy_flat(root)
    if category_id not in flat:
        raise ValueError(f"Unknown category_id '{category_id}'")
    aliases = load_aliases(root)
    aliases = [a for a in aliases if not (str(a.get("match_value", "")).lower() == str(match_value).strip().lower() and str(a.get("match_field", "category")).lower() == str(match_field).lower())]
    aliases.append({"match_value": match_value, "match_field": match_field, "exact": exact, "priority": priority, "category_id": category_id, "source": source})
    save_aliases(root, aliases)


def _resolve_alias(txn: dict, aliases: list[dict], flat: dict) -> str:
    merchant = (txn.get("merchant") or "").lower()
    category = (txn.get("category") or "").lower()
    for alias in aliases:
        cid = alias.get("category_id") or ""
        if cid not in flat:
            continue
        field = (alias.get("match_field") or "category").lower()
        target = merchant if field == "merchant" else category
        needle = str(alias.get("match_value") or "").lower()
        if not needle:
            continue
        if alias.get("exact"):
            if target == needle:
                return cid
        elif needle in target:
            return cid
    return ""


def apply_mapping_rules(txns, rules=None, flat=None):
    """Compatibility wrapper: annotate transactions using unified aliases."""
    aliases = rules if rules is not None else []
    # Accept both legacy rule shape and unified alias shape.
    normalized = []
    for rule in aliases or []:
        normalized.append({
            "match_value": rule.get("match_value") or rule.get("keyword") or "",
            "match_field": rule.get("match_field") or "category",
            "exact": bool(rule.get("exact")),
            "priority": _safe_int(rule.get("priority"), 50),
            "category_id": rule.get("category_id") or "",
            "source": rule.get("source") or "seed",
        })
    normalized.sort(key=lambda a: (-_safe_int(a.get("priority"), 50), str(a.get("match_value", "")).lower()))
    flat = flat or {}
    for txn in txns:
        existing = txn.get("mapped_category_id", "")
        cid = _resolve_alias(txn, normalized, flat) if normalized else ""
        txn["mapped_category_id"] = ("auto:" + cid) if cid else (existing or "")
    return txns


def save_mapping_rules(root, rules):
    """Compatibility: save rules as the plan's spending aliases."""
    save_aliases(root, [{
        "match_value": r.get("match_value") or r.get("keyword") or "",
        "category_id": r.get("category_id") or "",
        "match_field": r.get("match_field") or "category",
        "exact": r.get("exact", True),
        "priority": r.get("priority", 50),
        "source": r.get("source") or "user",
    } for r in rules or []])


def _legacy_budget_to_unified(root=None) -> list[dict]:
    rows = _plan_spending_rows(root, "budget")
    out: list[dict] = []
    if not rows:
        return out
    for row in rows:
        kind = (row.get("kind") or "category").strip().lower()
        key = (row.get("key") or "").strip()
        if not (kind and key):
            continue
        out.append({
            "kind": kind,
            "key": key,
            "label": (row.get("label") or "").strip(),
            "annual_budget": _safe_float(row.get("annual_budget", "")),
            "start_year": (row.get("start_year") or "").strip(),
            "end_year": (row.get("end_year") or "").strip(),
            "one_time_year": (row.get("one_time_year") or "").strip(),
            "notes": (row.get("notes") or "").strip(),
            "_mode": (row.get("_mode") or "").strip(),
            "line_section": (row.get("line_section") or "").strip(),
            "line_mode": (row.get("line_mode") or "").strip(),
            "no_annualize": (row.get("no_annualize") or "").strip(),
            **_month_field(row),
        })
    return out


def _budget_row_total(rows: list[dict], kinds: set[str] | None = None) -> float:
    if kinds is None:
        kinds = {"category", "group", "line"}
    total = 0.0
    for row in rows or []:
        if (row.get("kind") or "category").strip().lower() in kinds:
            total += abs(_safe_float(str(row.get("annual_budget", ""))))
    return total


def _merge_budget_seed(current: list[dict], seed: list[dict], *, only_when_zero: bool = True) -> tuple[list[dict], int]:
    """Merge nonzero seed rows into a possibly zeroed budget file.

    This is intentionally conservative: existing nonzero rows win, seed values
    fill only missing/zero category/group rows, and line rows are added only when
    the current line key has no nonzero current line. It is used to recover from
    UI/autosave regressions that replaced the budget object with zeros.
    """
    merged = [dict(r) for r in (current or [])]
    idx: dict[tuple[str, str], dict] = {}
    for row in merged:
        kind = (row.get("kind") or "category").strip().lower()
        key = (row.get("key") or row.get("category_id") or "").strip()
        if key:
            idx[(kind, key)] = row

    changed = 0
    for row in seed or []:
        kind = (row.get("kind") or "category").strip().lower()
        key = (row.get("key") or row.get("category_id") or "").strip()
        seed_amt = _safe_float(str(row.get("annual_budget", "")))
        if not key or kind not in {"category", "group", "line"} or seed_amt == 0:
            continue
        cur = idx.get((kind, key))
        cur_amt = _safe_float(str((cur or {}).get("annual_budget", "")))
        if cur is None:
            merged.append(dict(row))
            idx[(kind, key)] = merged[-1]
            changed += 1
        elif (not only_when_zero) or cur_amt == 0:
            cur.update(dict(row))
            changed += 1
    return merged, changed


def recover_spending_budget_from_seed(root=None, *, persist: bool = True, force: bool = False) -> dict:
    """Recover nonzero spending budget rows from the plan's recovery seed (a plan revision).

    Returns a small status dict for UI/API callers. Force=False only fills
    missing/zero rows; it never overwrites a current nonzero budget.
    """
    r = _root(root)
    seed_rows_raw = _plan_recovery_seed_rows(r)
    if not seed_rows_raw:
        return {"success": False, "recovered": 0, "error": "No recovery seed is available."}
    current = _legacy_budget_to_unified(r)
    seed: list[dict] = []
    if {"kind", "key"}.issubset(set(seed_rows_raw[0])):
        for row in seed_rows_raw:
            kind = (row.get("kind") or "category").strip().lower()
            key = (row.get("key") or "").strip()
            if kind and key:
                seed.append({
                    "kind": kind,
                    "key": key,
                    "label": (row.get("label") or "").strip(),
                    "annual_budget": _safe_float(str(row.get("annual_budget", ""))),
                    "start_year": (row.get("start_year") or "").strip(),
                    "end_year": (row.get("end_year") or "").strip(),
                    "one_time_year": (row.get("one_time_year") or "").strip(),
                    "notes": (row.get("notes") or "").strip(),
                    **_month_field(row),
                })
    if not seed or _budget_row_total(seed) == 0:
        return {"success": False, "recovered": 0, "error": "Recovery seed has no nonzero budget values."}
    merged, changed = _merge_budget_seed(current, seed, only_when_zero=not force)
    if changed and persist:
        # One-time copy of the pre-recovery budget rows: a ``pre-recovery`` plan revision that
        # retains the budget table (restore_workspace_pre_recovery_copy puts it back).
        try:
            from .plan_datasets import keep_workspace_pre_recovery_copy  # noqa: PLC0415

            keep_workspace_pre_recovery_copy(r, _plan_spending_rows(r, "budget"))
        except Exception:
            pass
        save_unified_budget(r, merged)
    return {
        "success": True,
        "recovered": changed,
        "current_total_before": round(_budget_row_total(current), 2),
        "seed_total": round(_budget_row_total(seed), 2),
        "current_total_after": round(_budget_row_total(merged), 2),
    }


def load_unified_budget(root=None) -> list[dict]:
    rows = _legacy_budget_to_unified(root)
    # Automatic safety net: if the editable category/group budget has been
    # zeroed but a packaged seed exists, restore the prior nonzero values. This
    # protects local data after an autosave regression without overwriting any
    # current nonzero user edits.
    if _budget_row_total(rows, {"category", "group"}) == 0 and _plan_recovery_seed_rows(root):
        status = recover_spending_budget_from_seed(root, persist=True, force=False)
        if status.get("success") and status.get("recovered"):
            rows = _legacy_budget_to_unified(root)
    return rows


def save_unified_budget(root, rows: list[dict]) -> None:
    out = []
    for row in rows or []:
        kind = (row.get("kind") or "category").strip().lower()
        key = (row.get("key") or row.get("category_id") or "").strip()
        if not (kind and key):
            continue
        if kind not in {"category", "group", "line"}:
            continue
        out_row = {
            "kind": kind,
            "key": key,
            "label": (row.get("label") or "").strip(),
            "annual_budget": "%d" % int(round(_safe_float(str(row.get("annual_budget", ""))))) if _safe_float(str(row.get("annual_budget", ""))) else "",
            "start_year": (str(row.get("start_year") or "").strip()),
            "end_year": (str(row.get("end_year") or "").strip()),
            "one_time_year": (str(row.get("one_time_year") or "").strip()),
            "notes": (row.get("notes") or "").strip(),
            "_mode": (str(row.get("_mode") or "").strip()) if kind == "group" else "",
            "line_section": (str(row.get("line_section") or "").strip()) if kind == "line" else "",
            "line_mode": (str(row.get("line_mode") or "").strip()) if kind == "line" else "",
            # TRUE/FALSE toggle for whether this category's (or group's,
            # covering every category in it at once) actual-to-date spend
            # should skip elapsed-time annualization -- blank means
            # "inherit the built-in default" (see _resolve_no_annualize).
            "no_annualize": (
                "TRUE" if _parse_bool_or_none(row.get("no_annualize")) is True
                else "FALSE" if _parse_bool_or_none(row.get("no_annualize")) is False
                else ""
            ) if kind in {"category", "group"} else "",
            **_month_field(row),
        }
        out.append(out_row)
    _write_plan_spending_rows(root, "budget", _BUDGET_HEADER, out)


def load_budget_by_category(root=None):
    """Compatibility wrapper over unified budget rows.

    Category rows are keyed by category_id. Group rows use legacy key
    grp::<tracking_type>::<group> so existing UI code can continue to read them.
    Line rows are intentionally not included here; load_unified_budget owns them.
    """
    result: dict[str, dict] = {}
    for row in load_unified_budget(root):
        kind = row.get("kind")
        if kind == "category":
            key = row.get("key")
        elif kind == "group":
            key = "grp::" + row.get("key", "")
        else:
            continue
        entry = {"annual_budget": _safe_float(str(row.get("annual_budget", ""))), "notes": row.get("notes", "")}
        if row.get("_mode"):
            entry["_mode"] = row.get("_mode")
        no_annualize_val = _row_no_annualize(row)
        if no_annualize_val is not None:
            entry["no_annualize"] = "TRUE" if no_annualize_val else "FALSE"
        result[key] = entry
    return result


def save_budget_by_category(root, budget):
    flat = taxonomy_flat(root, include_deleted=True)
    existing_rows = load_unified_budget(root)
    existing_lines = [r for r in existing_rows if r.get("kind") == "line"]
    rows: list[dict] = []
    for key, b in (budget or {}).items():
        if not key:
            continue
        if isinstance(b, dict) and b.get("_delete"):
            # Explicit delete marker from the UI. Absence/zero caused by a stale
            # client save is not treated as deletion.
            continue
        if str(key).startswith("grp::"):
            kind = "group"
            out_key = str(key).replace("grp::", "", 1)
            label = out_key.split("::", 1)[-1]
        else:
            kind = "category"
            out_key = str(key)
            label = flat.get(out_key, {}).get("label", out_key)
        # #231: category/group summary rows can carry a start/end year (e.g. a
        # Travel group budget that stops after a certain year) -- previously
        # hardcoded blank here, silently discarding whatever the UI sent on
        # every save.
        row_dict = {"kind": kind, "key": out_key, "label": label, "annual_budget": _safe_float(str((b or {}).get("annual_budget", ""))), "start_year": str((b or {}).get("start_year", "") or ""), "end_year": str((b or {}).get("end_year", "") or ""), "one_time_year": "", "notes": (b or {}).get("notes", "")}
        if (b or {}).get("_mode"):
            row_dict["_mode"] = (b or {}).get("_mode")
        no_annualize_val = _parse_bool_or_none((b or {}).get("no_annualize"))
        if no_annualize_val is not None:
            row_dict["no_annualize"] = "TRUE" if no_annualize_val else "FALSE"
        rows.append(row_dict)
    rows.extend(existing_lines)

    # Guard against the regression where the browser submitted an all-zero
    # budget cache and overwrote a nonzero budget file. Legitimate targeted zero
    # edits still save because this only trips when the whole category/group
    # payload is zero while existing data is materially nonzero.
    incoming_total = _budget_row_total(rows, {"category", "group"})
    existing_total = _budget_row_total(existing_rows, {"category", "group"})
    if incoming_total == 0 and existing_total > 0 and len(rows) >= 3:
        rows = existing_rows
    save_unified_budget(root, rows)


def _plan_view(root) -> dict:
    """The sectioned plan rows of the workspace ``root`` (default: ``_root()``'s rule, so
    ``RETIREMENT_SYSTEM_BASE_DIR`` is honoured; with neither given, the active plan file), read
    without creating anything; ``{}`` when there is no plan file."""
    from .active_plan import peek_plan_data
    if root is None and not os.environ.get("RETIREMENT_SYSTEM_BASE_DIR"):
        return peek_plan_data()
    return peek_plan_data(_root(root))


def _plan_section(root, section: str) -> dict[str, dict[str, str]]:
    """``{subsection: {label: value}}`` of one section of the plan, matched the way the retired CSV
    readers matched it: section, subsection and label compared stripped and case-insensitively
    (the labels come back lower-cased and stripped)."""
    want = section.strip().lower()
    out: dict[str, dict[str, str]] = {}
    for sec, subs in _plan_view(root).items():
        if str(sec).strip().lower() != want:
            continue
        for sub, values in subs.items():
            fields = out.setdefault(str(sub).strip(), {})
            for label, value in values.items():
                fields[str(label).strip().lower()] = value
    return out


def _existing_life_insurance_module_enabled(root) -> bool:
    value = _plan_section(root, "Optional Functions").get("", {}).get("existing_life_insurance")
    return str(value or "").strip().upper() in ("TRUE", "YES", "1")


def _insurance_policy_premium_sum(root, policy_type: str) -> float:
    """#224: sum annual_premium across Insurance In Force policies of the
    given type (e.g. "Auto"), so an Insurance Policy record added on the
    Insurance page becomes the source of truth for that spending category
    once one exists, instead of the two numbers being able to silently
    drift or double-count. Gated behind the "Existing Life Insurance"
    optional module, the same gate every other Insurance In Force row is
    already subject to elsewhere in the app. Reads the plan's rows."""
    if not _existing_life_insurance_module_enabled(root):
        return 0.0
    by_sub = _plan_section(root, "Insurance In Force")
    target = policy_type.strip().lower()
    total = 0.0
    for fields in by_sub.values():
        if str(fields.get("policy_type", "")).strip().lower() != target:
            continue
        total += _safe_float(str(fields.get("annual_premium", "0")))
    return total


def _budget_indexes(root=None):
    categories: dict[str, dict] = {}
    groups: dict[str, dict] = {}
    lines_by_category: dict[str, list[dict]] = {}
    for row in load_unified_budget(root):
        if row.get("kind") == "category":
            categories[row.get("key", "")] = row
        elif row.get("kind") == "group":
            groups[row.get("key", "")] = row
        elif row.get("kind") == "line":
            lines_by_category.setdefault(row.get("key", ""), []).append(row)
    # #224: Auto Insurance Policy (Insurance page) supersedes the separately
    # maintained auto_insurance budget amount once at least one Auto policy
    # with a nonzero premium exists.
    auto_premium = _insurance_policy_premium_sum(root, "Auto")
    if auto_premium > 0 and "auto_insurance" in categories:
        cat = dict(categories["auto_insurance"])
        cat["annual_budget"] = auto_premium
        categories["auto_insurance"] = cat
    return categories, groups, lines_by_category


def _line_amount_for_year(line: dict, year: int | None) -> float:
    amt = _safe_float(str(line.get("annual_budget", "")))
    if amt == 0:
        return 0.0
    one = _safe_int(line.get("one_time_year"), 0)
    if one:
        return amt if (year is None or year == one) else 0.0
    start = _safe_int(line.get("start_year"), 0)
    end = _safe_int(line.get("end_year"), 0)
    if year is None:
        return amt
    if start and year < start:
        return 0.0
    if end and year > end:
        return 0.0
    return amt


def _category_budget_for_year(cid: str, year: int | None, cat_budgets: dict, line_budgets: dict) -> float:
    lines = line_budgets.get(cid) or []
    if lines:
        return sum(_line_amount_for_year(line, year) for line in lines)
    return _safe_float(str((cat_budgets.get(cid) or {}).get("annual_budget", 0)))


def _is_medical_cap_reference(category_id: str, info: dict | None = None) -> bool:
    """True when a row is a healthcare cap/reference, not an expense budget."""
    cid = str(category_id or "").strip().lower()
    label = str((info or {}).get("label") or "").strip().lower()
    group = str((info or {}).get("group") or "").strip().lower()
    return cid in {"annual_oop_max", "annual_oop_estimate_today"} or "oop cap" in label or "out-of-pocket max" in label or group == "medical cap reference"

def _actuals_by_taxonomy(root, year: int):
    flat = taxonomy_flat(root)
    aliases = load_aliases(root)
    txns = load_transactions_extended(root, year)
    # Ticket 287: extrapolate over the period the data covers, not the calendar.
    days_elapsed = _annualization_period_days(txns, year)
    annual_factor = 365.0 / days_elapsed
    actuals: dict[str, dict] = {}
    alias_hits: dict[str, set[str]] = {}
    unmatched: dict[str, dict] = {}
    for txn in txns:
        amount = txn.get("amount", 0)
        if amount == 0:
            continue
        if _shared_ytd_class(txn) == "transfer":
            continue
        cid = _resolve_alias(txn, aliases, flat)
        raw_cat = txn.get("category") or ""
        if cid and cid in flat:
            info = flat[cid]
            tt = info.get("tracking_type")
            # Spending Analysis is comprehensive for Income and expenses,
            # including taxes; only internal transfers (401k/HSA
            # contributions, brokerage buys/sells, credit card payments) are
            # ignored. Income is positive; expenses are shown as positive
            # outflows.
            if tt in _TRANSFER_NAMES:
                continue
            if tt == "Income":
                display_amount = amount if amount > 0 else -abs(amount)
            else:
                if amount > 0:
                    # Refunds/credits against an expense category reduce outflow.
                    display_amount = -abs(amount)
                else:
                    display_amount = abs(amount)
            actuals.setdefault(cid, {"actual": 0.0, "count": 0})
            actuals[cid]["actual"] += display_amount
            actuals[cid]["count"] += 1
            if raw_cat:
                alias_hits.setdefault(cid, set()).add(raw_cat)
        else:
            if raw_cat and amount < 0:
                entry = unmatched.setdefault(raw_cat, {"category": raw_cat, "actual": 0.0, "count": 0})
                entry["actual"] += abs(amount)
                entry["count"] += 1
    return actuals, alias_hits, list(unmatched.values()), days_elapsed, annual_factor


def ytd_spending_hierarchy(root=None, year=None, merchants_per_category: int = 5, through=None):
    """YTD spending as Tracking Type -> Group -> Category -> Merchant -> amount.

    A thin wrapper over :func:`spending_hierarchy_window` for Jan 1 of ``year``
    through ``through`` (a date; default Dec 31), so the YTD view and any other
    window share one set of mapping, sign, refund and "Other merchants" rules.
    ``through`` ignores later transactions, for comparing the same window of a
    prior year; it never reaches past the year.
    """
    if year is None:
        year = _platform_runtime.today().year
    year_end = date(year, 12, 31)
    end = min(through, year_end) if through else year_end
    return spending_hierarchy_window(root, date(year, 1, 1), end, merchants_per_category)


def _iter_window_spend(r, start: date, end: date) -> Iterator[tuple[str, str, str, str, float, dict]]:
    """Every transaction in the inclusive range [``start``, ``end``] that the spending hierarchy
    counts, as ``(tracking_type, group, category, merchant, value, txn)``.

    The one place the date filter, transfer filter, alias resolution, taxonomy lookup, Unmapped
    bucket and sign rule live, so :func:`spending_hierarchy_window` and
    :func:`spending_transactions_window` cannot drift apart. ``value`` is positive for spending and
    negative for refunds. Transactions are loaded for every calendar year the range touches.
    """
    flat = taxonomy_flat(r)
    aliases = load_aliases(r)
    # One calendar year loads just that year; a range touching several loads them all at once.
    for txn in load_transactions_extended(r, start.year if start.year == end.year else None):
        amount = txn.get("amount", 0)
        if amount == 0 or not (start <= txn["date"] <= end) or _shared_ytd_class(txn) == "transfer":
            continue
        merchant = txn.get("merchant") or "(no merchant)"
        cid = _resolve_alias(txn, aliases, flat)
        if cid and cid in flat:
            info = flat[cid]
            tt, grp, cat = info.get("tracking_type"), info.get("group") or "Other", info.get("label") or cid
            if tt in _TRANSFER_NAMES or tt == "Income":
                continue
            value = -abs(amount) if amount > 0 else abs(amount)
        else:
            raw_cat = txn.get("category") or ""
            if not raw_cat or amount >= 0:
                continue
            tt, grp, cat, value = "Unmapped", "Unmapped", raw_cat, abs(amount)
        yield tt, grp, cat, merchant, value, txn


_OTHER_MERCHANTS = "Other merchants"
_REFUNDS_AND_CREDITS = "Refunds & credits"


def _merchant_lines(merchants: dict[str, float], n: int) -> dict[str, str]:
    """Map each merchant of one category (merchant -> net value) to the hierarchy line it appears on.

    The top ``n`` merchants by net spend keep their own line; the rest of the positive ones go to
    "Other merchants"; merchants whose refunds exceed their purchases go to "Refunds & credits".
    Merchants netting to within half a cent of zero are absent. The result's order is the
    ranking (ties keep first-seen order) followed by the net-refund merchants in first-seen order,
    which is the order the hierarchy sums them in.
    """
    ranked = sorted(((m, v) for m, v in merchants.items() if v > 0.005), key=lambda kv: -kv[1])
    top = {m for m, _v in ranked[:n]}
    lines = {m: (m if m in top else _OTHER_MERCHANTS) for m, _v in ranked}
    for m, v in merchants.items():
        if v < -0.005:
            lines[m] = _REFUNDS_AND_CREDITS
    return lines


def _window_category_merchants(r, start: date, end: date) -> dict[str, dict[str, dict[str, dict[str, float]]]]:
    """Tracking Type -> Group -> Category -> Merchant -> net value over the window (unrounded)."""
    tree: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    for tt, grp, cat, merchant, value, _txn in _iter_window_spend(r, start, end):
        merchants = tree.setdefault(tt, {}).setdefault(grp, {}).setdefault(cat, {})
        merchants[merchant] = merchants.get(merchant, 0.0) + value
    return tree


def spending_hierarchy_window(root=None, start=None, end=None, merchants_per_category: int = 5):
    """Spending in the inclusive date range [``start``, ``end``] as
    Tracking Type -> Group -> Category -> Merchant -> amount.

    Uses the same transaction-to-taxonomy mapping and sign rules as the
    Spending Analysis (transfers and Income excluded, refunds net against
    their category). Spend with no taxonomy mapping lands under an
    "Unmapped" tracking type so totals still reconcile. Each category keeps
    its top ``merchants_per_category`` merchants; the rest roll into
    "Other merchants". Tracking types / groups / categories netting to zero
    or less are dropped. Transactions are loaded for every calendar year the
    range touches.
    """
    r = _root(root)
    if start is None or end is None or start > end:
        return {}
    tree = _window_category_merchants(r, start, end)

    out: dict[str, dict] = {}
    for tt, groups in tree.items():
        for grp, cats in groups.items():
            for cat, merchants in cats.items():
                net = sum(merchants.values())
                if abs(net) <= 0.005:
                    continue
                # Ranked merchants come first in ``lines``, then net-refund ones; select by
                # value rather than by line name so a merchant literally called "Other
                # merchants" cannot be counted twice.
                lines = _merchant_lines(merchants, merchants_per_category)
                ranked = [m for m in lines if merchants[m] > 0.005]
                top = ranked[:merchants_per_category]
                kept = {m: round(merchants[m], 2) for m in top}
                rest = sum(merchants[m] for m in ranked[len(top):])
                if rest > 0.005:
                    kept[_OTHER_MERCHANTS] = round(rest, 2)
                # Merchants whose refunds exceed their purchases net against the
                # category as one negative line, so every level still sums to
                # the true net (matching the Spending Analysis total).
                credits = sum(merchants[m] for m in lines if merchants[m] < -0.005)
                if credits < -0.005:
                    kept[_REFUNDS_AND_CREDITS] = round(credits, 2)
                out.setdefault(tt, {}).setdefault(grp, {})[cat] = kept
    return out


def spending_transactions_window(root, start: date, end: date, tracking_type: str, group: str,
                                 category: str, merchant: str, merchants_per_category: int = 5) -> dict:
    """The transactions behind one merchant line of :func:`spending_hierarchy_window` for the same
    window: a merchant, "Other merchants", "Refunds & credits" or "(no merchant)".

    Matching follows the hierarchy exactly: the same iterator, the same top-``merchants_per_category``
    ranking, and the category matched by label within (type, group). Returns
    ``{"transactions": [{"date", "account", "merchant", "amount", "notes"}], "total"}``, newest
    first, where each ``amount`` is the row's signed value (spending positive, refunds negative)
    and ``total`` equals the hierarchy's leaf. A line that is not in the hierarchy (including one in
    a category the hierarchy drops for netting to zero) returns no transactions and a total of 0.0.
    """
    empty = {"transactions": [], "total": 0.0}
    r = _root(root)
    if start is None or end is None or start > end:
        return empty
    rows_by_merchant: dict[str, list[tuple[float, dict]]] = {}
    merchants: dict[str, float] = {}
    for tt, grp, cat, m, value, txn in _iter_window_spend(r, start, end):
        if (tt, grp, cat) != (tracking_type, group, category):
            continue
        merchants[m] = merchants.get(m, 0.0) + value
        rows_by_merchant.setdefault(m, []).append((value, txn))
    if abs(sum(merchants.values())) <= 0.005:
        return empty
    lines = _merchant_lines(merchants, merchants_per_category)
    members = [m for m, line in lines.items() if line == merchant]
    if not members:
        return empty
    # Sum per merchant first, in the hierarchy's order, so the total matches its leaf to the cent.
    total = sum(merchants[m] for m in members)
    if merchant == _OTHER_MERCHANTS and not total > 0.005:
        return empty
    if merchant == _REFUNDS_AND_CREDITS and not total < -0.005:
        return empty
    rows = [(value, txn) for m in members for value, txn in rows_by_merchant[m]]
    rows.sort(key=lambda vt: vt[1]["date"], reverse=True)
    return {
        "transactions": [{
            "date": txn["date"].isoformat(),
            "account": txn.get("account", ""),
            "merchant": txn.get("merchant") or "(no merchant)",
            "amount": round(value, 2),
            "notes": txn.get("notes", ""),
        } for value, txn in rows],
        "total": round(total, 2),
    }


def ytd_core_spending_actual(root=None, year=None):
    """Return YTD actual spending scoped to the projection's core spend base.

    Core scope means the tracking types that feed spend_base: everything except
    Income, Transfer(s), Business, Housing, Wellness, Travel, and Large
    Discretionary. Tax payments and medical cap-reference rows are excluded the
    same way the Spending Analysis excludes them. Unmatched transaction
    categories (spend with no taxonomy mapping) are reported separately so the
    caller can decide whether to count them.

    Returns None when the plan has no active spending taxonomy — callers should
    fall back to their legacy (unscoped) behavior in that case.
    """
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year
    flat = taxonomy_flat(r)
    if not flat:
        return None
    actuals, _hits, unmatched, _days, _factor = _actuals_by_taxonomy(r, year)
    core = 0.0
    for cid, rec in actuals.items():
        info = flat.get(cid) or {}
        tt = info.get("tracking_type")
        if (tt == "Income" or tt in _TRANSFER_NAMES
                or tt in _EXCLUDED_TRACKING_TYPES_FOR_SPEND_BASE
                or tt in _TIME_BOUNDED_TRACKING_TYPES):
            continue
        if _is_medical_cap_reference(cid, info):
            continue
        core += float(rec.get("actual", 0.0))
    unmatched_total = sum(float(u.get("actual", 0.0)) for u in unmatched)
    return {
        "core_actual": round(core, 2),
        "unmatched_spending_actual": round(unmatched_total, 2),
    }


def ytd_actual_by_tracking_type(root=None, year=None):
    """Raw year-to-date actual spending grouped by tracking type.

    Sums taxonomy-mapped transactions (the ytd_transactions table) per tracking type
    as actually spent so far this year — NOT annualized. The current-year floor
    blends this with the budgeted remainder of the year (spent-so-far + budget x
    fraction of year left), which reflects lumpy categories like Travel far
    better than scaling a one-off trip to a full-year run rate. Returns None when
    the plan has no active spending taxonomy so the caller can skip the floor.
    """
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year
    flat = taxonomy_flat(r)
    if not flat:
        return None
    actuals, _hits, _unmatched, _days, _factor = _actuals_by_taxonomy(r, year)
    out: dict[str, float] = {}
    for cid, rec in actuals.items():
        info = flat.get(cid) or {}
        tt = info.get("tracking_type")
        if not tt:
            continue
        out[tt] = out.get(tt, 0.0) + float(rec.get("actual", 0.0))
    return {k: round(v, 2) for k, v in out.items()}


def _source_page_for_tracking_type(tracking_type: str | None) -> str:
    tt = (tracking_type or '').strip()
    if tt == 'Housing':
        return 'Housing'
    if tt == 'Wellness':
        return 'Wellness'
    if tt == 'Travel':
        return 'Travel'
    if tt == 'Large Discretionary':
        return 'Large Discretionary'
    return 'Spending Categories'


def _nonzero_amount(value) -> bool:
    try:
        return abs(float(value or 0)) > 0.004
    except Exception:
        return False

def spending_summary_taxonomy(root=None, year=None):
    """Unified model: Tracking Type -> Group -> Category with actuals, budget, aliases and deleted tray."""
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year
    flat = taxonomy_flat(r)
    all_flat = taxonomy_flat(r, include_deleted=True)
    aliases = load_aliases(r)
    aliases_by_category: dict[str, set[str]] = {}
    for alias in aliases:
        cid = alias.get("category_id")
        match_value = alias.get("match_value")
        if cid and match_value:
            aliases_by_category.setdefault(cid, set()).add(match_value)
    cat_budgets, group_budgets, line_budgets = _budget_indexes(r)
    actuals, alias_hits, unmatched, days_elapsed, annual_factor = _actuals_by_taxonomy(r, year)

    by_tt_group: dict[str, dict[str, list[dict]]] = {}
    for cid, info in flat.items():
        tt = info["tracking_type"]
        if tt in _TRANSFER_NAMES:
            continue
        by_tt_group.setdefault(tt, {}).setdefault(info["group"], []).append(info)

    template_available_by_group: dict[str, int] = {}
    for cid, info in all_flat.items():
        if info.get("origin") == "template" and info.get("status") == "deleted":
            gkey = f"{info.get('tracking_type')}::{info.get('group')}"
            template_available_by_group[gkey] = template_available_by_group.get(gkey, 0) + 1

    # Include aliased categories that are not active taxonomy rows as unmatched rather than duplicating them.
    for u in unmatched:
        u["actual"] = round(u.get("actual", 0.0), 2)
        u["annualized"] = round(u.get("actual", 0.0) * annual_factor, 2)

    output_types = []
    grand_actual = grand_budget = grand_ann_accum = 0.0
    core_budget_base = 0.0
    order = TRACKING_TYPE_ORDER + [tt for tt in sorted(by_tt_group) if tt not in TRACKING_TYPE_ORDER]
    for tt in order:
        groups = by_tt_group.get(tt, {})
        type_actual = type_budget = type_ann = 0.0
        out_groups = []
        for grp in sorted(groups):
            gkey = f"{tt}::{grp}"
            group_row = group_budgets.get(gkey)
            group_mode = "group" if group_row is not None else "category"
            ga = ga_ann = 0.0
            category_sum = 0.0
            out_cats = []
            for info in sorted(groups[grp], key=lambda x: (x.get("label", x["id"]).lower(), x["id"])):
                cid = info["id"]
                ca = float((actuals.get(cid) or {}).get("actual", 0.0))
                is_cap_reference = _is_medical_cap_reference(cid, info)
                cb = 0.0 if (group_mode == "group" or is_cap_reference) else _category_budget_for_year(cid, year, cat_budgets, line_budgets)
                has_line_budget = bool(line_budgets.get(cid) or []) and not is_cap_reference
                projection_seed = 0.0 if is_cap_reference else cb
                if is_cap_reference:
                    ca = 0.0
                # Do not hide any row that has transaction activity, an annual budget,
                # detail/line budget rows, or a projection seed.  Ordinary zero-value
                # template rows remain hidden until explicitly loaded/used.
                if not (_nonzero_amount(ca) or _nonzero_amount(cb) or has_line_budget or _nonzero_amount(projection_seed)):
                    continue
                # Income (Paychecks, Note P&I) and Large Discretionary (Large
                # Gifts, Wedding, Other) are lumpy/one-time by nature -- scaling
                # a single paycheck or gift by days-elapsed wildly overstates
                # the year. Same exclusion set already used for the core
                # spend-base run-rate floor (see _EXCLUDED_TRACKING_TYPES_FOR_SPEND_BASE
                # / _TIME_BOUNDED_TRACKING_TYPES above); ticket 268. A category's
                # or its group's own budget-row "no_annualize" toggle (Budgeting
                # UI) always overrides this default -- see _resolve_no_annualize.
                no_annualize = _resolve_no_annualize(
                    tt=tt, cid=cid, cat_row=cat_budgets.get(cid), group_row=group_row,
                )
                ann = ca if no_annualize else ca * annual_factor
                category_sum += cb
                ga += ca
                ga_ann += ann
                aliases_for_cat = sorted(alias_hits.get(cid, set()) | aliases_by_category.get(cid, set()))
                can_delete = (round(ca, 2) == 0 and round(cb, 2) == 0 and not (line_budgets.get(cid) or []))
                out_cats.append({
                    "id": cid,
                    "label": info.get("label", cid),
                    "actual": round(ca, 2),  # compatibility alias for ytd_actual
                    "ytd_actual": round(ca, 2),
                    "annualized": round(ann, 2),  # compatibility alias for annualized_actual
                    "annualized_actual": round(ann, 2),
                    "budget": round(cb, 2),  # compatibility alias for annual_budget
                    "annual_budget": round(cb, 2),
                    "projection_seed": round(projection_seed, 2),
                    "source_page": _source_page_for_tracking_type(tt),
                    "is_read_only_reference": tt in {"Wellness", "Housing", "Travel"} or is_cap_reference,
                    "is_cap_reference": is_cap_reference,
                    "budget_disabled": group_mode == "group" or is_cap_reference,
                    "line_count": len(line_budgets.get(cid) or []),
                    "count": int((actuals.get(cid) or {}).get("count", 0)),
                    "origin": info.get("origin", "custom"),
                    "status": info.get("status", "active"),
                    "notes": info.get("notes", ""),
                    # Effective (resolved) state of the "don't annualize this
                    # category's actual-to-date" toggle -- own row setting if
                    # explicitly set, else inherited from the group, else the
                    # built-in default. no_annualize_own_setting is None when
                    # this category has no explicit override of its own
                    # (Budgeting UI shows that as "inherited").
                    "no_annualize": no_annualize,
                    "no_annualize_own_setting": _row_no_annualize(cat_budgets.get(cid)),
                    "aliases": aliases_for_cat,
                    "can_delete": can_delete,
                    "delete_disabled_reason": "value must be zero before deleting" if not can_delete else "",
                })
            group_budget = _safe_float(str(group_row.get("annual_budget", 0))) if group_mode == "group" else category_sum
            group_projection_seed = group_budget
            if not out_cats and not (_nonzero_amount(ga) or _nonzero_amount(group_budget) or _nonzero_amount(group_projection_seed)):
                continue
            # Sum of each category's own already-correctly-scaled annualized
            # figure (ga_ann), not a re-scale of the raw group total (ga) --
            # a group can mix lumpy (e.g. Real Estate Taxes) and smooth
            # (e.g. Utilities) categories, and re-scaling the blended raw sum
            # would wrongly apply the day-based factor to the lumpy portion
            # too.
            grp_ann = ga_ann
            out_groups.append({
                "group": grp,
                "actual": round(ga, 2),  # compatibility alias for ytd_actual
                "ytd_actual": round(ga, 2),
                "annualized": round(grp_ann, 2),  # compatibility alias for annualized_actual
                "annualized_actual": round(grp_ann, 2),
                "budget": round(group_budget, 2),  # compatibility alias for annual_budget
                "annual_budget": round(group_budget, 2),
                "projection_seed": round(group_projection_seed, 2),
                "source_page": _source_page_for_tracking_type(tt),
                "is_read_only_reference": tt in {"Wellness", "Housing", "Travel"},
                "budget_mode": group_mode,
                "template_available_count": template_available_by_group.get(gkey, 0),
                "can_delete_group": False,
                # This group's own "don't annualize" override, if explicitly
                # set (None otherwise) -- setting it here covers every
                # category in the group at once ("maybe all budgeted at
                # group level vs. detail"), unless a category has its own
                # override too (which wins for that category specifically).
                "no_annualize_own_setting": _row_no_annualize(group_row),
                "categories": out_cats,
            })
            type_actual += ga
            type_budget += group_budget
            type_ann += grp_ann
        if out_groups:
            # Sum of each group's own already-correctly-scaled figure
            # (type_ann), not a re-scale of the raw type total -- same
            # reasoning as grp_ann above, since e.g. "Housing" mixes Real
            # Estate Taxes (lumpy) with Mortgage/Utilities (smooth) groups.
            tt_ann = type_ann
            output_types.append({
                "tracking_type": tt,
                "actual": round(type_actual, 2),  # compatibility alias for ytd_actual
                "ytd_actual": round(type_actual, 2),
                "annualized": round(tt_ann, 2),  # compatibility alias for annualized_actual
                "annualized_actual": round(tt_ann, 2),
                "budget": round(type_budget, 2),  # compatibility alias for annual_budget
                "annual_budget": round(type_budget, 2),
                "projection_seed": round(type_budget, 2),
                "source_page": _source_page_for_tracking_type(tt),
                "is_read_only_reference": tt in {"Wellness", "Housing", "Travel"},
                "groups": out_groups,
                "read_only_budget": tt in {"Wellness", "Housing"},
            })
        if tt != "Income" and tt not in _TRANSFER_NAMES:
            grand_actual += type_actual
            grand_budget += type_budget
            # Sum of each tracking type's own already-correctly-scaled figure
            # (type_ann), not a re-scale of the raw type total -- same
            # reasoning as tt_ann/grp_ann above (ticket 268's Large
            # Discretionary exclusion, plus Real Estate Taxes).
            grand_ann_accum += type_ann
        if tt not in _EXCLUDED_TRACKING_TYPES_FOR_SPEND_BASE and tt not in _TIME_BOUNDED_TRACKING_TYPES:
            # Core spend base never includes Travel/Large Discretionary at any
            # level (mirrors spending_budget_resolver): those dollars project as
            # extras/lumps, not core spending.
            for grp_out in out_groups:
                core_budget_base += grp_out.get("budget", 0.0)

    deleted_tray = []
    for cid, info in all_flat.items():
        if info.get("status") == "deleted":
            deleted_tray.append({"id": cid, "label": info.get("label", cid), "tracking_type": info.get("tracking_type"), "group": info.get("group"), "origin": info.get("origin", "custom"), "notes": info.get("notes", "")})

    return {
        "success": True,
        "year": year,
        "days_elapsed": days_elapsed,
        "annualization_factor": round(annual_factor, 4),
        "tracking_types": output_types,
        "grand_actual": round(grand_actual, 2),  # compatibility alias for expense_ytd_actual
        "grand_ytd_actual": round(grand_actual, 2),
        "grand_annualized": round(grand_ann_accum, 2),
        "grand_annualized_actual": round(grand_ann_accum, 2),
        "grand_budget": round(grand_budget, 2),
        "grand_annual_budget": round(grand_budget, 2),
        "grand_projection_seed": round(grand_budget, 2),
        "budget_derived_core_spend_base": round(core_budget_base, 2),
        "income_actual": round(sum(t.get("actual", 0.0) for t in output_types if t.get("tracking_type") == "Income"), 2),
        "income_annualized": round(sum(t.get("annualized", 0.0) for t in output_types if t.get("tracking_type") == "Income"), 2),
        # Bug fix: these previously excluded only "Income", so Income Taxes
        # (tracking_type "Transfer") leaked into the "This Year Expenses" /
        # "Annualized Expenses" KPI tiles while grand_budget above
        # excluded them -- contradicting the UI's own "all figures exclude
        # income taxes and transfers" disclaimer (spending_dashboard.js) and
        # making "Annualized vs. Annual Budget" a scope mismatch.
        # Now excludes Income + Transfer, matching grand_actual/grand_budget.
        "expense_actual": round(sum(t.get("actual", 0.0) for t in output_types if t.get("tracking_type") != "Income" and t.get("tracking_type") not in _TRANSFER_NAMES), 2),
        "expense_annualized": round(sum(t.get("annualized", 0.0) for t in output_types if t.get("tracking_type") != "Income" and t.get("tracking_type") not in _TRANSFER_NAMES), 2),
        # All-in companion totals (incl. all taxes): same scope as
        # expense_actual/expense_annualized used to have before the fix
        # above -- everything except Income, i.e. Income Taxes stay in.
        # Surfaced as a separate figure rather than folding taxes back into
        # the exclusive totals, so Actual vs. Budget stays apples-to-apples.
        "expense_actual_all_in": round(sum(t.get("actual", 0.0) for t in output_types if t.get("tracking_type") != "Income"), 2),
        "expense_annualized_all_in": round(sum(t.get("annualized", 0.0) for t in output_types if t.get("tracking_type") != "Income"), 2),
        "grand_budget_all_in": round(sum(t.get("budget", 0.0) for t in output_types if t.get("tracking_type") != "Income"), 2),
        "unmatched_categories": sorted(unmatched, key=lambda x: -x.get("actual", 0.0)),
        "deleted_tray": sorted(deleted_tray, key=lambda x: (x.get("tracking_type") or "", x.get("group") or "", x.get("label") or "")),
        "aliases": aliases,
    }


def spending_model(root=None, year=None):
    """API-ready merged model payload."""
    summary = spending_summary_taxonomy(root, year)
    return {
        "success": True,
        "model_version": "unified_spending_taxonomy_budget_cashflow_v1",
        "year": summary.get("year"),
        "tracking_types": summary.get("tracking_types", []),
        "deleted_tray": summary.get("deleted_tray", []),
        "unmatched_transaction_categories": summary.get("unmatched_categories", []),
        "aliases": summary.get("aliases", []),
        "totals": {
            "actual": summary.get("grand_actual", 0.0),
            "ytd_actual": summary.get("grand_ytd_actual", summary.get("grand_actual", 0.0)),
            "annualized": summary.get("grand_annualized", 0.0),
            "annualized_actual": summary.get("grand_annualized_actual", summary.get("grand_annualized", 0.0)),
            "budget": summary.get("grand_budget", 0.0),
            "annual_budget": summary.get("grand_annual_budget", summary.get("grand_budget", 0.0)),
            "projection_seed": summary.get("grand_projection_seed", summary.get("grand_budget", 0.0)),
            "budget_derived_core_spend_base": summary.get("budget_derived_core_spend_base", 0.0),
            "income_actual": summary.get("income_actual", 0.0),
            "income_annualized": summary.get("income_annualized", 0.0),
            "expense_actual": summary.get("expense_actual", 0.0),
            "expense_annualized": summary.get("expense_annualized", 0.0),
        },
        "decisions": {
            "spend_base_includes": "Projection spend base excludes Income, Transfer, Business, Housing, Wellness, Taxes, Travel, and Large Discretionary at every level; Monthly Trajectory separately includes all non-transfer spending actuals, including taxes.",
            "business": "included_in_model_not_spend_base",
            "income": "out_of_spending_model_for_now",
            "group_mode": "group_budget_disables_category_and_line_detail",
        },
    }


def monthly_series(root: Path | None = None, year: int | None = None, total_budget: float = 0) -> list[dict]:
    """Monthly all-spending actual vs budget, excluding transfers.

    This table is a cash-flow trajectory, not the core-spend-base resolver.
    Therefore it includes Housing, Wellness/healthcare, Travel, Large
    Discretionary, and Business outflows when they appear in transactions.
    Income and internal transfers stay excluded; income taxes are included
    like any other expense.
    """
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year
    flat = taxonomy_flat(r)
    aliases = load_aliases(r)
    txns = load_transactions_extended(r, year)
    monthly_spend = [0.0] * 12
    for txn in txns:
        amount = float(txn.get("amount", 0) or 0)
        if amount >= 0:
            continue
        if _shared_ytd_class(txn) == "transfer":
            continue
        cid = _resolve_alias(txn, aliases, flat)
        info = flat.get(cid, {}) if cid else {}
        tt = info.get("tracking_type")
        if tt == "Income" or tt in _TRANSFER_NAMES or _is_medical_cap_reference(cid or "", info):
            continue
        monthly_spend[txn["date"].month - 1] += abs(amount)
    monthly_budget = total_budget / 12 if total_budget > 0 else 0
    labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    series = []
    cum_actual = cum_budget = 0.0
    today = _platform_runtime.today()
    for i in range(12):
        if date(year, i + 1, 1) > today and i > 0:
            break
        cum_actual += monthly_spend[i]
        cum_budget += monthly_budget
        series.append({"month": i + 1, "label": labels[i], "actual": round(monthly_spend[i], 2), "cumulative_actual": round(cum_actual, 2), "budget": round(monthly_budget, 2), "cumulative_budget": round(cum_budget, 2)})
    return series


def spending_dashboard(root: Path | None = None, year: int | None = None, core_spending: float = 0) -> dict:
    """Dashboard payload backed by the unified taxonomy summary."""
    r = _root(root)
    if year is None:
        year = _platform_runtime.today().year
    summary = spending_summary_taxonomy(r, year)
    groups = []
    business = None
    for tt in summary.get("tracking_types", []):
        if tt.get("tracking_type") == "Business":
            business = {"actual": tt.get("actual", 0), "annualized": tt.get("annualized", 0), "categories": [c for g in tt.get("groups", []) for c in g.get("categories", [])]}
        if tt.get("tracking_type") in _TRANSFER_NAMES:
            continue
        for g in tt.get("groups", []):
            budget_amt = g.get("budget", 0.0)
            variance = g.get("annualized", 0.0) - budget_amt if budget_amt else 0.0
            vpct = (variance / budget_amt * 100) if budget_amt else 0.0
            groups.append({
                "group": g.get("group"),
                "tracking_type": tt.get("tracking_type"),
                "actual": g.get("ytd_actual", g.get("actual", 0.0)),
                "ytd_actual": g.get("ytd_actual", g.get("actual", 0.0)),
                "annualized": g.get("annualized_actual", g.get("annualized", 0.0)),
                "annualized_actual": g.get("annualized_actual", g.get("annualized", 0.0)),
                "budget_pct": 0,
                "budget_amount": budget_amt,
                "annual_budget": g.get("annual_budget", budget_amt),
                "projection_seed": g.get("projection_seed", budget_amt),
                "source_page": g.get("source_page") or _source_page_for_tracking_type(tt.get("tracking_type")),
                "variance": round(variance, 2),
                "variance_pct": round(vpct, 1),
                "status": "over_budget" if vpct > 15 else "watch" if vpct > 5 else "on_track",
                "categories": g.get("categories", []),
            })
    groups.sort(key=lambda g: -g.get("variance", 0.0))
    model_spend = summary.get("budget_derived_core_spend_base") or core_spending
    return {
        "success": True,
        "enabled": bool(groups),
        "year": year,
        "days_elapsed": summary.get("days_elapsed", 0),
        "annualization_factor": summary.get("annualization_factor", 0),
        "model_core_spending": round(model_spend, 2),
        "actuals_total": summary.get("expense_actual", summary.get("grand_actual", 0.0)),
        "annualized_total": summary.get("expense_annualized", summary.get("grand_annualized", 0.0)),
        "income_total": summary.get("income_actual", 0.0),
        "income_annualized_total": summary.get("income_annualized", 0.0),
        "budget_total": summary.get("grand_budget", 0.0),
        "annual_budget_total": summary.get("grand_annual_budget", summary.get("grand_budget", 0.0)),
        "projection_seed_total": summary.get("grand_projection_seed", summary.get("grand_budget", 0.0)),
        "forecast_total": summary.get("expense_annualized", summary.get("grand_annualized", 0.0)),
        # All-in companion figures (incl. all taxes, e.g. Income Taxes) --
        # kept separate from the tax-exclusive totals above so Actual vs.
        # Budget stays apples-to-apples; use these to show the household's
        # full out-the-door spend including taxes.
        "actuals_total_all_in": summary.get("expense_actual_all_in", 0.0),
        "annualized_total_all_in": summary.get("expense_annualized_all_in", 0.0),
        "annual_budget_total_all_in": summary.get("grand_budget_all_in", 0.0),
        "variance_from_model": round(summary.get("grand_annualized", 0.0) - model_spend, 2) if model_spend else 0,
        "variance_pct": round((summary.get("grand_annualized", 0.0) - model_spend) / model_spend * 100, 1) if model_spend else 0,
        "groups": groups,
        "business": business,
        "monthly_series": monthly_series(r, year, summary.get("grand_annual_budget", summary.get("grand_budget", model_spend))),
        "model_managed": {},
        "unmapped_categories": [u.get("category") for u in summary.get("unmatched_categories", [])],
        "taxonomy_summary": summary,
    }

# Corrected alias loader placed last so it overrides the initial unified definition
# and can seed from previous-format files without recursive adapter calls.
def load_aliases(root=None):
    """Load unified aliases (the plan's ``spending_aliases`` table). When the plan has none, the
    previous-format rules and category-map tables seed them."""
    r = _root(root)
    rows = _plan_spending_rows(r, "aliases")
    aliases: list[dict] = []
    if rows:
        for row in rows:
            mv = (row.get("match_value") or "").strip()
            cid = (row.get("category_id") or "").strip()
            if not (mv and cid):
                continue
            aliases.append({
                "match_value": mv,
                "match_field": (row.get("match_field") or "category").strip().lower() or "category",
                "exact": _csv_bool(row.get("exact"), True),
                "priority": _safe_int(row.get("priority"), 50),
                "category_id": cid,
                "source": (row.get("source") or "user").strip().lower() or "user",
            })
    else:
        # Previous-format rules: keyword/category_id/match_field/exact/priority
        for row in _plan_spending_rows(r, "rules"):
            mv = (row.get("keyword") or "").strip()
            cid = (row.get("category_id") or "").strip()
            if not (mv and cid):
                continue
            aliases.append({"match_value": mv, "match_field": (row.get("match_field") or "category").strip() or "category", "exact": _csv_bool(row.get("exact"), True), "priority": _safe_int(row.get("priority"), 50), "category_id": cid, "source": "seed"})
        # Previous-format category maps supply exact bank-category aliases when the label can be matched to taxonomy.
        flat = taxonomy_flat(r, include_deleted=True)
        label_to_id = {str(v.get("label", "")).strip().lower(): cid for cid, v in flat.items()}
        label_to_id.update({cid.lower(): cid for cid in flat})
        for row in _plan_spending_rows(r, "category_map"):
            raw = (row.get("category") or "").strip()
            if not raw:
                continue
            cid = label_to_id.get(raw.lower()) or label_to_id.get(slugify_category(raw).lower())
            if cid:
                aliases.append({"match_value": raw, "match_field": "category", "exact": True, "priority": 40, "category_id": cid, "source": "seed"})
    aliases = [a for a in aliases if a.get("match_value") and a.get("category_id")]
    dedup = {}
    for a in aliases:
        key = (str(a.get("match_value", "")).lower(), str(a.get("match_field", "category")).lower(), bool(a.get("exact")))
        old = dedup.get(key)
        if old is None or _safe_int(a.get("priority"), 50) > _safe_int(old.get("priority"), 50):
            dedup[key] = a
    aliases = list(dedup.values())
    aliases.sort(key=lambda a: (-_safe_int(a.get("priority"), 50), str(a.get("match_value", "")).lower(), str(a.get("category_id", ""))))
    return aliases


def load_mapping_rules(root=None):
    """Compatibility: expose unified aliases with legacy keyword keys."""
    return [{
        "keyword": a.get("match_value", ""),
        "match_value": a.get("match_value", ""),
        "category_id": a.get("category_id", ""),
        "match_field": a.get("match_field", "category"),
        "exact": bool(a.get("exact")),
        "priority": _safe_int(a.get("priority"), 50),
        "source": a.get("source", "user"),
    } for a in load_aliases(root)]

# Compatibility category-map facade over aliases.  The UI still has a compact
# bank-category table; saving it now writes aliases instead of creating a second
# source of truth for group/tracking.
def load_category_map(root: Path | None = None) -> dict[str, dict]:
    r = _root(root)
    flat = taxonomy_flat(r, include_deleted=False)
    rows: dict[str, dict] = {}
    legacy_tracking = {v: k for k, v in _LEGACY_TRACKING_MAP.items()}
    for alias in load_aliases(r):
        if alias.get("match_field") != "category" or not alias.get("exact"):
            continue
        cid = alias.get("category_id")
        info = flat.get(cid or "")
        if not info:
            continue
        tt = info.get("tracking_type", "Core Expenses")
        tracking = legacy_tracking.get(tt, tt.lower().replace(" ", "_"))
        cat = alias.get("match_value") or ""
        rows[cat.lower()] = {"category": cat, "group": info.get("group", "Other"), "supergroup": "Expenses", "tracking": tracking, "category_id": cid}
    return rows


def save_category_map(root: Path | None, rows: list[dict]) -> None:
    r = _root(root)
    flat = taxonomy_flat(r, include_deleted=False)
    label_index = {str(info.get("label", "")).lower(): cid for cid, info in flat.items()}
    label_index.update({cid.lower(): cid for cid in flat})
    aliases = load_aliases(r)
    # Drop existing exact category aliases for rows being replaced; keep merchant/power rules.
    replacing = {str(row.get("category", "")).strip().lower() for row in rows or [] if str(row.get("category", "")).strip()}
    aliases = [a for a in aliases if not (a.get("match_field") == "category" and a.get("exact") and str(a.get("match_value", "")).lower() in replacing)]
    for row in rows or []:
        raw = str(row.get("category") or "").strip()
        if not raw:
            continue
        group = str(row.get("group") or "Other").strip()
        tracking = _normalize_tracking_type(row.get("tracking") or "core")
        cid = label_index.get(raw.lower()) or label_index.get(slugify_category(raw).lower())
        if not cid:
            cid = _unique_category_id(r, raw)
            save_taxonomy_category(r, tracking, group, cid, raw, "Promoted from category-map UI", origin="transaction")
            flat = taxonomy_flat(r, include_deleted=False)
            label_index = {str(info.get("label", "")).lower(): k for k, info in flat.items()}
            label_index.update({k.lower(): k for k in flat})
        aliases.append({"match_value": raw, "match_field": "category", "exact": True, "priority": 50, "category_id": cid, "source": "user"})
    save_aliases(r, aliases)
