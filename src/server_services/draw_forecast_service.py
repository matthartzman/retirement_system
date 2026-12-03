"""Portfolio Draw Forecast service (design sections 8.3, 13).

Loads the inputs, calls the pure ``draw_forecast.build_draw_forecast`` and returns the route payload. It is
read-only: it never runs the engine, never writes the plan and never creates a plan file. The engine decides the
amounts; this only reads the newest saved result snapshot.

Every plan read goes through ``active_plan_data()`` and the store layer. The switch is read with
``feature_enabled()``, never from ``c['opt']``.
"""
from __future__ import annotations

from typing import Any, Mapping

WINDOW_RANGE = (6, 36)
COVER_RANGE = (1, 12)
DEFAULT_WINDOW = 24
DEFAULT_COVER = 3
SETTINGS_SECTION = ("Withdrawal Policy", "Draw Forecast")
BUILD_FIRST = "Build the plan to see the draw forecast."

_TYPE = {"pre_tax": "pretax", "roth": "roth", "hsa": "hsa", "taxable": "taxable"}
# security_master.csv has broad asset classes; the target allocation uses granular ones (the same map the
# engine's capital-market step uses in src/parsing/client_sections.py).
_BROAD_TO_TARGET = {
    "US EQUITY": "US Large Cap", "INTERNATIONAL EQUITY": "International", "INTERNATIONAL": "International",
    "EMERGING MARKETS": "Emerging Markets", "COMMODITIES": "Commodities", "BONDS": "Bonds",
    "SHORT-TERM BONDS": "Short-Term Bonds", "TIPS": "TIPS", "MUNICIPAL BONDS": "Municipal Bonds",
    "MANAGED FUTURES": "Managed Futures", "PRIVATE CREDIT": "Private Credit", "REITS": "REITs", "CASH": "Cash",
}


class RangeError(ValueError):
    """A query value is outside its allowed range."""


def check_range(name: str, raw: Any, lo: int, hi: int, default: int) -> int:
    """``raw`` as an integer in ``lo..hi``; ``None`` or blank gives ``default``; anything else raises ``RangeError``."""
    if raw is None or str(raw).strip() == "":
        return default
    try:
        value = int(str(raw).strip())
    except ValueError:
        raise RangeError(f"{name} must be a whole number from {lo} to {hi}.") from None
    if not lo <= value <= hi:
        raise RangeError(f"{name} must be from {lo} to {hi}.")
    return value


def stored_settings(data: Mapping[str, Any]) -> dict[str, int]:
    """The plan's saved window and cover months (defaults when absent or out of range)."""
    from ..data_io import _v
    sec, sub = SETTINGS_SECTION
    out = {}
    for key, (lo, hi), default in (("window_months", WINDOW_RANGE, DEFAULT_WINDOW),
                                   ("cover_months", COVER_RANGE, DEFAULT_COVER)):
        try:
            out[key] = check_range(key, _v(data, sec, sub, f"draw_forecast_{key}", ""), lo, hi, default)
        except RangeError:
            out[key] = default
    return out


def switch_off_payload() -> dict[str, Any]:
    from ..module_catalog import CATALOG
    entry = CATALOG["draw_forecast"]
    label = entry.gate_enable_label or entry.name
    return {"success": True, "enabled": False, "module": "draw_forecast",
            "enable_path": f"Plan Features, then turn on {label}",
            "message": "Draw Forecast is turned off for this plan."}


def not_built_payload(enabled: bool = True) -> dict[str, Any]:
    return {"success": True, "enabled": enabled, "schema": "draw_forecast_v1",
            "readiness": {"ready": False, "degraded": [],
                          "missing": [{"key": "build", "message": BUILD_FIRST}]},
            "months": [], "years": [], "notices": [], "limitations": []}


def lot_sale_events(event_log: Any) -> list[dict[str, Any]]:
    """The ``EvLotSale`` records of a snapshot's event log, as plain dicts.

    A snapshot built without lot recording has none: that is the documented readiness state, not an error.
    A record is recognised by its fields, so the shape the engine writes may carry them at the top level or
    under ``payload`` or ``event``.
    """
    need = {"year", "acct", "symbol", "purchase_date", "amount", "gain"}
    out = []
    for e in event_log or []:
        if not isinstance(e, Mapping):
            continue
        for cand in (e, e.get("payload"), e.get("event")):
            if isinstance(cand, Mapping) and need <= set(cand):
                out.append({k: cand.get(k) for k in
                            ("year", "acct", "symbol", "purchase_date", "amount", "basis", "gain", "long_term",
                             "reason")})
                break
    return out


def _target_fractions(rows: list[Mapping[str, Any]]) -> dict[str, float]:
    from ..allocation_policy import canonical_asset_class
    out: dict[str, float] = {}
    for r in rows:
        raw = str(r.get("target_pct") or "").strip()
        if not raw:
            continue
        try:
            v = float(raw[:-1]) / 100.0 if raw.endswith("%") else float(raw.replace(",", ""))
        except ValueError:
            continue
        cls = canonical_asset_class(r.get("asset_class"))
        if cls and v > 0:
            out[cls] = out.get(cls, 0.0) + v
    if out and sum(out.values()) > 1.5:  # entered as whole percents
        out = {k: v / 100.0 for k, v in out.items()}
    return out


def _holdings(c: Mapping[str, Any]) -> tuple[dict[str, dict[str, Any]], float | None]:
    """``({acct: {name, type, member, classes, lot_coverage}}, cash balance or None)`` from the parsed plan."""
    from ..allocation_policy import canonical_asset_class
    from ..portfolio_analytics import read_security_master
    master = read_security_master()
    engine = c.get("lot_engine")
    prices = dict(getattr(engine, "prices", {}) or {})
    coverage = float(getattr(engine, "coverage", 1.0) or 0.0)
    lots = c.get("lots_by_account") or {}
    holdings: dict[str, dict[str, Any]] = {}
    for acct in c.get("account_registry") or []:
        kind = _TYPE.get(acct.get("tax"))
        if kind is None:
            continue
        classes: dict[str, dict[str, float]] = {}
        for sym, lot_list in (lots.get(acct["id"]) or {}).items():
            dollars = sum(float(l.qty) * float(prices.get(sym, 0.0)) for l in lot_list)
            if dollars <= 0:
                continue
            broad = str((master.get(str(sym).upper()) or {}).get("asset_class") or
                        ("CASH" if str(sym).upper().startswith("CASH") else "")).upper()
            cls = canonical_asset_class(_BROAD_TO_TARGET.get(broad, broad.title() or "Other"))
            classes.setdefault(cls, {})[sym] = round(classes.get(cls, {}).get(sym, 0.0) + dollars, 2)
        holdings[acct["id"]] = {
            "name": acct.get("label") or acct["id"], "type": kind,
            "member": f"member_{int(acct.get('owner_idx', 0)) + 1}", "classes": classes,
            "lot_coverage": coverage,
        }
    cash_ids = [a for a in (c.get("cash_ids") or []) if a in lots]
    balance = None
    if cash_ids:
        balance = round(sum(float(l.qty) * float(prices.get(sym, 1.0))
                            for a in cash_ids for sym, ll in lots[a].items() for l in ll), 2)
    return holdings, balance


def _members(c: Mapping[str, Any]) -> dict[str, str]:
    """``{member_1: 'YYYY-MM-DD'}``. The plan stores a birth year and month; the day is taken as the 1st."""
    out = {}
    for i, m in enumerate(c.get("members") or []):
        if m.get("dob_yr") and m.get("dob_month"):
            out[f"member_{i + 1}"] = f"{int(m['dob_yr']):04d}-{int(m['dob_month']):02d}-01"
    return out


def _reserve_floor(c: Mapping[str, Any], year: int) -> tuple[float, str | None]:
    """The reserve floor in dollars and its bucket (Phase 0, design section 5.1 item 5): years of spending held in
    the bucket the Liquidity Buffer row names. Zero when no row covers ``year``."""
    from ..engine_kernels import liquidity_buffer_for_year
    years, bucket = liquidity_buffer_for_year(c, year)
    return round(max(0.0, float(years)) * max(0.0, float(c.get("spend_base") or 0.0)), 2), bucket


def _ytd_withdrawn(year: int) -> dict[str, float] | None:
    """Withdrawn so far this year per account from the cash ledger, or ``None`` when no ledger exists."""
    from .. import active_plan, cash_view
    try:
        with active_plan.workspace_store(active_plan.active_plan_path().parent) as store:
            accounts = cash_view._accounts(store)
            if not accounts:
                return None
            ledgers = cash_view._ledgers(store, accounts)
    except (LookupError, OSError):
        return None
    return {a: cash_view.withdrawals_by_status(list(led), year)["external_withdrawal"] for a, led in ledgers.items()}


def _with_live_prices(c: Mapping[str, Any], events: list[dict[str, Any]], price_lookup: Any) -> dict[str, Any]:
    """A copy of ``c`` whose lot engine prices come from ``price_lookup(symbols)`` where it knows a symbol.

    The Financial Insights card passes its live quotes here so the share estimates agree with its Current Snapshot.
    A symbol the lookup does not know keeps the plan's own price, and a lookup that fails changes nothing.
    """
    import copy
    engine = c.get("lot_engine")
    out = dict(c)
    if engine is None:
        return out
    prices = dict(getattr(engine, "prices", {}) or {})
    symbols = set(prices) | {str(e["symbol"]) for e in events if e.get("symbol")}
    try:
        live = price_lookup(symbols) or {}
    except Exception:  # noqa: BLE001 - quotes are a refinement; the plan's prices still give a forecast
        return out
    prices.update({s: float(p) for s, p in live.items() if p and float(p) > 0})
    engine = copy.copy(engine)
    engine.prices = prices
    out["lot_engine"] = engine
    return out


def build_payload(window_months: int | None = None, cover_months: int | None = None,
                  price_lookup: Any = None) -> dict[str, Any]:
    """The ``GET /api/draw-forecast`` payload. ``window_months`` and ``cover_months`` override the saved settings.
    ``price_lookup`` (``symbols -> {symbol: price}``) replaces the plan's prices with live ones; the route passes none."""
    from .. import draw_forecast, local_store
    from ..active_plan import active_plan_data
    from ..module_catalog import feature_enabled
    from ..platform_runtime import today
    from ..report_compute import prepare_config_from_sectioned_data
    from ..workspace_context import active_plan_id

    data = active_plan_data()
    c = prepare_config_from_sectioned_data(data, "", optimize_roth=False, skip_live_pricing=True)
    if not feature_enabled(c, "draw_forecast"):
        return switch_off_payload()
    snap = local_store.latest_result_snapshot(plan_id=active_plan_id(), include_event_log=True)
    rows = ((snap or {}).get("result") or {}).get("projection_rows") or []
    if not snap or not rows:
        return not_built_payload()

    events = lot_sale_events(snap.get("event_log"))
    if price_lookup is not None:
        c = _with_live_prices(c, events, price_lookup)
    saved = stored_settings(data)
    window = window_months if window_months is not None else saved["window_months"]
    cover = cover_months if cover_months is not None else saved["cover_months"]
    now = today()
    as_of = now.isoformat()
    holdings, cash_balance = _holdings(c)
    from ..active_plan import active_dataset_rows
    targets = _target_fractions(active_dataset_rows("target_allocation"))
    floor, bucket = _reserve_floor(c, now.year)
    features = {"account_import": feature_enabled(c, "account_import"),
                "qcd_giving": feature_enabled(c, "qcd_giving")}
    ytd = _ytd_withdrawn(now.year) if features["account_import"] else None
    settings = {"window_months": window, "cover_months": cover, "floor": floor, "floor_bucket":
                "cash" if bucket == "cash" else bucket, "snapshot_created_at": snap.get("created_at")}
    result = draw_forecast.build_draw_forecast(
        rows, events, holdings, targets,
        {"balance": cash_balance} if cash_balance is not None else None, ytd, _members(c), features, settings,
        as_of, prices=dict(getattr(c.get("lot_engine"), "prices", {}) or {}))
    return {"success": True, "enabled": True, **result}
