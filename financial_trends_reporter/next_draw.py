"""The Current Snapshot's "Next planned draw" card (Draw Forecast design section 14).

Reads the Planner's newest saved build through the Phase 4 service (``draw_forecast_service.build_payload``, no HTTP
call to the Planner), prices the share estimate at the snapshot's live quotes and returns the next two draws.
Nothing is returned (the card stays hidden) when Draw Forecast is off, the forecast is not ready, or this app is
not looking at the Planner's active plan. This adds data to ``/api/live-snapshot``; it adds no route.
"""
from __future__ import annotations

import calendar
import logging
from datetime import date
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping

# Where the Planner shows the forecast. A link only: the two apps stay separate processes.
PLANNER_PAGE = "/#draw_forecast"
NOT_ADVICE = "A planning estimate from your saved plan, not advice. Check the lots and prices before you sell."
STALE_AFTER = "numbers may be stale"


def _money(value: float) -> str:
    return f"${round(float(value)):,}"


def _month_label(month: str) -> str:
    year, mm = int(month[:4]), int(month[5:7])
    return f"{calendar.month_name[mm]} {year}"


def _built_on(created_at: Any) -> date | None:
    try:
        return date.fromisoformat(str(created_at)[:10])
    except ValueError:
        return None


def _sell_text(assets: list[Mapping[str, Any]], prices: Mapping[str, float]) -> str:
    """"Sell VTI (2019 lot), about 210 shares." for the largest piece, plus "and N more" for the rest."""
    parts = []
    for a in sorted(assets, key=lambda x: -float(x.get("amount") or 0))[:2]:
        sym = a.get("symbol")
        if not sym:
            parts.append(str(a.get("asset_class") or "investments"))
            continue
        text = str(sym)
        year = str(a.get("purchase_date") or "")[:4]
        if year.isdigit():
            text += f" ({year} lot)"
        shares = a.get("est_shares")
        price = prices.get(str(sym))
        if shares is None and price and float(a.get("amount") or 0) > 0:
            shares = round(float(a["amount"]) / float(price), 2)
        if shares:
            text += f", about {float(shares):,.0f} shares" if float(shares) >= 10 else f", about {float(shares):,.1f} shares"
        parts.append(text)
    if not parts:
        return ""
    more = len(assets) - len(parts)
    return "Sell " + "; ".join(parts) + (f"; and {more} more" if more > 0 else "") + "."


def _uncovered_text(months: list[Mapping[str, Any]]) -> str | None:
    """The months whose cash need the plan has no draw left for: the first one, and the total when there are more."""
    short = [(m["month"], sum(float(u.get("amount") or 0) for u in m.get("unfunded") or [])) for m in months]
    short = [(month, amount) for month, amount in short if amount > 0]
    if not short:
        return None
    text = f"Not covered: {_month_label(short[0][0])}, {_money(short[0][1])}, with no planned draw left that year."
    if len(short) > 1:
        text += f" {len(short)} months are short, {_money(sum(a for _, a in short))} in all."
    return text


def card(payload: Mapping[str, Any], today: date, prices: Mapping[str, float] | None = None,
         link: bool = True) -> dict[str, Any] | None:
    """The card for a ``/api/draw-forecast`` style payload, or ``None`` when it must stay hidden."""
    if not payload or payload.get("enabled") is False or not (payload.get("readiness") or {}).get("ready"):
        return None
    prices = prices or {}
    draws = []
    for m in payload.get("months") or []:
        for d in m.get("draws") or []:
            amount = float(d.get("amount") or 0)
            if amount <= 0:
                continue
            sell = _sell_text(list(d.get("assets") or []), prices)
            draws.append({"month": m["month"], "month_label": _month_label(m["month"]), "account": d.get("account"),
                          "amount": round(amount, 2), "sell": sell,
                          "line": f"{_month_label(m['month'])}, {d.get('account')}, {_money(amount)}." + (f" {sell}" if sell else "")})
            if len(draws) == 2:
                break
        if len(draws) == 2:
            break
    uncovered = _uncovered_text(list(payload.get("months") or []))
    if not draws and not uncovered:
        return None
    built = _built_on((payload.get("snapshot") or {}).get("created_at"))
    stale = bool(built and (built.year, built.month) < (today.year, today.month))
    return {"draws": draws, "uncovered": uncovered, "built_on": built.isoformat() if built else None, "stale": stale,
            "stale_note": f"Plan built {built.isoformat()}; {STALE_AFTER}." if stale and built else None,
            "planner_path": PLANNER_PAGE if link else None, "note": NOT_ADVICE}


def _is_live_workspace(base_dir: Path) -> bool:
    from src.active_plan import active_plan_path, plan_path_for_workspace
    try:
        return plan_path_for_workspace(base_dir).resolve() == active_plan_path().resolve()
    except OSError:
        return False


def load(base_dir: str | Path, quote_get: Callable[[Iterable[str]], Mapping[str, Mapping[str, Any]]], today: date, link: bool = True) -> dict[str, Any] | None:
    """The card for the plan in ``base_dir``, priced from ``quote_get(symbols)`` (the snapshot's quote cache). ``link`` says the Planner has an address to link to.
    Never raises: any failure hides the card and is logged."""
    try:
        if not _is_live_workspace(Path(base_dir)):
            return None   # the service reads the Planner's active plan; a different workspace's numbers would mislead
        from src.server_services import draw_forecast_service
        from .live_snapshot import _is_cash_symbol

        seen: dict[str, float] = {}

        def lookup(symbols: Iterable[str]) -> dict[str, float]:
            wanted = sorted({str(s).strip().upper() for s in symbols} - {""})
            wanted = [s for s in wanted if not _is_cash_symbol(s)]
            quotes = quote_get(wanted) if wanted else {}
            seen.update({s: float(q["price"]) for s, q in quotes.items() if (q or {}).get("price")})
            return dict(seen)

        payload = draw_forecast_service.build_payload(price_lookup=lookup)
        return card(payload, today, seen, link)
    except Exception:  # noqa: BLE001 - the card is optional; the snapshot must not fail for it
        logging.getLogger(__name__).exception("next draw card failed")
        return None
