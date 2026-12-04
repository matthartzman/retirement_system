"""The facts the Draw Forecast timing rules need, derived from engine rows and parsed plan values.

Pure: plain dicts and lists in and out. No store, clock or file access. Nothing here changes an engine amount.
"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .early_distribution import EMPLOYER_PLAN_TYPES, RULE_OF_55_AGE

ESTIMATED_TAX_MONTHS = (4, 6, 9)          # April, June and September of the tax year
JANUARY = 1                               # the fourth payment, in January of the following year
_IRA_TYPES = ("traditional_ira", "sep_ira")
_STREAM_INCOME_KEYS = ("pension", "h_single_ann", "h_joint_ann", "wife_single_ann", "wife_joint_ann",
                       "h_qlac_ann", "wife_qlac_ann")
_MEMBER_QCD_KEY = {"member_1": "h_qcd_yr", "member_2": "w_qcd_yr"}


def _f(x: Any) -> float:
    return float(x or 0.0)


def estimated_tax(row: Mapping[str, Any], withholding: Sequence[Mapping[str, Any]]) -> float:
    """The year's tax paid by estimated payments (design section 6.1: total tax less withholding).

    Payroll tax and IRMAA are not estimated payments. Income tax on wages is taken as withheld in
    proportion to wages in gross income, and pension or annuity withholding comes off while paying.
    """
    due = _f(row.get("total_tax")) - _f(row.get("payroll_tax")) - _f(row.get("irmaa"))
    gross = _f(row.get("gross_income"))
    if gross > 0:
        due -= max(0.0, due) * min(1.0, _f(row.get("earned")) / gross)
    if any(_f(row.get(k)) > 0 for k in _STREAM_INCOME_KEYS):
        due -= sum(12.0 * _f(s.get("monthly")) for s in withholding
                   if int(row["year"]) >= int(s.get("first_yr") or 0))
    return max(0.0, due)


def _dated_outflows(rows: Sequence[Mapping[str, Any]], withholding: Sequence[Mapping[str, Any]],
                    purchases: Mapping[Any, Mapping[Any, float]]) -> dict[int, dict[int, float]]:
    quarter = {int(r["year"]): round(estimated_tax(r, withholding) / 4.0, 2) for r in rows}
    out: dict[int, dict[int, float]] = {}
    for year, q in quarter.items():
        months = {JANUARY: quarter.get(year - 1, q), **{m: q for m in ESTIMATED_TAX_MONTHS}}
        for m, v in (purchases.get(year) or purchases.get(str(year)) or {}).items():
            months[int(m)] = round(months.get(int(m), 0.0) + _f(v), 2)
        months = {m: v for m, v in months.items() if v > 0}
        if months:
            out[year] = months
    return out


def _qcd_by_account(row: Mapping[str, Any], holdings: Mapping[str, Mapping[str, Any]]) -> dict[str, float]:
    """Each member's QCD laid over the accounts that owe their RMD: IRAs first, in proportion to the RMD."""
    rmd = {str(a): _f(v) for a, v in (row.get("_rmd_by_account") or {}).items() if _f(v) > 0}
    out: dict[str, float] = {}
    for member, key in _MEMBER_QCD_KEY.items():
        left = _f(row.get(key))
        owned = [a for a in rmd if (holdings.get(a) or {}).get("member") == member]
        iras = [a for a in owned if (holdings.get(a) or {}).get("acct_type") in _IRA_TYPES]
        for group in (iras, [a for a in owned if a not in iras]):
            total = sum(rmd[a] for a in group)
            take = min(left, total)
            if take <= 0:
                continue
            for a in group:
                out[a] = round(take * rmd[a] / total, 2)
            left -= take
    return out


def _early_exempt(row: Mapping[str, Any], holdings: Mapping[str, Mapping[str, Any]],
                  exceptions: Mapping[str, Mapping[str, Any]], birth_years: Mapping[str, int]) -> list[str]:
    """Accounts whose pre-tax draws this year carry no early-withdrawal tax (the engine's 72(t) exceptions)."""
    year = int(row["year"])
    pretax: dict[str, dict[str, float]] = {}
    for a, v in (row.get("_account_withdrawals") or {}).items():
        h = holdings.get(a) or {}
        if h.get("type") == "pretax" and _f(v) > 0:
            pretax.setdefault(str(h.get("member")), {})[str(a)] = _f(v)
    out = []
    for member, draws in pretax.items():
        ex = exceptions.get(member) or {}
        disabled = int(ex.get("disability_year") or 0)
        sepp = int(ex.get("sepp_year") or 0)
        covered_by_sepp = bool(sepp and year >= sepp and sum(draws.values()) <= _f(ex.get("sepp_amount")) + 0.005)
        sep = int(ex.get("separation_year") or 0)
        born = birth_years.get(member)
        rule55 = bool(sep and born and year >= sep and sep - int(born) >= RULE_OF_55_AGE)
        for a in draws:
            if ((disabled and year >= disabled) or covered_by_sepp
                    or (rule55 and (holdings.get(a) or {}).get("acct_type") in EMPLOYER_PLAN_TYPES)):
                out.append(a)
    return sorted(out)


def _income_starts(rows: Mapping[int, Mapping[str, Any]],
                   streams: Sequence[Mapping[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    out: dict[int, list[dict[str, Any]]] = {}
    for s in streams:
        row = rows.get(int(s["year"]))
        if row is None or not 1 < int(s["month"]) <= 12:
            continue
        amount = _f(row.get(s["key"])) - (_f(row.get(s["less"])) if s.get("less") else 0.0)
        if amount > 0:
            out.setdefault(int(s["year"]), []).append({"amount": round(amount, 2), "month": int(s["month"])})
    return out


def derive_plan_facts(rows: Sequence[Mapping[str, Any]], lot_events: Sequence[Mapping[str, Any]],
                      holdings: Mapping[str, Mapping[str, Any]], *,
                      withholding: Sequence[Mapping[str, Any]] = (),
                      first_rmd_year: Mapping[str, int] | None = None,
                      exceptions: Mapping[str, Mapping[str, Any]] | None = None,
                      birth_years: Mapping[str, int] | None = None,
                      streams: Sequence[Mapping[str, Any]] = (),
                      retirement: tuple[int, int] | None = None,
                      purchases: Mapping[Any, Mapping[Any, float]] | None = None) -> dict[str, Any]:
    """``plan_facts`` for ``draw_forecast.build_draw_forecast``.

    ``withholding``: pension and annuity streams ``{first_yr, monthly}``. ``first_rmd_year`` and
    ``birth_years``: ``{member: year}``. ``exceptions``: ``{member: {separation_year, disability_year,
    sepp_year, sepp_amount}}``. ``holdings`` entries carry ``type``, ``member`` and ``acct_type``.

    ``streams``: incomes that begin during a year, ``{key (row field), year, month, less?}``; the amount is
    that year's row field. ``retirement``: ``(year, month)`` salary stops; when the row of that year still
    has salary, its need starts in that month.

    Harvest amounts are the dollars sold, by account, from the lot sales. A year with no lot sales falls
    back to the row's total (gain realized or loss harvested) under the account ``""``, and is named in
    ``harvest_basis``. ``purchases``: one-time purchases that name a month, ``{year: {month: dollars}}``;
    a purchase with only a year stays in the even spread.
    """
    rows = sorted(rows, key=lambda r: int(r["year"]))
    harvest: dict[str, dict[int, dict[str, float]]] = {"gain_harvest": {}, "tlh": {}}
    for e in lot_events:
        kind = str(e.get("reason") or "")
        if kind in harvest and _f(e.get("amount")) > 0:
            year = harvest[kind].setdefault(int(e["year"]), {})
            year[str(e["acct"])] = round(year.get(str(e["acct"]), 0.0) + _f(e["amount"]), 2)
    basis: dict[int, list[str]] = {}
    qcd: dict[int, dict[str, float]] = {}
    exempt: dict[int, list[str]] = {}
    for r in rows:
        y = int(r["year"])
        for kind, key in (("gain_harvest", "gain_harvest_realized"), ("tlh", "tlh_harvested_loss")):
            if y not in harvest[kind] and _f(r.get(key)) > 0:
                harvest[kind][y] = {"": round(_f(r.get(key)), 2)}
                basis.setdefault(y, []).append(kind)
        if q := _qcd_by_account(r, holdings):
            qcd[y] = q
        if e := _early_exempt(r, holdings, exceptions or {}, birth_years or {}):
            exempt[y] = e
    by_year = {int(r["year"]): r for r in rows}
    first_need: dict[int, int] = {}
    if retirement and 1 < retirement[1] <= 12 and _f((by_year.get(retirement[0]) or {}).get("earned")) > 0:
        first_need[retirement[0]] = retirement[1]
    return {"dated_outflows": _dated_outflows(rows, withholding, purchases or {}), "qcd": qcd,
            "first_need_month": first_need, "income_starts": _income_starts(by_year, streams),
            "first_rmd_year": dict(first_rmd_year or {}), "early_exempt": exempt,
            "gain_harvest": harvest["gain_harvest"], "tlh": harvest["tlh"], "harvest_basis": basis}
