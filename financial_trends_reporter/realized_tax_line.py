"""Tax on gains realized this year (sales ledger plan 7.2 / 9.4), for the Current Snapshot's tax section and the
daily log's ``tax_estimate``.

It nets the taxable-account sales of the year with ``src.realized_tax`` (carryforwards chained from the
``realized_adjustments`` the user entered) and prices the result with the Planner's own tax functions when its
config is readable: the tax with the gains minus the tax without them, after the standard and senior deductions,
with taxable Social Security recomputed (``realized_tax.incremental_gain_tax``, W3-07). It is a line of its own, apart from "tax on unrealized gains if liquidated": a sold lot has
left holdings, so the two never overlap.

With a current build (``build_basis``, the build's row for the year from ``projections.gain_basis_by_year``) the
gains are priced on the build's own income instead (W3-07 Option B): its ordinary income including IRA draws, RMDs and
conversions, its Social Security and other sale gains, with the ledger gains the build itself seeded taken out so they
are not counted twice. The cascade's projected sales for the year stay below the gains only for the part not yet
realized (projected gain less the gain sold so far, never below zero): sales made are taken to be the plan's draws.

Without the Planner's config the same netting is priced at flat rates. The year's ordinary income is not known to
Trends; ``ordinary_income`` is the income recorded so far this year, so the bracket the gains stack on is a
floor and the figure an estimate. Pure: no I/O."""
from __future__ import annotations

from datetime import date
from typing import Any, Iterable, Mapping

DEFAULT_ORDINARY_RATE = 0.25
DEFAULT_LTCG_RATE = 0.15


def ledger_rows(sales: Iterable[Mapping[str, Any]]) -> tuple[list[dict[str, Any]], int]:
    """(rows for ``net_realized_by_year``, taxable confirmed sales left out for want of a holding period)."""
    rows, unknown = [], 0
    for s in sales:
        if s.get("status", "confirmed") != "confirmed" or s.get("tax_class", "taxable") != "taxable" or s.get("gain") is None:
            continue
        term = s.get("holding_period")
        if term not in ("short", "long"):
            unknown += 1
            continue
        rows.append({"tax_year": int(str(s["sale_date"])[:4]), "term": term, "gain": s["gain"], "tax_class": "taxable"})
    return rows, unknown


def line(cfg: Mapping[str, Any] | None, sales: Iterable[Mapping[str, Any]], adjustments: Iterable[Mapping[str, Any]] | None,
         today: date, *, ordinary_income: float = 0.0, ordinary_rate: float = DEFAULT_ORDINARY_RATE,
         ltcg_rate: float = DEFAULT_LTCG_RATE, build_basis: Mapping[str, Any] | None = None) -> dict[str, Any]:
    from src.realized_income_stack import plan_income_stack
    from src.realized_tax import incremental_gain_tax, net_realized_by_year   # the engine's tax code loads on first use

    year = today.year
    rows, unknown = ledger_rows(sales)
    by_year = {int(a["tax_year"]): a for a in adjustments or []}
    filing = str((cfg or {}).get("filing_status", "MFJ") or "MFJ")
    netting = net_realized_by_year(rows, by_year, filing).get(year)
    if netting is None:   # nothing sold this year and no carryforward entered
        netting = {"net_st": 0.0, "net_lt": 0.0, "ordinary_offset": 0.0, "carryforward_st": 0.0, "carryforward_lt": 0.0,
                   "gain_to_tax_ordinary": 0.0, "gain_to_tax_ltcg": 0.0}
    parts, method, income, stack, basis_used = None, "flat", ordinary_income, None, None
    if cfg and build_basis:
        try:
            over_65 = plan_income_stack(cfg, year)["n_over_65"]   # the income itself comes from the build
            sold = sum(r["gain"] for r in rows if r["tax_year"] == year)
            remaining = max(0.0, float(build_basis.get("projected_sale_gain") or 0.0) - max(0.0, sold))
            basis_used = {"ordinary_other": float(build_basis.get("ordinary_other") or 0.0),
                          "social_security": float(build_basis.get("social_security") or 0.0),
                          "ltcg_other": float(build_basis.get("ltcg_other") or 0.0),
                          "projected_sale_gain": float(build_basis.get("projected_sale_gain") or 0.0),
                          "projected_sale_gain_remaining": remaining,
                          "ledger_ordinary_seeded": float(build_basis.get("ledger_ordinary_seeded") or 0.0),
                          "ledger_ltcg_seeded": float(build_basis.get("ledger_ltcg_seeded") or 0.0)}
            override = (by_year.get(year) or {}).get("state_rate_override")
            parts = incremental_gain_tax(cfg, netting, year=year, other_income=basis_used["ordinary_other"],
                                         social_security=basis_used["social_security"], n_over_65=over_65,
                                         base_ltcg=basis_used["ltcg_other"] + remaining, state_rate_override=override)
            method = "planner_build"
            income = basis_used["ordinary_other"]
        except Exception:  # noqa: BLE001 - a malformed basis falls back to the income stack below
            parts, basis_used = None, None
    if cfg and parts is None:
        try:
            # The gains stack on the year's whole income: the larger of what is recorded so far and the plan's own figure.
            # Recorded income above the plan's is taken to hold the plan's taxable Social Security too.
            stack = plan_income_stack(cfg, year)
            income = max(float(ordinary_income), stack["ordinary_income"])
            override = (by_year.get(year) or {}).get("state_rate_override")
            parts = incremental_gain_tax(cfg, netting, year=year, other_income=income - stack["social_security_taxable"],
                                         social_security=stack["social_security"], n_over_65=stack["n_over_65"],
                                         state_rate_override=override)
            method = "planner"
        except Exception:  # noqa: BLE001 - a partial plan must not take the page or the log down
            parts, income, stack = None, ordinary_income, None
    if parts is None:
        ordinary = netting["gain_to_tax_ordinary"] * ordinary_rate - netting["ordinary_offset"] * ordinary_rate
        ltcg = netting["gain_to_tax_ltcg"] * ltcg_rate
        parts = {"ordinary_tax": ordinary, "ltcg_tax": ltcg, "niit": 0.0, "state_tax": 0.0, "total": ordinary + ltcg}
    return {"method": method, "tax_year": year,
            "st_gain": round(sum(r["gain"] for r in rows if r["tax_year"] == year and r["term"] == "short"), 2),
            "lt_gain": round(sum(r["gain"] for r in rows if r["tax_year"] == year and r["term"] == "long"), 2),
            "carryforward_st": round(netting["carryforward_st"], 2), "carryforward_lt": round(netting["carryforward_lt"], 2),
            "ordinary_offset": round(netting["ordinary_offset"], 2),
            **{k: round(parts[k], 2) for k in ("ordinary_tax", "ltcg_tax", "niit", "state_tax", "total")},
            "unknown_term": {"count": unknown},
            "label": f"Tax on gains realized in {year}", "ordinary_income": round(income, 2) if method in ("planner", "planner_build") else None,
            "income_components": ({k: stack[k] for k in ("earned", "pension", "annuity", "rental", "social_security", "social_security_taxable")}
                                  if stack else None),
            "build_basis": {k: round(v, 2) for k, v in basis_used.items()} if basis_used else None,
            "income_note": BUILD_NOTE if basis_used else (stack["label"] if stack else None)}


BUILD_NOTE = ("Estimate: gains are stacked on the latest build's income for the year, including retirement withdrawals, "
              "conversions and the plan's sales not yet made, after the standard and senior deductions.")
