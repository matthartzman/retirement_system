"""When the portfolio draws happen (Portfolio Draw Forecast design section 6).

Pure: plain dicts and lists in and out. No store, clock or file access.

The engine decides the annual dollars per account (``row['_account_withdrawals']``); this module only
places them in months. Nothing here changes an amount, so the scheduled months of a year always add
up to the engine's figure for each account (design section 6.3, "Invariant").

* ``year_needs`` / ``monthly_need``: the net cash need per month, scaled so a year's months add up to
  that year's draw total.
* ``simulate_floor_trigger``: the cash balance month by month; a draw is triggered when cash is
  below the reserve floor, or when next month's need would put it there.
* ``schedule_year``: fills each trigger from the engine's per-account budgets, applying the
  section 6.3 rules in a fixed order.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Mapping, Sequence

ROUND_TO = 500.0
NO_BUDGET_FLAG = "plan has no more draws budgeted this year"


def _c(x: Any) -> int:
    return int(round(float(x or 0.0) * 100.0))


def _d(c: int) -> float:
    return round(c / 100.0, 2)


# ---------------------------------------------------------------------------------------------
# 6.1 Monthly cash need
# ---------------------------------------------------------------------------------------------

def year_gap(row: Mapping[str, Any] | None) -> float:
    """The year's portfolio draw total: what the engine funded from accounts (6.1 "cash gap")."""
    if not row:
        return 0.0
    return round(sum(max(0.0, float(v or 0.0)) for v in (row.get("_account_withdrawals") or {}).values()), 2)


def _spread(total_c: int, active: Sequence[int], starts: Sequence[Mapping[str, Any]]) -> dict[int, int]:
    """``total_c`` cents over the ``active`` months. An income stream starting in month ``s`` with ``amount``
    for the year makes the months before ``s`` need more and the months from ``s`` need less, so the whole
    stream is received from ``s``. A month never goes below zero; the shares are then rescaled to the total."""
    level = total_c / len(active)
    weights = {m: level for m in active}
    for s in starts:
        first, amount = int(s.get("month") or 0), _c(s.get("amount"))
        if not 1 < first <= 12 or amount <= 0:
            continue
        for m in active:
            weights[m] += amount / 12.0 - (amount / (13 - first) if m >= first else 0.0)
    weights = {m: max(0.0, w) for m, w in weights.items()}
    whole = sum(weights.values())
    if whole <= 0:
        weights, whole = {m: 1.0 for m in active}, float(len(active))
    shares = {m: int(total_c * w / whole + 1e-6) for m, w in weights.items()}
    left = total_c - sum(shares.values())
    paying = [m for m in active if weights[m] > 0]
    for i in range(left):
        shares[paying[i % len(paying)]] += 1
    return shares


def year_needs(row: Mapping[str, Any] | None, first_month: int = 1,
               dated: Mapping[int, float] | None = None,
               starts: Sequence[Mapping[str, Any]] | None = None) -> list[float]:
    """Twelve monthly needs that add up to ``year_gap(row)`` to the cent.

    The gap is spread evenly from ``first_month`` (the month the draws start, for example the
    retirement month). ``dated`` are one-off outflows by month number (an April estimated-tax
    payment): they sit in their month and the rest is spread evenly. One dated before
    ``first_month`` is already past and is ignored. If the dated outflows exceed the gap they are
    scaled down so the total still equals the gap. ``starts`` are income streams that begin during
    the year, ``{amount, month}``: see ``_spread``.
    """
    gap_c = _c(year_gap(row))
    out = [0] * 12
    if gap_c <= 0:
        return [0.0] * 12
    first = min(max(int(first_month or 1), 1), 12)
    dated_c = {int(m): _c(v) for m, v in (dated or {}).items() if first <= int(m) <= 12 and _c(v) > 0}
    dsum = sum(dated_c.values())
    if dsum > gap_c:
        scaled = {m: v * gap_c // dsum for m, v in dated_c.items()}
        dated_c, dsum = scaled, sum(scaled.values())
    active = list(range(first, 13))
    for m, v in _spread(gap_c - dsum, active, starts or ()).items():
        out[m - 1] += v
    for m, v in dated_c.items():
        out[m - 1] += v
    # exact-cent total: any residual from integer scaling goes to the last active month
    out[11] += gap_c - sum(out)
    return [_d(v) for v in out]


def _facts_for_year(plan_facts: Mapping[str, Any] | None, key: str, year: int, default: Any) -> Any:
    block = (plan_facts or {}).get(key) or {}
    if year in block:
        return block[year]
    return block.get(str(year), default)


def monthly_need(rows_by_year: Mapping[int, Mapping[str, Any]], plan_facts: Mapping[str, Any] | None,
                 months: Sequence[str]) -> list[float]:
    """Monthly need for each month in ``months`` ('YYYY-MM'), plus one extra look-ahead month.

    ``rows_by_year`` holds the engine row of every calendar year the window touches and the year
    after it, so a 24-month window starting in December spans three years, and the look-ahead at
    the end of the window reads the first month of the following year (design 6.2). A year with no
    row has no need. ``plan_facts``: ``first_need_month`` {year: 1..12}, ``dated_outflows``
    {year: {month: dollars}} and ``income_starts`` {year: [{amount, month}]}. Each year's twelve months add up to that year's gap.
    """
    if not months:
        return []
    wanted = list(months)
    y, m = (int(p) for p in wanted[-1].split("-"))
    wanted.append(f"{y + (m // 12):04d}-{(m % 12) + 1:02d}")
    cache: dict[int, list[float]] = {}
    out = []
    for key in wanted:
        yy, mm = (int(p) for p in key.split("-"))
        if yy not in cache:
            first = _facts_for_year(plan_facts, "first_need_month", yy, 1)
            dated = _facts_for_year(plan_facts, "dated_outflows", yy, None)
            starts = _facts_for_year(plan_facts, "income_starts", yy, None)
            cache[yy] = year_needs((rows_by_year or {}).get(yy), first, dated, starts)
        out.append(cache[yy][mm - 1])
    return out


# ---------------------------------------------------------------------------------------------
# 6.2 Floor trigger with a one-month look-ahead
# ---------------------------------------------------------------------------------------------

def simulate_floor_trigger(needs: Sequence[float], cash_start: float, floor: float, cover_months: int = 3,
                           months: Sequence[str] | None = None) -> list[dict[str, Any]]:
    """Walk the cash balance and return the draws that keep it at or above ``floor``.

    ``needs`` has one entry per month plus a final look-ahead month (as ``monthly_need`` returns).
    A draw lands at the start of month ``m`` when ``cash < floor`` or
    ``cash - need[m] - need[m+1] < floor``. Its size covers ``cover_months`` of need, and at least
    the two-month look-ahead shortfall, rounded up to $500 (so it is never zero).

    With ``cover_months`` of 1 a draw covers only its own month, so it lands in the month that needs
    it and not a month ahead.

    Each trigger: ``{index, month, cash_start, need, amount, reason, cash_end}`` where ``reason`` is
    ``cash_floor``, ``look_ahead`` or (cover of 1 only) ``this_month``. These are the unconstrained triggers; ``schedule_year`` later
    funds them from the engine's budgets.
    """
    n = len(months) if months is not None else max(len(needs) - 1, 0)
    k = max(int(cover_months or 1), 1)

    def need(i: int) -> float:
        return float(needs[i]) if 0 <= i < len(needs) else 0.0

    cash = float(cash_start or 0.0)
    fl = float(floor or 0.0)
    out: list[dict[str, Any]] = []
    for m in range(n):
        below_now = cash < fl - 1e-9
        below_next = cash - need(m) - need(m + 1) < fl - 1e-9
        amount = 0.0
        if below_now or below_next:
            shortfall = fl - (cash - sum(need(i) for i in range(m, m + k)))
            if shortfall > 0:
                amount = float(-(-shortfall // ROUND_TO) * ROUND_TO) if shortfall % ROUND_TO else float(shortfall)
        cash_end = cash + amount - need(m)
        if amount > 0:
            out.append({"index": m, "month": months[m] if months is not None else None,
                        "cash_start": round(cash, 2), "need": round(need(m), 2), "amount": round(amount, 2),
                        "reason": "cash_floor" if below_now else "this_month" if k == 1 else "look_ahead",
                        "cash_end": round(cash_end, 2)})
        cash = cash_end
    return out


# ---------------------------------------------------------------------------------------------
# 6.3 Which account funds a draw in a given month
# ---------------------------------------------------------------------------------------------

def _month_start(month: str) -> date:
    y, m = str(month)[:7].split("-")
    return date(int(y), int(m), 1)


def _date(v: Any) -> date | None:
    try:
        return date.fromisoformat(str(v)[:10])
    except (TypeError, ValueError):
        return None


def _age_59_half_date(birth: date) -> date:
    """The day the member reaches 59½; the 1st of the next month when that month has no such day."""
    total = birth.year * 12 + (birth.month - 1) + 59 * 12 + 6
    try:
        return date(total // 12, total % 12 + 1, birth.day)
    except ValueError:
        total += 1
        return date(total // 12, total % 12 + 1, 1)


def schedule_year(triggers: Sequence[Mapping[str, Any]], account_budgets: Sequence[Mapping[str, Any]],
                  rules_ctx: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Fund one calendar year's triggers from the engine's per-account budgets.

    ``triggers``: ``{month 'YYYY-MM', amount, reason}``. ``account_budgets`` in cascade order, each
    ``{account, type (taxable|trust|pretax|roth|hsa), budget, rmd, member, first_rmd, young, contributions,
    five_year_date, early_exempt}``; ``budget`` is the engine's dollars for the year and is never changed.
    ``rules_ctx``: ``year``, ``qcd`` {acct: dollars}, ``roth_conversion`` {amount, from, to}, ``gain_harvest``
    {acct: dollars}, ``tlh`` {acct: dollars}, ``harvest_basis`` [rules whose amount is a row total under the
    account ""], ``birth_dates`` {member: ISO}, ``early_exempt`` [member].

    QCDs come first, in the month of the year's first trigger (December without one); they go to
    charity, so they fill no trigger. Fixed order for each trigger: RMD dollars, then the cascade order
    (Roth last), holding short-term lots until they turn long-term and flagging them only if nothing
    else can cover the draw. Pre-tax draws before 59½ move to the 59½ month or are flagged. Afterwards:
    unused RMD dollars go to December, then any remaining budget (``year_end_remainder``), then
    the December items (Roth conversion, gain harvesting) and the undated TLH note. A trigger with
    no budget left, or short by $500 or more, appears with the flag "plan has no more draws budgeted
    this year" (a smaller shortfall is only the rounding of the draw).
    """
    year = int(rules_ctx["year"])
    dec = f"{year:04d}-12"
    exempt = set(rules_ctx.get("early_exempt") or [])
    births = rules_ctx.get("birth_dates") or {}

    accts = []
    for b in sorted(account_budgets, key=lambda x: 1 if x.get("type") == "roth" else 0):
        rem = _c(b.get("budget"))
        if rem <= 0:
            continue
        acct = str(b["account"])
        qcd = min(_c((rules_ctx.get("qcd") or {}).get(acct)), rem)
        rmd = min(_c(b.get("rmd")), rem)
        young = b.get("young") or {}
        accts.append({"b": b, "name": acct, "type": b.get("type"), "rem": rem, "qcd": qcd,
                      "rmd": max(0, rmd - qcd), "drawn": 0,
                      "young": min(_c(young.get("amount")), rem), "after": _date(young.get("after"))})

    items: list[dict[str, Any]] = []
    index: dict[tuple, int] = {}

    def record(a: dict, month: str, cents: int, rule: str, trigger: str, flags: list[str]) -> None:
        month_start = _month_start(month)
        flags = list(flags)
        b = a["b"]
        excused = b.get("early_exempt") or b.get("member") in exempt
        if a["type"] == "pretax" and rule not in ("rmd", "qcd") and b.get("member") in births and not excused:
            bd = _date(births[b["member"]])
            if bd is not None:
                day59 = _age_59_half_date(bd)
                m59 = f"{day59.year:04d}-{day59.month:02d}"
                if month < m59 and m59 > dec:
                    flags.append("possible early-withdrawal penalty: member is under 59½")
                elif month < m59 or (month == m59 and day59.day > 1):
                    flags.append(f"take it on or after {day59.isoformat()}, when the member reaches 59½")
                    if month < m59:
                        month, month_start = m59, _month_start(m59)
        if rule == "rmd" and b.get("first_rmd"):
            flags.append(f"first RMD: may be delayed to April 1, {year + 1} (a second RMD is then due that year)")
        if a["type"] == "roth":
            five = _date(b.get("five_year_date"))
            before = a["drawn"]
            a["drawn"] += cents
            contrib = b.get("contributions")
            if five is not None and month_start < five:
                if contrib is None:
                    flags.append(f"before the 5-year date ({five.isoformat()}): enter the contribution basis "
                                 "to see whether earnings are drawn")
                elif a["drawn"] > _c(contrib):
                    flags.append(f"earnings withdrawn before the 5-year date ({five.isoformat()})")
        a["rem"] -= cents
        a["young"] = min(a["young"], a["rem"])
        key = (month, a["name"], rule, tuple(flags))
        if key in index:
            items[index[key]]["amount"] = _d(_c(items[index[key]]["amount"]) + cents)
            return
        index[key] = len(items)
        items.append({"month": month, "account": a["name"], "type": a["type"], "amount": _d(cents),
                      "rule": rule, "trigger": trigger, "flags": flags})

    def cascade_rule(a: dict) -> str:
        return "hsa_reimbursement" if a["type"] == "hsa" else "cascade_priority"

    ordered = sorted(triggers, key=lambda x: str(x["month"]))
    for a in accts:                                                # QCD counts toward the RMD: first
        if a["qcd"] > 0:
            record(a, str(ordered[0]["month"]) if ordered else dec, a["qcd"], "qcd",
                   str(ordered[0].get("reason") or "cash_floor") if ordered else "year_end", [])

    for t in ordered:
        month = str(t["month"])
        mstart = _month_start(month)
        need = _c(t.get("amount"))
        trig = str(t.get("reason") or "cash_floor")
        asked = need
        for a in accts:                                            # RMD dollars fund the earliest draws
            if need > 0 and a["rmd"] > 0:
                take = min(a["rmd"], need, a["rem"])
                a["rmd"] -= take
                need -= take
                record(a, month, take, "rmd", trig, [])
        for pass_two in (False, True):                             # cascade order, young lots last
            for a in accts:
                if need <= 0:
                    break
                held = a["young"] if (a["after"] is not None and mstart <= a["after"]) else 0
                avail = a["rem"] - (0 if pass_two else held)
                take = min(avail, need)
                if take <= 0:
                    continue
                flags = []
                if pass_two and held:
                    flags.append(f"sell after {a['after'].isoformat()} to keep long-term treatment")
                    a["young"] -= take
                need -= take
                record(a, month, take, cascade_rule(a), trig, flags)
        if need > 0 and (need == asked or need >= _c(ROUND_TO)):
            items.append({"month": month, "account": None, "type": "unfunded", "amount": 0.0,
                          "unfunded": _d(need), "rule": "cascade_priority", "trigger": trig,
                          "flags": [NO_BUDGET_FLAG]})

    for a in accts:                                                # unused RMD to December
        if a["rmd"] > 0:
            record(a, dec, min(a["rmd"], a["rem"]), "rmd", "year_end", [])
    for a in accts:
        if a["rem"] > 0:
            record(a, dec, a["rem"], "year_end_remainder", "year_end", [])

    conv = rules_ctx.get("roth_conversion") or {}
    if _c(conv.get("amount")) > 0:
        items.append({"month": dec, "account": conv.get("from"), "to": conv.get("to"), "type": "transfer",
                      "amount": _d(_c(conv["amount"])), "rule": "roth_conversion", "trigger": "year_end",
                      "flags": [f"a transfer, not a draw; the tax on it goes into the January 15, {year + 1} estimated payment"]})
    totals = set(rules_ctx.get("harvest_basis") or [])

    def harvest_flags(rule: str, first: str, what: str) -> list[str]:
        return [first] + ([f"the amount is the {what} for all taxable accounts"] if rule in totals else [])

    for acct, amt in sorted((rules_ctx.get("gain_harvest") or {}).items()):
        if _c(amt) > 0:
            items.append({"month": dec, "account": acct or None, "type": "harvest", "amount": _d(_c(amt)),
                          "rule": "gain_harvest", "trigger": "year_end",
                          "flags": harvest_flags("gain_harvest", "scheduled after the year's income is clear",
                                                 "gain realized")})
    for acct, amt in sorted((rules_ctx.get("tlh") or {}).items()):
        if _c(amt) > 0:
            items.append({"month": None, "account": acct or None, "type": "undated", "amount": _d(_c(amt)),
                          "rule": "tlh", "trigger": "none",
                          "flags": harvest_flags("tlh", "when the lot is below basis", "loss harvested")})

    order = {id(it): i for i, it in enumerate(items)}
    items.sort(key=lambda it: (it["month"] is None, it["month"] or "", order[id(it)]))
    return items
