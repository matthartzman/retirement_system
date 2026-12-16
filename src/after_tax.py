"""After-tax terminal value helpers.

These helpers estimate embedded taxes that have not yet been paid by the end of
projection.  They are intentionally conservative and auditable: ordinary tax on
remaining pre-tax retirement accounts is modeled separately from deferred long-
term capital-gains tax on remaining taxable brokerage assets.
"""
from __future__ import annotations

from typing import Any, Mapping, Dict, Tuple

from .lot_growth import lot_price

from .core import (
    ltcg_tax_on_gain, niit_tax, state_income_tax, illinois_estate_tax, state_estate_tax,
    indexed_federal_estate_exemption, resolved_state_estate_exemption, state_for_year,
    estate_exemption_dsue_kwargs,
    federal_cst_exclusion,
)


def _f(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or value == "":
            return default
        return float(value)
    except Exception:
        return default


def _terminal_account_balance(terminal: Mapping[str, Any], account_id: str) -> float:
    return max(0.0, _f(terminal.get(account_id), 0.0))


# Historical flat ordinary-income assumption for inherited pre-tax balances.
# Item 4.3 replaces this constant as the *default* with a bracket-derived
# effective rate; an equal value in config is therefore treated as "use the
# derived default", while any other value is honored as a deliberate override.
FLAT_HEIR_ORDINARY_RATE = 0.24


def _normalize_rate(value: Any, default: float = 0.24) -> float:
    r = _f(value, default)
    if abs(r) > 1:
        r = r / 100.0
    return max(0.0, min(1.0, r))


def _heir_filing_status(c: Mapping[str, Any]) -> str:
    filing = str(c.get("roth_heir_filing_status", "Single") or "Single").strip()
    return filing if filing in ("Single", "MFJ", "HOH", "MFS") else "Single"


#: Default heir other taxable income (plan-start dollars): a high-earning
#: working-age household income ($200k today), so an inherited IRA is not assumed to be the
#: heir's only income (FIN-012).
DEFAULT_HEIR_OTHER_TAXABLE_INCOME = 200000.0


def heir_other_taxable_income(c: Mapping[str, Any]) -> float:
    """Heir's other taxable income (plan-start dollars); blank -> default, 0 is honored."""
    raw = c.get("roth_heir_other_taxable_income")
    if raw is None or (isinstance(raw, str) and raw.strip() == ""):
        return DEFAULT_HEIR_OTHER_TAXABLE_INCOME
    return max(0.0, _f(raw, DEFAULT_HEIR_OTHER_TAXABLE_INCOME))


def _is_flat_default(value: Any) -> bool:
    """True when a configured rate is absent or equals the historical flat 24%.

    Only in that case is the bracket-derived effective rate substituted; a user
    who set any other value keeps it (an explicit override is honored).
    """
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return True
    return abs(_normalize_rate(value) - FLAT_HEIR_ORDINARY_RATE) < 1e-6


def effective_heir_ten_year_rate(c: Mapping[str, Any], pretax_balance: Any,
                                 terminal_year: Any = None) -> float:
    """Effective ordinary tax rate an heir pays on an inherited pre-tax balance.

    Item 4.3 (SECURE Act 10-year rule, level-distribution simplification): the
    terminal pre-tax balance is spread evenly over 10 years (no growth), each
    annual slice is taxed as the heir's only ordinary income at the assumed heir
    filing status, and the ten years of federal tax are summed and divided by
    the total balance. Bracket-filling makes this rate rise with the balance: a
    small IRA's slices stay in low brackets (effective rate below 24%) while a
    large IRA's slices push into higher brackets (effective rate above 24%) --
    exactly the sensitivity a flat constant cannot express. Brackets inflate to
    each distribution year via the plan's bracket inflator, so the rate is
    consistent with the nominal terminal balance it is applied to.
    """
    from .core import compute_fed_tax

    bal = max(0.0, _f(pretax_balance, 0.0))
    if bal <= 0:
        return 0.0
    filing = _heir_filing_status(c)
    brk_inf = _f(c.get("brk_inf", 0.0), 0.0)
    if terminal_year is None:
        terminal_year = c.get("plan_end", c.get("plan_start", 0))
    year0 = int(_f(terminal_year, 0.0))
    annual = bal / 10.0
    # WI-309 / FIN-012: each slice stacks on the heir's other taxable income
    # (household input, plan-start dollars, grown with the bracket inflator to
    # the distribution year) via _slice_ordinary_tax, instead of being taxed
    # as the heir's sole income. A baseline of 0 reproduces the old behavior.
    baseline = heir_other_taxable_income(c)
    plan_start = int(_f(c.get("plan_start", year0), year0))
    total_tax = sum(
        _slice_ordinary_tax(annual, baseline * (1.0 + brk_inf) ** max(0, year0 + i - plan_start),
                            year0 + i, filing, brk_inf, "")
        for i in range(10))
    return max(0.0, min(1.0, total_tax / bal))


def hsa_terminal_tax(c: Mapping[str, Any], hsa_balance: Any,
                     terminal_year: Any = None) -> float:
    """Federal tax due on an HSA balance left at death, in dollars.

    A spouse beneficiary inherits the account AS an HSA -- fully tax-free, no
    event. Any other beneficiary is the cliff: the account ceases to be an HSA
    on the date of death and its entire fair-market value is ordinary income to
    the beneficiary IN THAT SINGLE YEAR. No SECURE 10-year stretch, no basis,
    no step-up.

    ``effective_heir_ten_year_rate`` is deliberately NOT reused. Its whole
    premise is spreading the balance across ten bracket-filling slices, and
    that spreading is precisely the relief an inherited HSA does not receive.
    Reusing it would understate this tax badly on large balances.
    """
    from .core import compute_fed_tax

    beneficiary = str(c.get("hsa_beneficiary_type", "spouse") or "spouse").strip().lower()
    if beneficiary in ("spouse", "charity"):
        return 0.0

    bal = max(0.0, _f(hsa_balance, 0.0))
    if bal <= 0:
        return 0.0

    filing = _heir_filing_status(c)
    brk_inf = _f(c.get("brk_inf", 0.0), 0.0)
    if terminal_year is None:
        terminal_year = c.get("plan_end", c.get("plan_start", 0))
    year0 = int(_f(terminal_year, 0.0))
    # Stack the lump on the heir's other taxable income (same assumption, and
    # same growth to the death year, as effective_heir_ten_year_rate) so the
    # cliff is priced as the heir's marginal tax, not as their only income.
    plan_start = int(_f(c.get("plan_start", year0), year0))
    base = heir_other_taxable_income(c) * (1.0 + brk_inf) ** max(0, year0 - plan_start)
    return max(0.0, compute_fed_tax(base + bal, year0, filing, brk_inf)
               - compute_fed_tax(base, year0, filing, brk_inf))


# Item 3.3 (F4): SECURE Act eligible-designated-beneficiary categories that
# take their own life-expectancy stretch instead of the 10-year rule (the
# spouse category is deliberately absent -- per_beneficiary_ten_year_drawdown
# only ever runs after the SECOND death, and spousal rollover at the FIRST
# death already consolidates every retirement account under the survivor's
# own owner_idx, so any beneficiary named here is never the decedent's
# spouse by construction).
EDB_BENEFICIARY_CLASSES = frozenset({
    "EDB_MINOR_CHILD", "EDB_DISABLED", "EDB_CHRONICALLY_ILL",
    "EDB_NOT_MORE_THAN_10_YEARS_YOUNGER",
})

# Chosen deliberately over a real IRS Single Life Expectancy Table: this
# codebase carries no beneficiary date-of-birth input anywhere (only the new,
# optional per-account beneficiary_age), and the existing 10-year-rule
# schedule below already approximates around that same gap with a declining
# divisor rather than a real per-age table. A flat default stretch, nudged by
# beneficiary_age when given, is the same order of approximation, clearly
# labeled rather than presented as table-accurate. The minor-child EDB
# category's real-law transition to the 10-year rule at age of majority (21)
# is NOT modeled here -- a documented simplification, not an oversight.
DEFAULT_EDB_STRETCH_YEARS = 20


def _edb_stretch_years(beneficiary_age: Any) -> int:
    age = int(_f(beneficiary_age, 0.0))
    if age <= 0:
        return DEFAULT_EDB_STRETCH_YEARS
    return max(10, min(40, 90 - age))


def _account_stretch_schedule(balance: float, years: int, annual_growth_rate: float = 0.0) -> list:
    """Item 3.3: N-year declining-divisor distribution for an EDB's own
    life-expectancy stretch, generalizing _account_ten_year_schedule's
    RBD-reached branch below. Unlike the 10-year rule (which allows full
    deferral to year 10 when the decedent had not yet reached RBD), an EDB
    beneficiary owes annual required distributions over their own life
    expectancy regardless of the decedent's RBD status, so this schedule
    (unlike the 10-year one) does not have a no-annual-RMD branch.
    """
    remaining = max(0.0, balance)
    years = max(0, int(years))
    if remaining <= 0 or years <= 0:
        return [0.0] * years
    growth = max(-0.99, float(annual_growth_rate or 0.0))
    schedule = []
    for divisor in range(years, 0, -1):
        remaining *= (1.0 + growth)
        slice_amt = remaining / divisor
        schedule.append(slice_amt)
        remaining -= slice_amt
    return schedule


def _slice_ordinary_tax(slice_amt: float, baseline_income: float, year: int, filing: str,
                        brk_inf: float, state: str) -> float:
    """Item 3.3 (F4): marginal federal + state ordinary tax on one
    distribution slice, stacked on top of the heir's own baseline income
    (default 0.0, matching the prior "heir's only income" behavior) rather
    than taxing the slice as if it were the heir's sole income.
    """
    from .core import compute_fed_tax

    if slice_amt <= 0:
        return 0.0
    baseline = max(0.0, _f(baseline_income, 0.0))
    fed_with = compute_fed_tax(baseline + slice_amt, year, filing, brk_inf)
    fed_without = compute_fed_tax(baseline, year, filing, brk_inf) if baseline > 0 else 0.0
    tax = max(0.0, fed_with - fed_without)
    state = str(state or "").strip()
    if state:
        try:
            st_with = state_income_tax(state, 0.0, 0.0, 0.0, baseline + slice_amt, 0.0, 0.0,
                                        year, age_over_65=False, filing=filing, brk_inf=brk_inf)
            st_without = state_income_tax(state, 0.0, 0.0, 0.0, baseline, 0.0, 0.0,
                                           year, age_over_65=False, filing=filing, brk_inf=brk_inf) if baseline > 0 else 0.0
            tax += max(0.0, st_with - st_without)
        except Exception:
            # Item F5: only 13 states have a supported state_income_tax table;
            # an heir's state outside that set (or blank/misconfigured) falls
            # back to federal-only rather than raising out of a
            # scenario-sensitivity report.
            pass
    return tax


def _account_ten_year_schedule(balance: float, decedent_reached_rbd: bool, annual_growth_rate: float = 0.0) -> list:
    """Item 4.9 (P5 phase 2): ten annual distribution amounts for one inherited
    pre-tax account.

    If the decedent had not yet reached their Required Beginning Date, no
    annual distribution is required before year 10 -- modeled as phase 1's
    flat, no-growth 1/10th-per-year schedule (the heir may choose to spread
    it; full deferral to year 10 is also permitted but would understate
    typical practice), kept consistent with effective_heir_ten_year_rate.

    If the decedent HAD reached RBD, the SECURE Act 10-year rule also
    requires annual RMDs in years 1-9 (Notice 2022-53 / final regs) --
    approximated here with a declining divisor (10, 9, 8, ..., 1) applied to
    the balance *after* growing it one year, since this codebase does not
    carry an IRS Single Life Expectancy Table to compute the real
    per-beneficiary-age divisor. Growth matters here specifically: against a
    level (no-growth) balance, a declining-divisor schedule is mathematically
    identical to phase 1's flat schedule (dividing a balance that shrinks by
    exactly 1/divisor each year by a divisor that also shrinks by 1 each year
    always yields the same constant slice) -- annual_growth_rate is what
    makes the RBD-reached schedule genuinely front-load smaller and
    back-load larger distributions, matching how a real inherited-IRA RMD
    schedule behaves. Either way the account is fully depleted by year 10
    (dividing by a final divisor of 1 always empties whatever remains).
    """
    remaining = max(0.0, balance)
    if remaining <= 0:
        return [0.0] * 10
    if not decedent_reached_rbd:
        return [remaining / 10.0] * 10
    growth = max(-0.99, float(annual_growth_rate or 0.0))
    schedule = []
    for divisor in range(10, 0, -1):
        remaining *= (1.0 + growth)
        slice_amt = remaining / divisor
        schedule.append(slice_amt)
        remaining -= slice_amt
    return schedule


def per_beneficiary_ten_year_drawdown(c: Mapping[str, Any], rows: list) -> Dict[str, Any]:
    """Item 4.9 (P5 phase 2): per-beneficiary 10-year drawdown of inherited
    pre-tax/Roth accounts, reporting after-tax inheritance per beneficiary.

    Requires item 4.7's account_titling (primary_beneficiary per account) and
    a per-account balance snapshot at the second-death year (see
    deterministic_engine.py's ``row['_account_balances']``, captured only at
    the two possible death years and the final row). Returns an empty result
    (not an error) when either input is unavailable -- e.g. no account_titling
    on file, or the second death falls outside the projected rows -- since
    this is a scenario-sensitivity report layered on top of the projection,
    not something the projection depends on.

    Explicitly labeled scenario sensitivity, never prediction: it depends on
    an assumed heir filing status, a simplified no-growth 10-year schedule,
    and (for RBD-reached decedents) an approximated declining-divisor RMD in
    place of the real IRS Single Life Expectancy Table.

    Item 3.3 (F4): a per-account ``beneficiary_class`` of one of
    ``EDB_BENEFICIARY_CLASSES`` switches that account to its own
    life-expectancy stretch (``_account_stretch_schedule``) instead of the
    10-year rule. When the account has no explicit ``beneficiary_class`` AND
    the household's ``qss_dependent`` flag (Household, survivor_has_dependent
    -- the one existing signal this codebase already carries for "there is a
    dependent child") is set, the class is inferred as EDB_MINOR_CHILD rather
    than defaulting to DESIGNATED/10-year-rule; an explicit beneficiary_class
    always overrides this inference. Each slice's tax now stacks on the
    account's configured ``beneficiary_baseline_income`` (default 0.0, i.e.
    unchanged "heir's only income" behavior) and adds state tax when
    ``beneficiary_state`` names one of the 13 states this codebase supports
    (default '', federal-only, unchanged).
    """
    h_death_yr = int(_f(c.get("h_death_yr"), 0.0))
    w_death_yr = int(_f(c.get("w_death_yr"), 0.0))
    second_death_yr = max(h_death_yr, w_death_yr)
    if second_death_yr <= 0:
        return {"available": False, "reason": "no second-death year on file", "beneficiaries": []}

    terminal_row = next((r for r in rows if int(r.get("year", -1)) == second_death_yr), None)
    if terminal_row is None or not terminal_row.get("_account_balances"):
        return {"available": False, "reason": "no account-balance snapshot at the second-death year", "beneficiaries": []}
    account_balances = terminal_row["_account_balances"]

    account_titling = c.get("account_titling") or {}
    registry = c.get("account_registry") or []
    if not account_titling or not registry:
        return {"available": False, "reason": "no account_titling on file (item 4.7)", "beneficiaries": []}

    # By the second death, spousal rollover at the first death has already
    # consolidated every retirement account under the second-to-die's own
    # owner_idx (apply_death_transition rolls pre_tax/roth accounts to the
    # survivor at first death; only at second death do they stay in place,
    # "inherited by beneficiaries"), so one RBD determination covers every
    # remaining retirement account.
    second_to_die_is_h = h_death_yr >= w_death_yr
    dob_yr = _f(c.get("h_dob_yr" if second_to_die_is_h else "w_dob_yr"), 0.0)
    rmd_start_age = _f(c.get("h_rmd_start_age" if second_to_die_is_h else "w_rmd_start_age",
                             c.get("rmd_start_age", 75)), 75.0)
    decedent_reached_rbd = dob_yr > 0 and (second_death_yr - dob_yr) >= rmd_start_age

    filing = _heir_filing_status(c)
    brk_inf = _f(c.get("brk_inf", 0.0), 0.0)
    by_beneficiary: Dict[str, Dict[str, Any]] = {}
    for acct in registry:
        aid = acct.get("id")
        if acct.get("tax") not in ("pre_tax", "roth"):
            continue
        titling = account_titling.get(aid)
        if not titling:
            continue
        beneficiary = str(titling.get("primary_beneficiary") or "").strip()
        if not beneficiary:
            continue
        balance = max(0.0, _f(account_balances.get(aid), 0.0))
        if balance <= 0:
            continue
        is_roth = acct.get("tax") == "roth"
        growth = _f(c.get("ret", 0.0), 0.0)
        beneficiary_class = str(titling.get("beneficiary_class", "") or "").strip().upper()
        class_was_inferred = False
        if not beneficiary_class and c.get("qss_dependent"):
            # Item 3.3 (F4) acceptance criterion: "beneficiary class defaults
            # to the class inferred from existing beneficiary/titling data
            # where present" -- an explicit '' default that always fell back
            # to DESIGNATED (the 10-year rule) was rejected by the review
            # ("'existing plans unchanged' is explicitly not the acceptance
            # criterion for the class field"). qss_dependent (Household,
            # survivor_has_dependent) is the one existing household-level
            # signal this codebase already carries for "there is a minor/
            # dependent child" (it already gates the QSS filing-status
            # extension in planning_engines.py); a household that set it
            # true, with no explicit beneficiary_class on this account,
            # is treated as EDB_MINOR_CHILD rather than silently staying
            # DESIGNATED. An explicit beneficiary_class value on the account
            # always wins over this inference.
            beneficiary_class = "EDB_MINOR_CHILD"
            class_was_inferred = True
        is_edb = beneficiary_class in EDB_BENEFICIARY_CLASSES
        if is_edb:
            stretch_years = _edb_stretch_years(titling.get("beneficiary_age"))
            schedule = _account_stretch_schedule(balance, stretch_years, annual_growth_rate=growth)
        else:
            schedule = _account_ten_year_schedule(
                balance, decedent_reached_rbd and not is_roth, annual_growth_rate=growth,
            )
        baseline_income = _f(titling.get("beneficiary_baseline_income"), 0.0)
        beneficiary_state = str(titling.get("beneficiary_state", "") or "").strip()
        after_tax_total = 0.0
        pretax_total_tax = 0.0
        for i, slice_amt in enumerate(schedule):
            if is_roth or slice_amt <= 0:
                after_tax_total += slice_amt
                continue
            tax = _slice_ordinary_tax(slice_amt, baseline_income, second_death_yr + i, filing, brk_inf, beneficiary_state)
            pretax_total_tax += tax
            after_tax_total += slice_amt - tax

        entry = by_beneficiary.setdefault(beneficiary, {
            "beneficiary": beneficiary, "accounts": [], "gross_total": 0.0,
            "after_tax_total": 0.0, "total_tax": 0.0,
        })
        entry["accounts"].append({
            "account_id": aid,
            "label": acct.get("label") or aid,
            "tax_type": acct.get("tax"),
            "terminal_balance": balance,
            "beneficiary_class": beneficiary_class or "DESIGNATED",
            "class_was_inferred": class_was_inferred,
            "decedent_reached_rbd": bool(decedent_reached_rbd and not is_roth) if not is_edb else False,
            "annual_schedule": schedule,
            "after_tax_total": after_tax_total,
            "total_tax": pretax_total_tax,
        })
        entry["gross_total"] += balance
        entry["after_tax_total"] += after_tax_total
        entry["total_tax"] += pretax_total_tax

    return {
        "available": bool(by_beneficiary),
        "second_death_year": second_death_yr,
        "decedent_reached_rbd": decedent_reached_rbd,
        "heir_filing_status": filing,
        "beneficiaries": sorted(by_beneficiary.values(), key=lambda e: -e["gross_total"]),
    }


def resolve_terminal_pretax_rate(c: Mapping[str, Any], pretax_balance: Any,
                                 terminal_year: Any = None) -> float:
    """Rate for the terminal pre-tax deferred-tax haircut: user override else derived."""
    configured = c.get("roth_optimize_terminal_tax_rate", c.get("roth_target_rate"))
    if not _is_flat_default(configured):
        return _normalize_rate(configured)
    return effective_heir_ten_year_rate(c, pretax_balance, terminal_year)


def resolve_heir_ordinary_rate(c: Mapping[str, Any], pretax_balance: Any,
                               terminal_year: Any = None) -> float:
    """Heir ordinary-income rate for legacy scoring: user override else derived."""
    configured = c.get("roth_heir_ordinary_tax_rate_assumption")
    if not _is_flat_default(configured):
        return _normalize_rate(configured)
    return effective_heir_ten_year_rate(c, pretax_balance, terminal_year)


def estimate_terminal_pretax_deferred_tax(c: Mapping[str, Any], terminal: Mapping[str, Any]) -> Dict[str, float]:
    """Estimate deferred ordinary-income tax on remaining pre-tax retirement assets.

    The haircut rate is no longer a flat 24% constant: unless the user set an
    explicit ``roth_optimize_terminal_pretax_tax_rate``, it is derived from the
    terminal pre-tax balance via the SECURE Act 10-year-rule level distribution
    (see :func:`effective_heir_ten_year_rate`).
    """
    terminal_pretax = max(0.0, _f(terminal.get("pretax_nw"), 0.0))
    terminal_year = terminal.get("year", c.get("plan_end", c.get("plan_start", 0)))
    rate = resolve_terminal_pretax_rate(c, terminal_pretax, terminal_year)
    tax = terminal_pretax * rate
    return {
        "terminal_pretax_nw": terminal_pretax,
        "terminal_pretax_deferred_tax_rate": rate,
        "terminal_deferred_pretax_tax": tax,
    }


def estimate_terminal_hsa_deferred_tax(c: Mapping[str, Any],
                                       terminal: Mapping[str, Any]) -> Dict[str, float]:
    """Deferred tax embedded in a terminal HSA balance.

    Mirrors estimate_terminal_pretax_deferred_tax's shape so callers can treat
    the two the same way. Until this existed, hsa_nw flowed into after-tax
    terminal net worth at 100 cents on the dollar -- which made an HSA a
    strictly dominant asset and any drawdown optimizer's answer "never
    withdraw."
    """
    hsa_nw = max(0.0, _f(terminal.get("hsa_nw"), 0.0))
    return {
        "terminal_hsa_nw": hsa_nw,
        "hsa_deferred_tax": hsa_terminal_tax(c, hsa_nw),
    }


def _lot_mv_basis_for_account(c: Mapping[str, Any], account_id: str, year: int = 0) -> Tuple[float, float]:
    """Return remaining lot market value (at ``year``'s grown price; 0 = today) and basis for an account.

    The projection's LotEngine mutates quantities and basis when taxable lots are
    sold.  Cash sub-balances and basis-free dollars are not lots, so terminal
    balances may not equal lot market value.  We therefore use the residual lot
    basis ratio and apply that ratio to terminal balances.
    """
    lot_engine = c.get("lot_engine")
    if not lot_engine or not getattr(lot_engine, "lots", None):
        return 0.0, 0.0
    lots_by_symbol = (getattr(lot_engine, "lots", {}) or {}).get(account_id, {}) or {}
    prices = getattr(lot_engine, "prices", {}) or {}
    mv = 0.0
    basis = 0.0
    for sym, lots in lots_by_symbol.items():
        sym_u = str(sym or "").strip().upper()
        for lot in list(lots or []):
            qty = max(0.0, _f(getattr(lot, "qty", 0.0), 0.0))
            lot_basis = max(0.0, _f(getattr(lot, "cost_basis", 0.0), 0.0))
            price = lot_price(lot_engine, account_id, sym, year or None)
            if price <= 0 and qty > 0 and not prices.get(sym_u, prices.get(sym)):
                price = lot_basis / qty if lot_basis > 0 else 0.0
            mv += qty * max(0.0, price)
            basis += lot_basis
    return mv, basis


def _step_up_regime(c: Mapping[str, Any]) -> str:
    return str(c.get("basis_step_up_property_regime", "COMMON_LAW") or "COMMON_LAW").strip().upper()


def _second_death_step_fraction(c: Mapping[str, Any]) -> float:
    """Fraction of household taxable gain stepped up when the *last* member dies.

    At the second death the entire estate belongs to the decedent, so §1014
    steps up the full basis under both common-law and community-property
    regimes.  A HALF_STEP_UP configuration only steps up half.  Mirrors
    planning_engines._basis_step_fraction_for_death(first_death=False).
    """
    return 0.5 if _step_up_regime(c) == "HALF_STEP_UP" else 1.0


def _first_death_step_fraction(c: Mapping[str, Any]) -> float:
    """Household-level taxable-gain fraction stepped up at the *first* death.

    Only the decedent's share steps up in common law (~50% of jointly-held
    assets), while community-property (and explicit FULL_STEP_UP) regimes step
    up both spouses' halves — the classic double step-up the projection already
    models at first death (see planning_engines.apply_death_transition, which
    steps up the survivor's taxable accounts in full under those regimes).
    """
    regime = _step_up_regime(c)
    if regime in {"COMMUNITY_PROPERTY", "FULL_STEP_UP"}:
        return 1.0
    if regime == "HALF_STEP_UP":
        return 0.25  # half of the decedent's ~50% share
    return 0.5  # common law: decedent's ~50% share only


def _terminal_step_up_case(c: Mapping[str, Any], terminal: Mapping[str, Any]):
    """Classify the terminal year against the household death timeline.

    Returns (case, stepped_fraction, note):
      - 'second_death' — both members are dead by the terminal year: the full
        estate receives a §1014 step-up (scaled by regime).
      - 'first_death'  — the terminal year is at/after the first death but a
        survivor is still alive (or the horizon ends before the second death):
        only the decedent's share steps up; the survivor's share retains its
        deferred gain.
      - 'both_alive'   — the horizon ends before any death: no step-up occurs,
        the deferred gain is retained in full.
    ``stepped_fraction`` is 0.0 whenever basis_step_up_at_death is disabled.
    """
    if not bool(c.get("basis_step_up_at_death", True)):
        return "both_alive", 0.0, "basis step-up at death disabled — deferred gain retained in full"

    h_death = int(_f(c.get("h_death_yr"), 0.0))
    w_death = int(_f(c.get("w_death_yr"), 0.0))
    members = c.get("members", []) or []
    hh_size = int(_f(c.get("household_size", len(members)), 0.0))
    term_year = int(_f(terminal.get("year", c.get("plan_end", c.get("plan_start", 0))), 0.0))

    deaths = [d for d in (h_death, w_death) if d > 0]
    second_death = max(deaths) if deaths else 0
    first_death = min(deaths) if deaths else 0
    # A single-member household carries a synthetic spouse whose "death year" is
    # in the past; that is not a real first death, so the member's own death is
    # both the first and the (terminal) second death.
    if hh_size <= 1:
        first_death = second_death

    if second_death and term_year >= second_death:
        return ("second_death", _second_death_step_fraction(c),
                "terminal year is the second death — full §1014 step-up on the whole estate")
    if first_death and term_year >= first_death:
        return ("first_death", _first_death_step_fraction(c),
                "one member survives the terminal year — only the decedent's share steps up; "
                "the survivor's share retains its deferred gain")
    return ("both_alive", 0.0,
            "horizon ends with both members alive — deferred gain retained (no step-up)")


def estimate_terminal_taxable_deferred_cap_gain_tax(c: Mapping[str, Any], terminal: Mapping[str, Any]) -> Dict[str, float]:
    """Estimate deferred tax on unrealized gains in taxable brokerage accounts.

    Uses residual lot basis when available.  If lot data is unavailable, falls
    back to the model's trust_gain_fraction, matching the projection's taxable
    withdrawal fallback.  The deferred tax estimate includes federal LTCG tax,
    NIIT when enabled, and incremental state tax on taxable investment gains.

    §1014 step-up in basis at death is applied to the *gross* embedded gain
    before any tax is computed, branching on whether the terminal year lands at
    the second death (full step-up), after the first death with a survivor still
    alive (decedent's share only), or before any death (no step-up).  Taxing the
    full gain as if there were no step-up — while the same codebase grants the
    step-up during life — over-states the terminal tax drag and, because this
    metric dominates the Roth-conversion objective, systematically inflates the
    recommended conversions.
    """
    taxable_ids = list(c.get("taxable_ids") or [])
    terminal_taxable = sum(_terminal_account_balance(terminal, aid) for aid in taxable_ids)
    if terminal_taxable <= 0:
        terminal_taxable = max(0.0, _f(terminal.get("trust_nw"), 0.0))
    fallback_gain_fraction = max(0.0, min(1.0, _f(c.get("trust_gain_fraction"), 0.50)))

    taxable_basis = 0.0
    unrealized_gain = 0.0
    lot_covered_balance = 0.0
    fallback_balance = 0.0

    # The terminal balance is end of year: value the lots at the price after that year's growth.
    end_year = int(_f(terminal.get("year", c.get("plan_end", c.get("plan_start", 0))), 0))
    for aid in taxable_ids:
        bal = _terminal_account_balance(terminal, aid)
        if bal <= 0:
            continue
        lot_mv, lot_basis = _lot_mv_basis_for_account(c, aid, end_year + 1 if end_year else 0)
        if lot_mv > 0:
            # Apply the residual basis ratio to terminal balance: the balance also
            # holds cash and basis-free dollars that are not lots.
            basis_ratio = lot_basis / lot_mv if lot_mv > 0 else 0.0
            basis_est = max(0.0, bal * basis_ratio)
            taxable_basis += basis_est
            unrealized_gain += max(0.0, bal - basis_est)
            lot_covered_balance += bal
        else:
            fallback_balance += bal
            gain_est = bal * fallback_gain_fraction
            unrealized_gain += gain_est
            taxable_basis += max(0.0, bal - gain_est)

    # If terminal trust_nw was populated but account-level taxable IDs were not,
    # still make the deferred gain assumption explicit.
    if terminal_taxable > 0 and lot_covered_balance + fallback_balance <= 0:
        fallback_balance = terminal_taxable
        unrealized_gain = terminal_taxable * fallback_gain_fraction
        taxable_basis = max(0.0, terminal_taxable - unrealized_gain)

    # §1014 step-up: the gain accumulated above is the *gross* embedded gain.
    # Eliminate the stepped-up portion before computing any tax, so the terminal
    # metric is coherent with the step-up the projection grants during life.
    gross_unrealized_gain = unrealized_gain
    step_case, step_fraction, step_note = _terminal_step_up_case(c, terminal)
    step_fraction = max(0.0, min(1.0, step_fraction))
    stepped_up_gain = gross_unrealized_gain * step_fraction
    retained_gain = max(0.0, gross_unrealized_gain - stepped_up_gain)
    # Assumed basis a reader can audit: original cost basis plus the portion of
    # the embedded gain that the step-up lifts into basis.
    assumed_basis = taxable_basis + stepped_up_gain

    filing = str(c.get("filing_status", "MFJ") or "MFJ")
    year = int(_f(terminal.get("year", c.get("plan_end", c.get("plan_start", 0))), 0))
    ordinary_income_base = max(0.0, _f(terminal.get("taxable_inc"), 0.0))
    federal_ltcg_tax = ltcg_tax_on_gain(c, retained_gain, ordinary_income_base, year) if retained_gain > 0 else 0.0

    niit = 0.0
    if bool(c.get("model_niit", True)) and retained_gain > 0:
        terminal_agi = max(0.0, _f(terminal.get("agi", ordinary_income_base), ordinary_income_base))
        # Liquidating the terminal taxable portfolio would add the gain to both
        # NII and MAGI.  Existing terminal NII is not always stored, so this is a
        # conservative standalone liquidation estimate.
        niit = niit_tax(retained_gain, terminal_agi + retained_gain, filing)

    state_tax = 0.0
    if retained_gain > 0:
        # c["state"] is guaranteed set and supported by require_residence_state_for_build()
        # (item 291) by the time a real build reaches here; no Illinois fallback needed.
        state = str(c.get("state", "") or "")
        age_over_65 = True
        state_tax = state_income_tax(
            state,
            earned=0.0,
            retirement_dist=0.0,
            ss_taxable=0.0,
            investment_inc=retained_gain,
            nonqual_annuity=0.0,
            roth_conv=0.0,
            year=year,
            age_over_65=age_over_65,
            filing=filing,
            brk_inf=float(c.get("brk_inf", 0.02) or 0.02),
            rate_override=c.get("state_rate_override"),
        )

    total_tax = max(0.0, federal_ltcg_tax + niit + state_tax)
    return {
        "terminal_taxable_nw": terminal_taxable,
        "terminal_taxable_basis_est": assumed_basis,
        "terminal_taxable_unrealized_gain_est": retained_gain,
        "terminal_taxable_gross_unrealized_gain_est": gross_unrealized_gain,
        "terminal_taxable_stepped_up_gain_est": stepped_up_gain,
        "terminal_step_up_case": step_case,
        "terminal_step_up_fraction": step_fraction,
        "terminal_step_up_note": step_note,
        "terminal_taxable_lot_covered_balance": lot_covered_balance,
        "terminal_taxable_fallback_gain_balance": fallback_balance,
        "terminal_taxable_fallback_gain_fraction": fallback_gain_fraction,
        "terminal_deferred_ltcg_tax": federal_ltcg_tax,
        "terminal_deferred_niit_tax": niit,
        "terminal_deferred_state_cap_gain_tax": state_tax,
        "terminal_deferred_taxable_cap_gain_tax": total_tax,
    }


def business_taxable_estate_value(c: Mapping[str, Any]) -> float:
    """Owner's projected business-interest value added to the taxable estate.

    Returns 0.0 unless the business-succession module is enabled. An illiquid
    business interest (or the cash from its buy-sell) remains in the gross estate,
    so the owner's share — projected to plan-end at the entity growth rate — is
    added to the estate-tax base. Gated purely on the saved toggle so default
    plans are unaffected.
    """
    if not (c.get("opt") or {}).get("business_succession"):
        return 0.0
    base_year = int(_f(c.get("plan_start"), 0.0))
    plan_end = int(_f(c.get("plan_end"), base_year))
    total = 0.0
    for e in c.get("business_succession", []) or []:
        val_today = _f(e.get("valuation_today"), 0.0)
        growth = _f(e.get("valuation_growth_rate"), 0.0)
        own = _f(e.get("ownership_pct"), 0.0)
        # A buy-sell crystallizes the interest at the transfer year; the estate
        # then holds the (conservatively flat) proceeds, so growth stops there.
        transfer = int(_f(e.get("transfer_year"), 0.0))
        val_year = min(plan_end, transfer) if 0 < transfer < plan_end else plan_end
        total += val_today * ((1.0 + growth) ** max(0, val_year - base_year)) * own
    return max(0.0, total)


def estimate_terminal_estate_tax(c: Mapping[str, Any], terminal: Mapping[str, Any]) -> float:
    """Estimate federal + state estate tax on the terminal estate.

    Federal: 40% on the taxable estate above the federal exemption, indexed
    for inflation to the terminal year (a fixed plan-start exemption applied
    decades out understates the real future exemption and overstates federal
    tax on long-horizon plans -- see indexed_federal_estate_exemption), net
    of any lifetime gift exemption already consumed (item 2.6 -- see
    ``lifetime_exemption_used_cumulative`` below).
    State: dispatched by state_estate_tax() on the household's residence
    state's estate_calc mechanism (item 291) -- computed for states with a
    modeled mechanism, 0 for states with no estate tax, and 0 (with a
    reporting-layer disclosure obligation the caller must honor -- see
    state_estate_tax's own docstring) for a state that levies one this engine
    cannot yet compute. Mirrors the optimizer's per-row estate-tax model.
    When the business-succession module is on, the owner's business interest
    is added to the taxable estate.
    """
    row_total = max(0.0, _f(terminal.get("total_nw"), 0.0))
    row_cst = max(0.0, _f(terminal.get("cst_excluded_from_survivor_estate"), 0.0))
    biz = business_taxable_estate_value(c)
    target_year = int(terminal.get("year", c.get("plan_end", c.get("plan_start", 0))) or 0)
    fed_exempt = indexed_federal_estate_exemption(
        c.get("fed_exempt"), c.get("plan_start", target_year), target_year, c.get("brk_inf", 0.02),
        **estate_exemption_dsue_kwargs(c),
    )
    # Finding F7 (item 2.6): the Estate sheet already subtracts lifetime
    # gifts used against the federal exemption; this function -- the shared
    # estate-tax model the Roth optimizer's estate penalty also calls into
    # -- previously did not, so the two consumers disagreed about the same
    # household's remaining exemption. `terminal` is a projection row (or a
    # dict derived from one), which the deterministic engine populates with
    # this cumulative running total every year.
    lifetime_exemption_used = max(0.0, _f(terminal.get("lifetime_exemption_used_cumulative"), 0.0))
    fed_exempt = max(0.0, fed_exempt - lifetime_exemption_used)
    # Always a real number, never None -- see planning_engines.py's identical
    # comment: state_estate_tax() would otherwise fall back to the state's
    # own default exemption instead of preserving exact pre-refactor
    # behavior (always using whatever il_exempt resolves to, including 0.0).
    # Item 3.6 (F5): resolved_state_estate_exemption corrects the shipped
    # $4M (Illinois's own exemption) default for a non-Illinois resident
    # state to that state's real statutory exemption instead.
    resident_state = state_for_year(c, target_year)
    state_exempt = resolved_state_estate_exemption(resident_state, _f(c.get("il_exempt"), 0.0))
    # FIN-009: with portability on the CST is NOT subtracted from the federal base, because the exemption
    # is already the combined amount. W4-09: with portability off the survivor keeps only their own
    # exemption, so the trust stays outside their estate (federal_cst_exclusion).
    federal_taxable = max(0.0, row_total + biz - federal_cst_exclusion(c, row_cst))
    state_taxable = max(0.0, row_total + biz - row_cst)
    federal_tax = max(0.0, federal_taxable - fed_exempt) * 0.40 if fed_exempt else 0.0
    # Item 3.6 (F5): New York's 3-year gift add-back -- gifts made within 3
    # years of death are added back into the NY gross estate (only NY's
    # calc branch actually consumes gift_addback; harmless elsewhere).
    gift_addback = max(0.0, _f(terminal.get("gift_total_last_3yr"), 0.0))
    state_tax = (
        state_estate_tax(resident_state, state_taxable, state_exempt, gift_addback=gift_addback)[0]
        if c.get("model_state_est", True) and state_exempt
        else 0.0
    )
    return max(0.0, federal_tax + state_tax)


def estimate_after_tax_terminal_net_worth(c: Mapping[str, Any], terminal: Mapping[str, Any]) -> Dict[str, float]:
    """Return gross terminal NW, embedded tax components, after-tax NW, and PTI.

    Post-Tax Inheritance (PTI) = after-tax terminal net worth minus estimated
    estate tax = what beneficiaries actually keep.
    """
    terminal_nw = _f(terminal.get("total_nw"), 0.0)
    pretax = estimate_terminal_pretax_deferred_tax(c, terminal)
    taxable = estimate_terminal_taxable_deferred_cap_gain_tax(c, terminal)
    # hsa_nw is part of total_nw, and a non-spouse beneficiary owes ordinary
    # income tax on the whole balance in the year of death, so it belongs in the
    # deferred-tax total alongside the pre-tax and capital-gains haircuts.
    # hsa_deferred_tax is already DOLLARS -- unlike the pre-tax component it is
    # not a rate to be multiplied by a balance.
    hsa = estimate_terminal_hsa_deferred_tax(c, terminal)
    total_deferred = (pretax["terminal_deferred_pretax_tax"]
                      + taxable["terminal_deferred_taxable_cap_gain_tax"]
                      + hsa["hsa_deferred_tax"])
    after_tax = terminal_nw - total_deferred
    estate_tax = estimate_terminal_estate_tax(c, terminal)
    return {
        "terminal_nw": terminal_nw,
        **pretax,
        **taxable,
        **hsa,
        "terminal_deferred_tax_total": total_deferred,
        "after_tax_terminal_nw": after_tax,
        "after_tax_terminal_net_worth": after_tax,
        "terminal_estate_tax": estate_tax,
        "post_tax_inheritance": after_tax - estate_tax,
    }
