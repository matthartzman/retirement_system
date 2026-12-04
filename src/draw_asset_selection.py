"""Which assets a scheduled draw sells (Portfolio Draw Forecast design section 7).

Pure: plain dicts and lists in, plain dicts and lists out. No store, clock or file access
(``as_of`` is passed in), the same pattern as ``tlh.py`` and ``gain_harvest.py``.

* ``split_taxable_lots`` lays the engine's recorded lot sales (design section 5, a plain dict per
  sale) over the scheduled monthly draws of a taxable account, in the engine's own lot order.
* ``select_rebalancing_sales`` chooses what to sell inside a tax-advantaged account, where a sale
  has no tax effect, so the choice is about rebalancing toward the target allocation.
* ``scale_holdings`` grows or shrinks holdings for later years.

The forecast schedules the engine's dollars; nothing here changes an amount.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Mapping, Sequence

_CASH_CLASSES = {"cash", "money market", "money_market", "mmf", "cash & equivalents", "cash and equivalents"}


def _cents(x: float) -> int:
    return int(round(float(x or 0.0) * 100.0))


def _is_cash(cls: str) -> bool:
    return str(cls).strip().lower() in _CASH_CLASSES


def scale_holdings(holdings: Mapping[str, Mapping[str, float]], balance_ratio: float) -> dict[str, dict[str, float]]:
    """Scale every position by ``balance_ratio`` (later years: classes grow together, limitation L2)."""
    r = max(0.0, float(balance_ratio or 0.0))
    return {cls: {sym: round(float(v or 0.0) * r, 2) for sym, v in pos.items()} for cls, pos in holdings.items()}


def _positions(holdings: Mapping[str, Mapping[str, float]]) -> list[tuple[str, str, int]]:
    out = []
    for cls in sorted(holdings):
        for sym, v in holdings[cls].items():
            c = _cents(v)
            if c > 0:
                out.append((cls, str(sym), c))
    return out


def _pro_rata(positions: list[tuple[str, str, int]], amount_c: int) -> dict[tuple[str, str], int]:
    total = sum(p[2] for p in positions)
    if total <= 0 or amount_c <= 0:
        return {}
    amount_c = min(amount_c, total)
    raw = [(p, amount_c * p[2] / total) for p in positions]
    base = {(p[0], p[1]): int(r) for p, r in raw}
    short = amount_c - sum(base.values())
    for p, r in sorted(raw, key=lambda x: (-(x[1] - int(x[1])), -x[0][2], x[0][0], x[0][1]))[:short]:
        base[(p[0], p[1])] += 1
    return {k: v for k, v in base.items() if v > 0}


def select_rebalancing_sales(holdings_by_class: Mapping[str, Mapping[str, float]],
                             targets: Mapping[str, float] | None,
                             amount: float) -> list[tuple[str, str, float]]:
    """Sell ``amount`` from one tax-advantaged account: ``[(asset_class, symbol, dollars), ...]``.

    1. Cash or money-market positions first.
    2. Then the classes most over target, by greedy level-down: the most overweight class comes
       down to the next-most overweight, then both together, and so on. Overweight is measured
       against the target allocation applied to the account as it stands after the sale.
    3. Within a class, the largest position first.

    ``targets`` of ``None`` (or empty) means no target allocation: the whole amount is split in
    proportion to holdings. An amount larger than the account sells everything, never more.
    """
    positions = _positions(holdings_by_class)
    total_c = sum(p[2] for p in positions)
    amount_c = min(_cents(amount), total_c)
    if amount_c <= 0:
        return []

    sold: dict[tuple[str, str], int] = {}
    if not targets or sum(max(0.0, float(v or 0.0)) for v in targets.values()) <= 0:
        sold = _pro_rata(positions, amount_c)
    else:
        remaining = amount_c
        cash_pos = sorted((p for p in positions if _is_cash(p[0])), key=lambda p: (-p[2], p[0], p[1]))
        for cls, sym, c in cash_pos:
            take = min(c, remaining)
            if take:
                sold[(cls, sym)] = take
                remaining -= take
        if remaining > 0:
            left = {(cls, sym): c - sold.get((cls, sym), 0) for cls, sym, c in positions}
            class_c: dict[str, int] = {}
            for (cls, _), c in left.items():
                class_c[cls] = class_c.get(cls, 0) + c
            tsum = sum(max(0.0, float(v or 0.0)) for v in targets.values())
            after_total = sum(class_c.values()) - remaining
            excess = {cls: (c - (max(0.0, float(targets.get(cls, 0.0) or 0.0)) / tsum) * after_total)
                      for cls, c in class_c.items() if not _is_cash(cls) or class_c[cls] > 0}
            cls_sale = _water_fill({k: v for k, v in excess.items() if v > 0}, remaining)
            cls_sale = {k: min(int(round(v)), class_c[k]) for k, v in cls_sale.items()}
            diff = remaining - sum(cls_sale.values())
            if diff and cls_sale:  # rounding residual to the class selling the most
                top = max(cls_sale, key=lambda k: (cls_sale[k], k))
                cls_sale[top] = max(0, min(class_c[top], cls_sale[top] + diff))
            diff = remaining - sum(cls_sale.values())
            if diff > 0:  # cannot normally happen; keep the amount exact anyway
                rest = [(cls, sym, left[(cls, sym)]) for cls, sym, _ in positions
                        if left[(cls, sym)] > 0]
                for k, v in _pro_rata(rest, diff).items():
                    sold[k] = sold.get(k, 0) + v
            for cls, cs in cls_sale.items():
                for sym, c in sorted(((s, left[(cl, s)]) for cl, s in left if cl == cls and left[(cl, s)] > 0),
                                     key=lambda x: (-x[1], x[0])):
                    take = min(c, cs)
                    if take:
                        sold[(cls, sym)] = sold.get((cls, sym), 0) + take
                        cs -= take
    return [(cls, sym, round(c / 100.0, 2)) for (cls, sym), c in sorted(sold.items()) if c > 0]


def _water_fill(excess: dict[str, float], amount: float) -> dict[str, float]:
    """Lower the largest excesses to a common level until ``amount`` has been removed."""
    if not excess or amount <= 0:
        return {}
    items = sorted(excess.items(), key=lambda kv: (-kv[1], kv[0]))
    k = 1
    spent = 0.0
    level = items[0][1]
    while True:
        nxt = items[k][1] if k < len(items) else 0.0
        cost = (level - nxt) * k
        if spent + cost >= amount or k == len(items):
            level -= (amount - spent) / k
            break
        spent += cost
        level = nxt
        k += 1
    return {name: max(0.0, e - level) for name, e in items[:k]}


def _as_date(v: Any) -> date | None:
    if isinstance(v, date):
        return v
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _anniversary(d: date) -> date:
    try:
        return d.replace(year=d.year + 1)
    except ValueError:  # Feb 29
        return d.replace(year=d.year + 1, day=28)


def _month_start(month: str) -> date:
    y, m = str(month)[:7].split("-")
    return date(int(y), int(m), 1)


def split_taxable_lots(lot_events: Sequence[Mapping[str, Any]],
                       scheduled_draws: Sequence[Mapping[str, Any]],
                       as_of: Any = None,
                       prices: Mapping[str, float] | None = None,
                       first_year: int | None = None) -> dict[str, list[dict[str, Any]]]:
    """Lay the engine's recorded lot sales over the scheduled draws of taxable accounts.

    ``lot_events``: dicts with ``year, acct, symbol, purchase_date, amount, basis, gain, long_term,
    reason``, in the engine's order (HIFO, long-term first). Only ``reason == 'withdrawal'`` events
    fund draws. ``scheduled_draws``: dicts with ``id, account, year, month ('YYYY-MM'), amount``.
    Returns ``{draw id: [lot dict, ...]}``.

    A lot the engine sold as long-term that is still short-term in the draw's month is skipped
    while other lots can cover the draw; if none can, it is used and flagged
    "sell after <date> to keep long-term treatment" (design section 6.3). It can only move a
    lot later within the year, never change an amount. Shares are estimated only for
    ``first_year`` (today's price); later years carry a fraction of the sale (limitation L1).
    """
    out: dict[str, list[dict[str, Any]]] = {str(d["id"]): [] for d in scheduled_draws}
    pools: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for ev in lot_events:
        if str(ev.get("reason") or "withdrawal") != "withdrawal":
            continue
        amt = _cents(ev.get("amount"))
        if amt <= 0:
            continue
        pools.setdefault((int(ev["year"]), str(ev["acct"])), []).append({"ev": ev, "total": amt, "left": amt})

    ordered = sorted(enumerate(scheduled_draws), key=lambda t: (str(t[1].get("month")), t[0]))
    for _, d in ordered:
        pool = pools.get((int(d["year"]), str(d["account"])), [])
        need = _cents(d.get("amount"))
        mstart = _month_start(d["month"])
        young, ready = [], []
        for lot in pool:
            if lot["left"] <= 0:
                continue
            ev = lot["ev"]
            pd = _as_date(ev.get("purchase_date"))
            lt_after = _anniversary(pd) if pd else None
            is_young = bool(ev.get("long_term")) and lt_after is not None and mstart <= lt_after
            (young if is_young else ready).append(lot)
        for group, is_young in ((ready, False), (young, True)):
            for lot in group:
                if need <= 0:
                    break
                take = min(lot["left"], need)
                if take <= 0:
                    continue
                lot["left"] -= take
                need -= take
                ev = lot["ev"]
                frac = take / lot["total"]
                sym = str(ev.get("symbol"))
                px = (prices or {}).get(sym)
                shares = round((take / 100.0) / px, 4) if (px and first_year is not None
                                                           and int(d["year"]) == int(first_year)) else None
                item = {
                    "symbol": sym,
                    "purchase_date": str(ev.get("purchase_date") or ""),
                    "amount": round(take / 100.0, 2),
                    "est_gain": round(float(ev.get("gain") or 0.0) * frac, 2),
                    "long_term": bool(ev.get("long_term")) and not is_young,
                    "est_shares": shares,
                    "fraction_of_lot": round(frac, 4),
                    "reason": str(ev.get("reason") or "withdrawal"),
                }
                if is_young:
                    lt_after = _anniversary(_as_date(ev.get("purchase_date")))
                    item["flag"] = (f"sell after {lt_after.isoformat()} to keep long-term treatment")
                out[str(d["id"])].append(item)
    return out
