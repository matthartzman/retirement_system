from __future__ import annotations

from typing import Any, Callable, NamedTuple

from .. import core as _aa  # consolidated from account_access
from .. import tax_kernel as _tk
from ..engine_kernels import EvHomeSale
from ..rental_tax import rental_sale, section_121_converted_home


class HomeSaleResult(NamedTuple):
    """The three values this stage updates that persist across years.

    ``home_val``, ``home_equity``, and ``mort_bal_yr`` are plain floats:
    Python does not mutate a caller's local through a function parameter,
    so the caller must reassign its own locals from these fields on every
    call, or the update silently fails to propagate (``mort_bal_yr`` in
    particular is read again ~2,200 lines later, in the net-worth/
    liabilities rollup, so a dropped reassignment would surface there, not
    here).

    Everything else this stage produces is a this-year-only reporting
    value. Unlike the appreciation/divorce/QLAC stage, those report fields
    are NOT bundled into this return: the legacy engine sets a different
    *subset* of ``row`` keys depending on which branch runs (sale vs.
    no-sale, HELOC-enabled vs. not), and the full-row snapshot regression
    test pins the exact key set present in each year's row, not just their
    values. Reproducing that via a returned bundle would require the call
    site to re-derive which fields to conditionally assign -- the same
    branching this function already has to do internally. So this stage
    takes ``row`` directly and writes its report fields onto it in place,
    matching the legacy branch structure exactly; see the docstring below
    for the full list of keys each branch sets.
    """
    home_val: float
    home_equity: float
    mort_bal_yr: float
    # The sale's economics in the sale year (None otherwise): WP12.3 hands it
    # to the rental book when the home was converted to a rental.
    economics: "HomeSaleEconomics | None" = None


class ConvertedHomeTerms(NamedTuple):
    """WP12.3: what a home converted to a rental adds to its sale (design
    2026-10-05 sections 4.7-4.8; ``rental_property.RentalBook.converted_home_sale_terms``).
    Only a converted home gets these; every other home sale is unchanged."""
    accumulated_depreciation: float  # allowed or allowable while rented, through the sale
    improvements: float  # capital improvements made while a rental (added to basis)
    loss_basis: float  # lesser of value and adjusted basis at conversion, land included
    qualifies: bool  # section 121 two-of-five-year ownership-and-use test at the sale date
    nonqualified_ratio: float = 0.0  # H3: rental days before the last residence date / ownership days


class HomeSaleEconomics(NamedTuple):
    """The shared gain/§121 arithmetic behind every home sale the engine
    can model -- the household's original home (via :func:`apply_home_sale`)
    or a second home purchased through a ``next_housing_steps`` entry (via
    :func:`apply_next_housing_sale`). Factored out so both call sites use the
    exact same computation rather than two copies that could drift.
    """
    selling_costs: float
    cap_gain: float
    sec121_exclusion: float
    taxable_gain: float
    net_proceeds_after_costs_and_mortgage: float
    # WP12.3, a converted home only (zero / None for every other sale): gain
    # equal to the depreciation taken is never excluded and is taxed as
    # unrecaptured section 1250 gain (ordinary, capped at 25%); a loss is a
    # section 1231 ordinary loss; ``taxable_gain`` is then the LTCG part only.
    unrecaptured_1250_gain: float = 0.0
    ordinary_loss: float = 0.0
    sec121_excluded: float = 0.0
    adjusted_basis: float = 0.0  # basis + improvements - depreciation
    converted: ConvertedHomeTerms | None = None


def first_death_home_basis(basis: float, fmv_at_death: float, step_up_fraction: float) -> float:
    """WI-308 / FIN-008: IRC §1014 basis adjustment for a jointly held
    residence at the FIRST spousal death. Only the deceased's share is
    re-based to date-of-death fair market value: ``step_up_fraction`` is
    0.5 for a common-law qualified joint interest (§2040(b)) and 1.0 for
    community property (§1014(b)(6) "double step-up") -- the same
    regime-driven fraction ``deterministic_engine._basis_stepup_fraction``
    returns. §1014 re-bases in both directions, so a home below basis at
    death is stepped down by the same rule.
    """
    frac = max(0.0, min(1.0, float(step_up_fraction or 0.0)))
    return float(basis) + frac * (float(fmv_at_death) - float(basis))


def surviving_spouse_sec121_window(
    c: dict[str, Any], *, year: int, first_death_yr: int | None,
) -> bool:
    """WI-308 / FIN-008: IRC §121(b)(4) -- an unmarried surviving spouse who
    sells no later than two years after the spouse's death keeps the $500k
    joint exclusion, regardless of filing status (no dependent is required,
    unlike QSS filing). Modeled at year granularity: the sale year is on or
    before ``first_death_yr + 2``. ``c['survivor_remarriage_yr']`` (optional;
    the engine does not otherwise model remarriage) closes the window from
    that year onward.
    """
    if not first_death_yr:
        return False
    if not (int(first_death_yr) <= int(year) <= int(first_death_yr) + 2):
        return False
    try:
        remarried = int(c.get('survivor_remarriage_yr') or 0)
    except (TypeError, ValueError):
        remarried = 0
    return not (remarried and int(year) >= remarried)


def _compute_home_sale_economics(
    c: dict[str, Any], *, gross_proceeds: float, mort_payoff: float, basis: float, filing: str,
    surviving_spouse_window: bool = False, converted: ConvertedHomeTerms | None = None,
) -> HomeSaleEconomics:
    """Selling costs, capital gain, §121 exclusion, taxable gain, and net
    proceeds (before any HELOC payoff) for a single home sale. ``c['sec121']``
    -- when set -- caps the statutory exclusion for every sale this plan
    models, original home or a later one alike; there is deliberately no
    per-home override, matching how the rest of the plan config is a single
    household-level set of assumptions.

    ``surviving_spouse_window`` (WI-308): the sale falls inside the
    §121(b)(4) two-year surviving-spouse window (see
    :func:`surviving_spouse_sec121_window`), so the $500k joint exclusion
    applies even though filing status has already reverted to Single.

    ``converted`` (WP12.3): the home was converted to a rental. The gain uses
    the rental rules (``rental_tax.rental_sale``: adjusted basis net of the
    depreciation, dual basis for a loss) and the exclusion applies only when
    the two-of-five-year test passes, never to the depreciation taken
    (``rental_tax.section_121_converted_home``); failing it, the whole gain is
    taxable.
    """
    selling_costs = gross_proceeds * c['home_sell_cost_pct']
    proceeds_after = max(0, gross_proceeds - selling_costs - mort_payoff)
    cap_gain = max(0, gross_proceeds - selling_costs - basis)
    sec121_exclusion = 500000.0 if (filing == 'MFJ' or surviving_spouse_window) else 250000.0
    sec121_exclusion = min(float(c.get('sec121', sec121_exclusion) or sec121_exclusion), sec121_exclusion)
    if converted is not None:
        sale = rental_sale(gross_proceeds, selling_costs, basis, converted.improvements,
                           converted.accumulated_depreciation, loss_basis=converted.loss_basis)
        split = section_121_converted_home(sale.gain, converted.accumulated_depreciation,
                                           qualifies=converted.qualifies, exclusion=sec121_exclusion,
                                           nonqualified_ratio=converted.nonqualified_ratio)
        return HomeSaleEconomics(
            selling_costs=selling_costs, cap_gain=max(0.0, sale.gain),
            sec121_exclusion=sec121_exclusion if converted.qualifies else 0.0,
            taxable_gain=split.capital_gain, net_proceeds_after_costs_and_mortgage=proceeds_after,
            unrecaptured_1250_gain=split.unrecaptured_1250_gain, ordinary_loss=sale.ordinary_loss,
            sec121_excluded=split.excluded, adjusted_basis=sale.adjusted_basis, converted=converted,
        )
    taxable_gain = max(0, cap_gain - sec121_exclusion)
    return HomeSaleEconomics(
        selling_costs=selling_costs, cap_gain=cap_gain, sec121_exclusion=sec121_exclusion,
        taxable_gain=taxable_gain, net_proceeds_after_costs_and_mortgage=proceeds_after,
    )


def apply_home_sale(
    c: dict[str, Any],
    row: dict[str, Any],
    *,
    year: int,
    home_val: float,
    filing: str,
    second_death_yr: int,
    bal: dict[str, float],
    bal_basis_free: dict[str, float],
    emit: Callable[[Any], None],
    adjusted_basis: float | None = None,
    surviving_spouse_window: bool = False,
    converted_home: ConvertedHomeTerms | None = None,
) -> HomeSaleResult:
    """Appreciate or sell the home for the year, pay off HELOC/mortgage at
    sale, and route sale proceeds.

    WI-308: ``adjusted_basis`` is the home's basis after the first-death
    §1014 adjustment (see :func:`first_death_home_basis`), carried by the
    engine; ``None`` means no adjustment has happened and the configured
    ``home_basis`` applies. ``surviving_spouse_window`` grants the
    §121(b)(4) $500k survivor exclusion. When either is in effect, the sale
    year also records ``home_sale_basis`` and
    ``home_sale_sec121_survivor_window`` for audit.

    ``converted_home`` (WP12.3): the home is a rental at a planned sale (not
    an estate sale, whose step-up leaves no gain); see
    :func:`_compute_home_sale_economics`. The sale year then also records
    ``home_sale_converted_home``, ``home_sale_accumulated_depreciation``,
    ``home_sale_sec121_two_of_five``, ``home_sale_sec121_excluded``,
    ``home_sale_unrecaptured_1250_gain`` and ``home_sale_ordinary_loss``.

    In the sale year (the configured ``home_sale_yr``, or an estate sale
    forced at the second death), this:

    1. Computes gross proceeds (estate sale uses market value; a planned
       sale uses the configured ``home_sale_px`` if set, else market
       value).
    2. Deducts selling costs and pays off the remaining mortgage from the
       amortization schedule.
    3. Computes the taxable capital gain (basis step-up at death means an
       estate sale realizes no gain) net of the S121 exclusion, and stashes
       it on ``row['_home_sale_taxable_gain_pending']`` -- the tax on this
       gain is NOT computed here. It is computed later in the same year's
       tax pass, once ordinary taxable income is known, by
       :func:`resolve_home_sale_gain_tax`. ``home_sale_tax`` is written
       as ``0.0`` here as a placeholder and overwritten there.
    4. Pays off any outstanding HELOC balance from the proceeds first.
    5. Deposits the remaining net proceeds -- split across
       ``home_sale_splits`` accounts if configured, else to one designated
       account -- and marks those dollars basis-free (already taxed / basis
       stepped-up, so future trust draws should not tax them again).
    6. Zeroes out ``home_val``/``home_equity`` -- the home is no longer
       owned.

    In a non-sale year, home value simply appreciates at ``home_appr`` (if
    still owned) and equity is mortgage/HELOC balance netted against value.

    Row keys written, by branch (this mirrors the legacy engine's exact
    conditional key set -- the full-row snapshot regression test pins keys
    present, not just values, so these are NOT normalized to "always
    present"):

    - **Sale year:** ``home_sale_gross``, ``home_sale_costs``,
      ``home_sale_mort_off``, ``home_sale_gain``,
      ``home_sale_sec121_exclusion``, ``home_sale_taxable``,
      ``home_sale_tax`` (``0.0`` placeholder), ``home_sale_net``,
      ``home_sale_acct``, ``home_sale_splits_applied``,
      ``_home_sale_taxable_gain_pending``, and -- only when
      ``heloc_enabled`` -- ``heloc_payoff``.
    - **Non-sale year:** ``home_sale_gross``, ``home_sale_mort_off``,
      ``home_sale_gain``, ``home_sale_taxable``, ``home_sale_tax``,
      ``home_sale_net``, ``home_sale_costs`` (all ``0``), and
      ``home_sale_acct`` (``''``). ``_home_sale_taxable_gain_pending``,
      ``heloc_payoff``, and ``home_sale_splits_applied`` are not set.

    ``bal`` and ``bal_basis_free`` are mutated in place. ``row`` is
    mutated in place (see above). ``emit`` is called with an
    :class:`EvHomeSale` in the sale year. ``home_val``, ``home_equity``,
    and the recomputed ``mort_bal_yr`` come back via the returned
    :class:`HomeSaleResult` -- see its docstring for why.
    """
    home_sold = home_val <= 0  # already sold in a prior year
    # Mortgage balance -- computed once here, used in both sale and non-sale branches
    mort_bal_yr = c['mort_schedule'].get(year, 0.0)
    if year > c['mort_end'] or home_sold:
        mort_bal_yr = 0.0
    # Estate disposition: the home is sold at the second death rather than
    # carried by a household that no longer exists. Reuses the existing sale
    # machinery below (mortgage payoff, selling costs, proceeds routing).
    _estate_sale = (not home_sold) and year == second_death_yr
    if not home_sold and ((c.get('home_sale_yr') and year == c['home_sale_yr'])
                          or _estate_sale):
        # ── Home sale year ────────────────────────────────────────────────
        # 1. Gross proceeds
        # An estate sale is at MARKET value. home_sale_px is the user's assumed
        # price for a specific planned downsizing; applying it to a later
        # estate disposition would value the home at a stale figure -- on the
        # frozen fixture that is 1,750,000 against a 3,282,605 market value,
        # destroying 1.53M of estate value.
        gross_proceeds = home_val if _estate_sale else (
            c['home_sale_px'] if c['home_sale_px'] > 0 else home_val)
        # 2/4/5. Selling costs, capital gain, and §121 exclusion -- shared
        # arithmetic, see _compute_home_sale_economics. The filing status
        # passed in is already switched to survivor_filing after the
        # configured survivor window, so post-window survivor sales do not
        # over-exclude.
        # 3. Pay off remaining mortgage (from amortization schedule)
        mort_payoff = mort_bal_yr
        mort_bal_yr = 0.0  # mortgage retired at sale
        # Assets receive a basis step-up at death, so an estate sale in the
        # year of the second death realizes no taxable gain.
        if _estate_sale:
            basis = gross_proceeds
        elif adjusted_basis is not None:
            basis = float(adjusted_basis)
        else:
            basis = c.get('home_basis', 0) or c['home_val'] * 0.5
        _survivor_rule = bool(surviving_spouse_window) and not _estate_sale
        _econ = _compute_home_sale_economics(
            c, gross_proceeds=gross_proceeds, mort_payoff=mort_payoff, basis=basis, filing=filing,
            surviving_spouse_window=_survivor_rule,
            converted=None if _estate_sale else converted_home)
        if adjusted_basis is not None or _survivor_rule:
            row['home_sale_basis'] = basis
            row['home_sale_sec121_survivor_window'] = _survivor_rule
        if _econ.converted is not None:
            row['home_sale_converted_home'] = True
            row['home_sale_accumulated_depreciation'] = _econ.converted.accumulated_depreciation
            row['home_sale_sec121_two_of_five'] = _econ.converted.qualifies
            row['home_sale_sec121_excluded'] = _econ.sec121_excluded
            row['home_sale_unrecaptured_1250_gain'] = _econ.unrecaptured_1250_gain
            row['home_sale_ordinary_loss'] = _econ.ordinary_loss
        selling_costs = _econ.selling_costs
        cap_gain = _econ.cap_gain
        sec121_exclusion = _econ.sec121_exclusion
        taxable_gain = _econ.taxable_gain
        # 6. LTCG tax is computed later in this same-year tax pass after
        # ordinary taxable income is known. Deposit gross-after-cost/mortgage
        # proceeds now; the withdrawal cascade funds the tax like every other
        # current-year liability.
        home_sale_tax = 0.0
        row['_home_sale_taxable_gain_pending'] = taxable_gain
        # 7. Proceeds deposited to designated account (basis-free)
        net_proceeds = max(0, _econ.net_proceeds_after_costs_and_mortgage)
        # Pay off HELOC from home sale proceeds before depositing
        if c.get('heloc_enabled', False):
            _heloc_bal_at_sale = float(bal.get('_heloc_balance', 0.0) or 0.0)
            heloc_payoff_yr = min(_heloc_bal_at_sale, net_proceeds)
            net_proceeds = max(0.0, net_proceeds - heloc_payoff_yr)
            bal['_heloc_balance'] = max(0.0, _heloc_bal_at_sale - heloc_payoff_yr)
            row['heloc_payoff'] = heloc_payoff_yr
        # #299: proceeds may be split across multiple accounts by
        # percentage (home_sale_splits) instead of one designated
        # account. Drop any split naming an account that doesn't exist
        # in this plan's balances and renormalize the remaining
        # percentages to 1.0, so the full net_proceeds is always
        # deposited somewhere even if a configured account was removed
        # after the split was set up.
        _configured_splits = [
            s for s in (c.get('home_sale_splits') or [])
            if str(s.get('account', '')) in bal and float(s.get('pct', 0) or 0) > 0
        ]
        _split_pct_total = sum(float(s.get('pct', 0) or 0) for s in _configured_splits)
        if _configured_splits and _split_pct_total > 0:
            deposits = [
                (str(s['account']), net_proceeds * (float(s['pct']) / _split_pct_total))
                for s in _configured_splits
            ]
            acct = deposits[0][0]
        else:
            acct = c.get('home_sale_acct') or _aa.first_taxable(c)
            if acct not in bal:
                acct = _aa.first_taxable(c)
            deposits = [(acct, net_proceeds)]
        for _dep_acct, _dep_amt in deposits:
            if _dep_amt <= 0:
                continue
            _aa.deposit(bal, _dep_acct, _dep_amt)
            _add_account_flow(row['_account_deposits'], _dep_acct, _dep_amt)
            _tag_deposit_source(row, _dep_acct, 'Home Sale Proceeds', _dep_amt)
            # These dollars already had their gain taxed -> stepped-up basis.
            # Track as basis-free so future trust draws don't tax them again.
            if _dep_acct in bal_basis_free:
                bal_basis_free[_dep_acct] += _dep_amt
                _add_account_flow(row.setdefault('_account_basis_free_deposits', {}), _dep_acct, _dep_amt)
        row['home_sale_splits_applied'] = [
            {'account': a, 'amount': amt} for a, amt in deposits if amt > 0
        ] if len(deposits) > 1 else []
        # 8. Zero out home value -- no longer owned
        home_val = 0.0
        home_equity = 0.0
        row['home_sale_gross']    = gross_proceeds
        row['home_sale_costs']    = selling_costs
        row['home_sale_mort_off'] = mort_payoff
        row['home_sale_gain']     = cap_gain
        row['home_sale_sec121_exclusion'] = sec121_exclusion
        row['home_sale_taxable']  = taxable_gain
        row['home_sale_tax']      = home_sale_tax
        row['home_sale_net']      = net_proceeds
        row['home_sale_acct']     = acct
        emit(EvHomeSale(year, gross_proceeds, selling_costs, mort_payoff,
                        home_sale_tax, net_proceeds, acct))
        return HomeSaleResult(home_val=home_val, home_equity=home_equity, mort_bal_yr=mort_bal_yr,
                              economics=_econ)
    else:
        # Normal year -- appreciate home if still owned
        if not home_sold:
            home_val *= (1 + c['home_appr'])
        home_equity = max(0, home_val - mort_bal_yr)
        # Reduce home equity by outstanding HELOC balance in non-sale years
        if c.get('heloc_enabled', False):
            home_equity = max(0.0, home_equity - float(bal.get('_heloc_balance', 0.0) or 0.0))
        row['home_sale_gross'] = row['home_sale_mort_off'] = 0
        row['home_sale_gain']  = row['home_sale_taxable']  = 0
        row['home_sale_tax']   = row['home_sale_net']      = 0
        row['home_sale_costs'] = 0
        row['home_sale_acct']  = ''

    return HomeSaleResult(home_val=home_val, home_equity=home_equity, mort_bal_yr=mort_bal_yr)


class NextHousingSaleResult(NamedTuple):
    net_proceeds: float


def apply_next_housing_sale(
    c: dict[str, Any],
    row: dict[str, Any],
    *,
    year: int,
    step_id: str,
    gross_proceeds: float,
    mort_payoff: float,
    basis: float,
    filing: str,
    bal: dict[str, float],
    bal_basis_free: dict[str, float],
    emit: Callable[[Any], None],
    surviving_spouse_window: bool = False,
) -> NextHousingSaleResult:
    """Sell a *second* home -- one purchased through a ``next_housing_steps``
    entry rather than the household's original home -- with the same
    gain/§121/proceeds-routing treatment :func:`apply_home_sale` gives the
    original home. This is what lets a ``next_housing_steps`` purchase be
    sold with a real, cascade-visible deposit instead of only ever stopping
    at its ``end_year``.

    Deliberately reuses :func:`_compute_home_sale_economics` (same
    ``tax_kernel``-backed arithmetic, same §121 cap) rather than a second tax
    model. Differences from :func:`apply_home_sale` are structural, not
    computational: no HELOC (HELOCs are only modeled against the original
    home), no estate-sale/basis-step-up branch (a second home mid-plan is not
    the estate-disposition path; a WI-308 first-death basis adjustment, when
    one applies, is already folded into the ``basis`` the engine passes), and
    no in-place ``home_val``/``mort_bal_yr``
    threading -- a ``next_housing_steps`` home's value and mortgage balance
    are already a pure function of its own step config and ``year`` (see
    ``deterministic_engine._next_housing_for_year``), recomputed by the
    caller for the sale year and passed in as ``gross_proceeds``/
    ``mort_payoff`` rather than carried across years the way the original
    home's ``home_val`` local is.

    The taxable gain is added onto (not overwritten -- see ``+=`` below)
    ``row['_home_sale_taxable_gain_pending']``, the same field
    :func:`apply_home_sale` seeds: both sales' gains stack into one LTCG-tax
    computation in :func:`resolve_home_sale_gain_tax`, which is the correct
    tax treatment when both occur in the same plan year (rare, but not
    excluded by ``no_dual_ownership`` alone -- that toggle only bounds
    purchase-vs-sale ordering, not cross-home timing) and a no-op change when
    only one sale happens, which is the overwhelmingly common case. This
    function's own reporting fields (``next_housing_sale_*``) are populated
    here except ``next_housing_sale_tax``, which -- like ``home_sale_tax`` --
    is only known once :func:`resolve_home_sale_gain_tax` runs later in the
    same year's tax pass, so it is written as a ``0.0`` placeholder here.
    """
    econ = _compute_home_sale_economics(
        c, gross_proceeds=gross_proceeds, mort_payoff=mort_payoff, basis=basis, filing=filing,
        surviving_spouse_window=surviving_spouse_window)
    net_proceeds = max(0, econ.net_proceeds_after_costs_and_mortgage)
    row['_home_sale_taxable_gain_pending'] = (
        float(row.get('_home_sale_taxable_gain_pending', 0.0) or 0.0) + econ.taxable_gain)
    acct = c.get('home_sale_acct') or _aa.first_taxable(c)
    if acct not in bal:
        acct = _aa.first_taxable(c)
    if net_proceeds > 0:
        _aa.deposit(bal, acct, net_proceeds)
        _add_account_flow(row['_account_deposits'], acct, net_proceeds)
        _tag_deposit_source(row, acct, f'Home Sale Proceeds ({step_id})', net_proceeds)
        # Already-taxed/excluded dollars -> stepped-up (cash) basis, same as
        # the original home's sale proceeds.
        if acct in bal_basis_free:
            bal_basis_free[acct] += net_proceeds
            _add_account_flow(row.setdefault('_account_basis_free_deposits', {}), acct, net_proceeds)
    row['next_housing_sale_gross'] = gross_proceeds
    row['next_housing_sale_costs'] = econ.selling_costs
    row['next_housing_sale_mort_off'] = mort_payoff
    row['next_housing_sale_gain'] = econ.cap_gain
    row['next_housing_sale_sec121_exclusion'] = econ.sec121_exclusion
    row['next_housing_sale_taxable'] = econ.taxable_gain
    row['next_housing_sale_tax'] = 0.0
    row['next_housing_sale_net'] = net_proceeds
    row['next_housing_sale_acct'] = acct
    emit(EvHomeSale(year, gross_proceeds, econ.selling_costs, mort_payoff, 0.0, net_proceeds, acct))
    return NextHousingSaleResult(net_proceeds=net_proceeds)


class HomeSaleGainTaxResult(NamedTuple):
    """Both values downstream code needs from the resolution step.

    ``gain`` is not merely an echo of ``row['_home_sale_taxable_gain_pending']``
    for convenience: the withdrawal-cascade stage (~400 lines further on,
    out of scope for this extraction) seeds its own LTCG/NIIT fixed-point
    loop from this same gain figure (as ``ltcg_gain``, alongside ``tax`` as
    ``ltcg_tax``), so the caller needs both values as locals, not just the
    tax.
    """
    gain: float
    tax: float


def resolve_home_sale_gain_tax(
    c: dict[str, Any],
    row: dict[str, Any],
    *,
    year: int,
    taxable_inc: float,
    filing: str | None = None,
) -> HomeSaleGainTaxResult:
    """Compute the LTCG tax on a home sale's deferred taxable gain.

    :func:`apply_home_sale` computes the taxable gain from a home sale
    (if any) and stashes it on ``row['_home_sale_taxable_gain_pending']``,
    but cannot compute the tax on it at that point in the year: LTCG tax
    depends on ordinary taxable income (``taxable_inc``), which is not
    known until the AGI/tax stage runs, ~1,300 lines later in the legacy
    engine. This function is that resolution step -- called from within
    the AGI/tax stage once ``taxable_inc`` exists, using the same
    ``tax_kernel.ltcg_tax_on_gain`` primitive the rest of that stage's
    LTCG calculations use (the legacy engine's local ``_ltcg_tax_on_gain_path``
    closure was just a thin wrapper over it with ``c`` pre-bound).

    Sets ``row['home_sale_tax']`` -- overwriting the ``0.0`` placeholder
    :func:`apply_home_sale` wrote in the sale year -- only when there is a
    pending gain to tax, matching the legacy engine's conditional exactly
    (a no-sale year leaves ``home_sale_tax`` at the ``0`` value the
    no-sale branch of :func:`apply_home_sale` already set, and this
    function does not touch it). Returns gain and tax via
    :class:`HomeSaleGainTaxResult` so the caller can fold the tax into the
    year's ``total_tax`` and seed the later withdrawal-cascade fixed point
    with both, the same way the legacy engine did inline.

    ``row['_home_sale_taxable_gain_pending']`` may combine the original
    home's gain with a same-year ``next_housing_steps`` sale's gain (see
    :func:`apply_next_housing_sale`) -- LTCG brackets are computed on the
    combined gain here, the correct treatment for two sales landing in the
    same year. ``home_sale_tax``/``next_housing_sale_tax`` then split that
    one combined tax figure pro rata by each sale's own taxable gain, purely
    for per-sale reporting (``total_tax`` downstream already uses the
    correct combined ``tax`` this function returns, so the split's rounding
    cannot under- or over-collect tax).
    """
    home_sale_ltcg_gain = float(row.get('_home_sale_taxable_gain_pending', 0.0) or 0.0)
    home_sale_ltcg_tax = (
        _tk.ltcg_tax_on_gain(c, home_sale_ltcg_gain, max(0.0, taxable_inc), year, filing)
        if home_sale_ltcg_gain > 0 else 0.0
    )
    if home_sale_ltcg_gain > 0:
        next_housing_taxable = float(row.get('next_housing_sale_taxable', 0.0) or 0.0)
        if next_housing_taxable > 0:
            next_housing_share = min(1.0, next_housing_taxable / home_sale_ltcg_gain)
            next_housing_tax = home_sale_ltcg_tax * next_housing_share
            row['next_housing_sale_tax'] = next_housing_tax
            row['home_sale_tax'] = home_sale_ltcg_tax - next_housing_tax
        else:
            row['home_sale_tax'] = home_sale_ltcg_tax
    return HomeSaleGainTaxResult(gain=home_sale_ltcg_gain, tax=home_sale_ltcg_tax)


def _add_account_flow(target: dict[str, float], acct: str | None, amount: float) -> None:
    amount = float(amount or 0.0)
    if acct and abs(amount) > 1e-9:
        target[acct] = target.get(acct, 0.0) + amount


def _tag_deposit_source(row: dict[str, Any], acct: str | None, source: str, amount: float) -> None:
    """Record a human-readable source label for a deposit, alongside the
    existing flat ``_account_deposits`` total (which remains unchanged and
    is still the authoritative per-account aggregate for reconciliation).
    """
    amount = float(amount or 0.0)
    if acct and abs(amount) > 1e-9:
        sources = row.setdefault('_account_deposit_sources', {})
        sources.setdefault(acct, []).append({'source': source, 'amount': amount})
