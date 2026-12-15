"""Portfolio Draw Forecast: assemble the ``draw_forecast_v1`` result (design sections 6 to 8, 13.2).

Pure: plain dicts and lists in and out. No store, clock or file access; ``as_of`` is passed in.

The engine decides the amounts. This module only schedules them: for every year and account the
scheduled draws add up to the engine's ``_account_withdrawals`` within one cent
(``assert_matches_engine``). Who owns a draw is not decided here: the engine splits each account
type between spouses (pro-rata by balance unless an account order or Owner Draw Selection changes
it), and RMD dollars come from the owner who owes them.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .draw_asset_selection import scale_holdings, select_rebalancing_sales, split_taxable_lots
from .draw_timing import NO_BUDGET_FLAG, monthly_need, schedule_year, simulate_floor_trigger

SCHEMA = "draw_forecast_v1"
LIMITATIONS = ["L1", "L2", "L3", "L4", "L5"]
# The one source of the wording: the result carries it as ``limitation_text`` and both the page and the workbook
# sheet show that, so there is no second copy in the JavaScript or the sheet writer.
LIMITATION_TEXT = {
    "L1": "One price path per account: all holdings of an account are assumed to appreciate alike, so later-year "
          "lot fractions and gains are estimates.",
    "L2": "No drift in later years: asset classes are assumed to grow together after the first year.",
    "L3": "Annual engine: months are a schedule laid over annual results. Monthly returns, sequence risk inside "
          "a year and tax timing within a year are not modeled.",
    "L4": "Baseline only: this is not a Monte Carlo band. A bad market year changes the right draws.",
    "L5": "Not advice: it shows what the plan's own rules imply. Trades are your decision, and wash-sale and tax "
          "questions belong with a tax advisor.",
}
# L1 under the plan row ``lot_growth = flat``: lots stay at today's price, so gains are understated (FINANCIAL_METHODS 7.6).
LIMITATION_L1_FLAT = ("Lots held at today's price: this plan opts out of lot growth (lot_growth = flat), so later-year "
                      "lot fractions are estimates and gains are understated.")


def limitation_texts(lot_growth: Any = "account") -> dict[str, str]:
    """The wording for ``LIMITATIONS``, with L1 chosen by the plan's ``lot_growth`` setting."""
    text = dict(LIMITATION_TEXT)
    if str(lot_growth or "account").strip().lower() == "flat":
        text["L1"] = LIMITATION_L1_FLAT
    return text


_TAX_ADVANTAGED = ("pretax", "roth", "hsa")
_TAXABLE = ("taxable", "trust")
_REASONS = {
    "cascade_priority": "Withdrawal cascade priority",
    "rmd": "Required minimum distribution",
    "qcd": "Qualified charitable distribution (counts toward the RMD)",
    "hsa_reimbursement": "HSA reimbursement",
    "year_end_remainder": "Rest of the year's planned draw, taken in December",
    "roth_conversion": "Roth conversion (a transfer, not a draw)",
    "gain_harvest": "Gain harvesting (December)",
    "tlh": "Tax-loss harvesting (when the lot is below basis)",
}
_TRIGGERS = {
    "cash_floor": "Cash is below the reserve floor",
    "look_ahead": "Next month's need would take cash below the reserve floor",
    "this_month": "This month's need would take cash below the reserve floor",
    "year_end": "",
    "none": "",
}


def lots_cover_draw(amount: float, assets: Sequence[Mapping[str, Any]]) -> bool:
    """Whether the lot pieces fund the draw. Each piece is rounded to the cent, so allow half a cent per piece."""
    got = sum(float(a["amount"]) for a in assets)
    return amount - got <= 0.005 * (len(assets) + 1) + 1e-9


def _r(x: Any) -> float:
    return round(float(x or 0.0), 2)


def _pro(row: Mapping[str, Any]) -> dict[str, float]:
    return {str(k): _r(v) for k, v in (row.get("_account_withdrawals") or {}).items() if _r(v) > 0}


def readiness(rows: Sequence[Mapping[str, Any]], lot_events: Sequence[Mapping[str, Any]],
              holdings: Mapping[str, Mapping[str, Any]], targets: Mapping[str, float] | None,
              cash: Mapping[str, Any] | None, members: Mapping[str, Any] | None,
              features: Mapping[str, bool] | None) -> dict[str, Any]:
    """Blocking inputs (``missing``) and degrading ones (``degraded``), design section 13.2.

    Each entry is ``{key, message}``. ``ready`` is false only when something blocks.
    """
    missing: list[dict[str, str]] = []
    degraded: list[dict[str, str]] = []
    if not rows:
        missing.append({"key": "build", "message": "Build the plan to see the draw forecast."})
    if not members:
        missing.append({"key": "birth_dates",
                        "message": "Member birth dates are needed for the 59½ and RMD-age rules."})
    has_taxable_draw = any(
        _r(v) > 0 for r in rows for a, v in (r.get("_account_withdrawals") or {}).items()
        if (holdings.get(a) or {}).get("type") in _TAXABLE)
    if has_taxable_draw and not lot_events:
        degraded.append({"key": "lot_events", "message": "Build again to see which lots to sell."})
    thin = [a for a, h in holdings.items() if h.get("type") in _TAXABLE
            and float(h.get("lot_coverage", 1.0) or 0.0) < 0.10]
    if thin:
        degraded.append({"key": "holdings_lots",
                         "message": "Holdings lot data is too thin; taxable draws are shown by asset class."})
    if not targets:
        degraded.append({"key": "targets",
                         "message": "No target allocation; tax-advantaged sales are split in proportion to holdings."})
    if cash is None or cash.get("balance") is None:
        degraded.append({"key": "cash",
                         "message": "No checking and savings balance; the schedule starts from a cash balance of zero."})
    f = features or {}
    if not f.get("account_import", True):
        degraded.append({"key": "account_import",
                         "message": "Third-party auto-import is off; year-to-date withdrawals are unknown."})
    if not f.get("qcd_giving", True):
        degraded.append({"key": "qcd_giving",
                         "message": "Charitable Giving (QCD) is off; the QCD-before-RMD rule is skipped."})
    return {"ready": not missing, "missing": missing, "degraded": degraded}


def _months(as_of_month: str, n: int) -> list[str]:
    y, m = (int(p) for p in as_of_month.split("-"))
    out = []
    for _ in range(n):
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _merge_class_assets(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, float] = {}
    for e in entries:
        by[e["asset_class"]] = _r(by.get(e["asset_class"], 0.0) + e["amount"])
    return [{"asset_class": k, "amount": v} for k, v in by.items()]


def build_draw_forecast(rows: Sequence[Mapping[str, Any]], lot_events: Sequence[Mapping[str, Any]],
                        holdings: Mapping[str, Mapping[str, Any]], targets: Mapping[str, float] | None,
                        cash: Mapping[str, Any] | None, ytd: Mapping[str, float] | None,
                        members: Mapping[str, Any] | None, features: Mapping[str, bool] | None,
                        settings: Mapping[str, Any], as_of: str,
                        plan_facts: Mapping[str, Any] | None = None,
                        prices: Mapping[str, float] | None = None) -> dict[str, Any]:
    """Build the ``draw_forecast_v1`` result.

    ``rows``: engine projection rows (``year``, ``_account_withdrawals``, optional ``_rmd_by_account``,
    ``_account_opening``, ``roth_conv``). ``lot_events``: plain dicts with ``year, acct, symbol,
    purchase_date, amount, basis, gain, long_term, reason``. ``holdings``: ``{acct: {name, type, member,
    classes: {class: {symbol: dollars}}, lot_coverage, first_rmd, contributions, five_year_date}}``.
    ``cash``: ``{balance}``. ``ytd``: withdrawn so far this year per account, or ``None``.
    ``members``: ``{member: birth date}``. ``features``: soft-dependency switch states.
    ``settings``: ``window_months`` (6 to 36), ``cover_months``, ``floor``. ``plan_facts``:
    ``first_need_month``, ``dated_outflows``, ``qcd`` {year: {acct: dollars}}, ``first_rmd_year``
    {member: year}, ``early_exempt`` {year: [acct]}, ``gain_harvest`` and ``tlh`` {year: {acct: dollars}},
    ``harvest_basis`` {year: [rule]} (``draw_plan_facts.derive_plan_facts``).
    """
    rows = sorted((r for r in rows), key=lambda r: int(r["year"]))
    by_year_row = {int(r["year"]): r for r in rows}
    window = max(6, min(36, int(settings.get("window_months", 24) or 24)))
    cover = max(1, min(12, int(settings.get("cover_months", 3) or 3)))
    floor = _r(settings.get("floor", 0.0))
    feats = features or {}
    ready = readiness(rows, lot_events, holdings, targets, cash, members, feats)
    result: dict[str, Any] = {
        "schema": SCHEMA, "as_of": as_of,
        "snapshot": {"created_at": settings.get("snapshot_created_at"), "first_year": None},
        "settings": {"window_months": window, "cover_months": cover, "floor": floor},
        "readiness": ready, "months": [], "years": [],
        "current_year": {"planned": {}, "withdrawn_ytd": None, "remaining": None},
        "notices": [], "limitations": list(LIMITATIONS),
        "limitation_text": limitation_texts(settings.get("lot_growth")),
    }
    if not ready["ready"]:
        return result

    as_year = int(as_of[:4])
    first_year = as_year if as_year in by_year_row else int(rows[0]["year"])
    start = as_of[:7] if first_year == as_year else f"{first_year:04d}-01"
    months = _months(start, window)
    result["snapshot"]["first_year"] = first_year
    name = {a: str(h.get("name") or a) for a, h in holdings.items()}

    def label(a: str) -> str:
        return name.get(a, a)

    # Current year: the budget left is the engine's amount minus what has been withdrawn.
    cur_planned = _pro(by_year_row[first_year])
    have_ytd = ytd is not None
    cur_remaining = {a: _r(max(0.0, v - float((ytd or {}).get(a, 0.0)))) for a, v in cur_planned.items()}
    budgets_by_year: dict[int, dict[str, float]] = {}
    for y, r in by_year_row.items():
        budgets_by_year[y] = dict(cur_remaining if (y == first_year and have_ytd) else _pro(r))
    result["current_year"] = {
        "planned": {label(a): v for a, v in cur_planned.items()},
        "withdrawn_ytd": {label(a): _r((ytd or {}).get(a, 0.0)) for a in cur_planned} if have_ytd else None,
        "remaining": {label(a): v for a, v in cur_remaining.items()} if have_ytd else None,
    }

    facts = dict(plan_facts or {})

    def fact(key: str, y: int) -> Any:
        block = facts.get(key) or {}
        return block.get(y) or block.get(str(y))

    qcd_by_year = {y: {a: min(_r(v), b.get(a, 0.0)) for a, v in ((fact("qcd", y) or {}).items()
                                                                 if feats.get("qcd_giving", True) else ())}
                   for y, b in budgets_by_year.items()}

    # 6.1 monthly need and 6.2 triggers. The current year spreads only what is left; a QCD goes to
    # charity, so it is not household cash need.
    need_rows: dict[int, dict[str, Any]] = {
        y: {"_account_withdrawals": {a: v - qcd_by_year[y].get(a, 0.0) for a, v in b.items()}}
        for y, b in budgets_by_year.items()}
    if first_year == as_year:
        fnm = dict(facts.get("first_need_month") or {})
        fnm[first_year] = max(int(as_of[5:7]), int(fnm.get(first_year) or fnm.get(str(first_year)) or 1))
        facts["first_need_month"] = fnm
    needs = monthly_need(need_rows, facts, months)
    start_cash = _r((cash or {}).get("balance"))

    # Draws that are real cash movements (not transfers, harvests or undated notes).
    def is_draw(it: Mapping[str, Any]) -> bool:
        return it.get("account") is not None and it["type"] not in ("transfer", "harvest", "undated", "unfunded")


    # 6.3 schedule each year the window touches.
    window_years = sorted({int(m[:4]) for m in months})
    scheduled: dict[int, list[dict[str, Any]]] = {}
    # Triggers are walked a year at a time, each year starting from the cash the scheduled draws really
    # left, so a shortfall the plan had no budget for is not assumed to have been met.
    triggers: list[dict[str, Any]] = []
    carried = start_cash
    # Roth dollars already drawn: earlier ones use up the contribution basis first.
    drawn = {a: float(v) for a, v in (ytd or {}).items()}
    for y in window_years:
        row = by_year_row.get(y)
        if row is None:
            continue
        rmd = {str(k): _r(v) for k, v in (row.get("_rmd_by_account") or {}).items()}
        acct_budgets = []
        for a, amt in budgets_by_year[y].items():
            h = holdings.get(a) or {}
            rm = rmd.get(a, 0.0)
            if y == first_year and have_ytd:
                rm = max(0.0, rm - float((ytd or {}).get(a, 0.0)))
            contrib = h.get("contributions")
            if contrib is not None:
                contrib = max(0.0, float(contrib) - drawn.get(a, 0.0))
            drawn[a] = drawn.get(a, 0.0) + amt
            first_rmd = (facts.get("first_rmd_year") or {}).get(h.get("member")) == y
            acct_budgets.append({"account": a, "type": h.get("type", "other"), "budget": amt, "rmd": rm,
                                 "member": h.get("member"), "first_rmd": first_rmd, "contributions": contrib,
                                 "five_year_date": h.get("five_year_date"),
                                 "early_exempt": a in (fact("early_exempt", y) or [])})
        ctx: dict[str, Any] = {"year": y, "birth_dates": dict(members or {}), "qcd": qcd_by_year[y],
                               **{k: fact(k, y) for k in ("gain_harvest", "tlh", "harvest_basis")}}
        conv = _r(row.get("roth_conv"))
        if conv > 0:
            sources = " and ".join(label(str(a)) for a, v in (row.get("_conversion_by_source") or {}).items() if _r(v) > 0)
            ctx["roth_conversion"] = {"amount": conv, "from": sources or row.get("roth_conv_src"), "to": None}
        first = next(i for i, m in enumerate(months) if m.startswith(f"{y:04d}"))
        wanted = [t for t in simulate_floor_trigger(needs[first:], carried, floor, cover, months=months[first:])
                  if t["month"].startswith(f"{y:04d}")]
        triggers += wanted
        scheduled[y] = schedule_year(wanted, acct_budgets, ctx)
        carried += sum(it["amount"] for it in scheduled[y]
                       if is_draw(it) and it["rule"] != "qcd" and it["month"] in months)
        carried -= sum(needs[i] for i, m in enumerate(months) if m.startswith(f"{y:04d}"))
        carried = _r(carried)

    # 7. what to sell
    opening_first = {a: float(v) for a, v in (by_year_row[first_year].get("_account_opening") or {}).items()}

    def ratio(y: int, a: str) -> float:
        op = float(((by_year_row.get(y) or {}).get("_account_opening") or {}).get(a, 0.0) or 0.0)
        base = opening_first.get(a, 0.0)
        return op / base if base > 0 and op > 0 else 1.0

    taxable_draws = []
    for y in window_years:
        for i, it in enumerate(scheduled.get(y, [])):
            if is_draw(it) and it["type"] in _TAXABLE:
                taxable_draws.append({"id": f"{y}:{i}", "account": it["account"], "year": y,
                                      "month": it["month"], "amount": it["amount"]})
    lots = split_taxable_lots(lot_events, taxable_draws, as_of=as_of, prices=prices, first_year=first_year)
    has_events = {(int(e["year"]), str(e["acct"])) for e in lot_events if e.get("reason", "withdrawal") == "withdrawal"}

    class_sales: dict[tuple[int, str], dict[str, float]] = {}
    state: dict[tuple[int, str], dict[str, dict[str, float]]] = {}

    def sell_from_holdings(y: int, a: str, amount: float) -> tuple[list[dict[str, Any]], float]:
        key = (y, a)
        if key not in state:
            base = (holdings.get(a) or {}).get("classes") or {}
            state[key] = scale_holdings(base, 1.0 if y == first_year else ratio(y, a))
        cur = state[key]
        sales = select_rebalancing_sales(cur, targets, amount)
        got = 0.0
        entries = []
        for cls, sym, amt in sales:
            cur[cls][sym] = _r(cur[cls][sym] - amt)
            got += amt
            entry = {"asset_class": cls, "amount": _r(amt)}
            if y == first_year:
                entry["symbol"] = sym
            entries.append(entry)
            class_sales.setdefault(key, {})
            class_sales[key][cls] = _r(class_sales[key].get(cls, 0.0) + amt)
        return entries, _r(amount - got)

    month_rows = {m: {"month": m, "cash_start": 0.0, "need": 0.0, "draws": [], "unfunded": [], "other": [],
                      "cash_end": 0.0} for m in months}

    def described(it: Mapping[str, Any]) -> dict[str, Any]:
        """A planned move that is not a draw (Roth conversion, harvest), with its account named."""
        return dict(it, account=label(it["account"]) if it.get("account") else None,
                    reason=_REASONS.get(it["rule"], it["rule"]))
    for i, m in enumerate(months):
        month_rows[m]["need"] = _r(needs[i])
    for y in window_years:
        for i, it in enumerate(scheduled.get(y, [])):
            if it["month"] not in month_rows:
                continue
            if it["type"] == "unfunded":
                month_rows[it["month"]]["unfunded"].append(
                    {"amount": it["unfunded"], "trigger_reason": _TRIGGERS.get(it["trigger"], ""),
                     "flags": list(it["flags"])})
                continue
            if not is_draw(it):
                month_rows[it["month"]]["other"].append(described(it))
                continue
            draw = {k: (_r(v) if k == "amount" else v) for k, v in it.items()}
            draw["account_id"] = it["account"]
            draw["account"] = label(it["account"])
            draw["reason"] = _REASONS.get(it["rule"], it["rule"])
            draw["trigger_reason"] = _TRIGGERS.get(it["trigger"], "")
            if it["type"] in _TAXABLE and (y, it["account"]) in has_events:
                draw["assets"] = lots.get(f"{y}:{i}", [])
                if not lots_cover_draw(it["amount"], draw["assets"]):
                    draw["flags"] = list(draw["flags"]) + ["recorded lot sales do not cover this draw"]
            else:
                draw["assets"], short = sell_from_holdings(y, it["account"], it["amount"])
                if short > 0.005:
                    draw["flags"] = list(draw["flags"]) + ["holdings do not cover this draw"]
            month_rows[it["month"]]["draws"].append(draw)
    cash_now = start_cash
    for m in months:
        mr = month_rows[m]
        mr["cash_start"] = _r(cash_now)
        cash_now = cash_now + sum(d["amount"] for d in mr["draws"] if d["rule"] != "qcd") - mr["need"]
        mr["cash_end"] = _r(cash_now)
    result["months"] = [month_rows[m] for m in months]

    # By year, to the plan's end.
    event_gain: dict[int, float] = {}
    for e in lot_events:
        if e.get("reason", "withdrawal") == "withdrawal":
            event_gain[int(e["year"])] = event_gain.get(int(e["year"]), 0.0) + float(e.get("gain") or 0.0)
    years = []
    for y in sorted(by_year_row):
        planned = _pro(by_year_row[y])
        if y in scheduled:
            sched = {}
            for it in scheduled[y]:
                if is_draw(it):
                    sched[it["account"]] = _r(sched.get(it["account"], 0.0) + it["amount"])
            ytd_part = {a: float((ytd or {}).get(a, 0.0)) for a in planned} if (y == first_year and have_ytd) else {}
            by_id = {a: _r(sched.get(a, 0.0) + ytd_part.get(a, 0.0)) for a in planned}
            by_acct = {label(a): v for a, v in by_id.items()}
            estimate = False
        else:
            by_id = dict(planned)
            by_acct = {label(a): v for a, v in planned.items()}
            estimate = True
            for a, v in planned.items():
                if (holdings.get(a) or {}).get("type") in _TAX_ADVANTAGED:
                    sell_from_holdings(y, a, v)
        by_class: dict[str, float] = {}
        for (yy, a), classes in class_sales.items():
            if yy == y and (holdings.get(a) or {}).get("type") in _TAX_ADVANTAGED:
                for cls, v in classes.items():
                    by_class[cls] = _r(by_class.get(cls, 0.0) + v)
        years.append({"year": y, "by_account": by_acct, "by_account_id": by_id, "by_asset_class": by_class,
                      "realized_gain": _r(event_gain.get(y, 0.0)), "estimate": estimate or y > window_years[-1],
                      "unfunded": _r(sum(it["unfunded"] for it in scheduled.get(y, []) if it["type"] == "unfunded")),
                      "other": [described(it) for it in scheduled.get(y, [])
                                if not is_draw(it) and it["type"] != "unfunded"]})
    result["years"] = years

    notices = [
        "The engine decides the amounts (cascade priority, bracket and IRMAA caps, the reserve floor and RMDs); "
        "this schedule only places them in months.",
        "Owner split: the engine splits each account type between spouses pro-rata by balance. A number you "
        "set in the Withdrawal order editor, or Owner Draw Selection, can change that split. RMD dollars come "
        "from the owner who owes them.",
    ]
    if not have_ytd:
        notices.append("No year-to-date withdrawals are available, so this year shows planned draws only.")
    if (cash or {}).get("balance") is None:
        notices.append("No checking and savings balance was found, so the schedule starts from a cash balance "
                       "of zero and every month with a need draws.")
    if not lot_events:
        notices.append("Lot sales were not recorded in this build, so taxable draws are shown by asset class.")
    if not targets:
        notices.append("No target allocation: tax-advantaged sales are split in proportion to holdings.")
    if floor and settings.get("floor_bucket") not in (None, "cash"):
        notices.append(f"The reserve floor is held in the {settings['floor_bucket']} bucket, not cash.")
    if any(t["reason"] == "look_ahead" for t in triggers):
        notices.append("Some draws come a month early because the next month's need would breach the floor.")
    if any(m["unfunded"] for m in result["months"]):
        notices.append("Some months need more cash than the plan has draws left for that year: "
                       f"{NO_BUDGET_FLAG}. The shortfall is shown in the month.")
    result["notices"] = notices
    return result


def assert_matches_engine(result: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> None:
    """The invariant: scheduled draws per year and account equal ``_account_withdrawals`` within a cent.

    Compares ``years[].by_account_id`` (account ids) with each row. The display-name map
    ``by_account`` must agree with it. Raises ``AssertionError`` on any difference.
    """
    got = {int(y["year"]): y for y in result.get("years", [])}
    assert got, "result has no years"
    want_years = {int(r["year"]) for r in rows}
    assert set(got) == want_years, f"years differ: {sorted(got)} vs {sorted(want_years)}"
    for r in rows:
        y = int(r["year"])
        planned = _pro(r)
        sched = {a: v for a, v in got[y]["by_account_id"].items() if v > 0}
        assert set(planned) == set(sched), f"{y}: accounts differ: {sorted(planned)} vs {sorted(sched)}"
        for a, w in planned.items():
            assert abs(w - sched[a]) <= 0.01, f"{y} {a}: engine {w} vs scheduled {sched[a]}"
        names = got[y]["by_account"]
        assert abs(sum(names.values()) - sum(got[y]["by_account_id"].values())) <= 0.01, f"{y}: names differ"
