from __future__ import annotations

"""Independently importable deterministic projection stage.

This module contains the retained year-by-year calculation body.  The public
``planning_engines.project`` function is intentionally a thin orchestrator, so
calculation ownership is outside the API facade and can be tested/imported as a
stage module.  Additional fine-grained stage files can replace pieces behind
this same contract without changing callers.
"""

import functools
from dataclasses import dataclass
from typing import Any, Callable

from ..fallback_log import log_fallback as _log_fallback
from ..early_distribution import early_distribution_tax as _early_distribution_tax, early_fraction as _early_fraction
from ..tax_law import default_tax_law_dataset as _tax_law_ds
from ..tax_assumptions import stressed_ordinary_brackets as _ta_stressed_brackets
from .amt_equity_comp_true_up import apply_amt_and_equity_comp_true_up as _apply_amt_and_equity_comp_true_up
from .appreciation_divorce_qlac import apply_appreciation_divorce_qlac as _apply_appreciation_divorce_qlac
from .deaths_and_spousal_rollover import (
    apply_deaths_and_filing_status as _apply_deaths_and_filing_status,
    apply_spousal_rollover_and_cst_funding as _apply_spousal_rollover_and_cst_funding,
)
from .budget_rollups import category_budget_rollup, housing_budget_rollup
from .cashflow_breakdown import compute_cashflow_breakdown as _compute_cashflow_breakdown
from .effective_marginal_rate import compute_effective_marginal_rate as _compute_effective_marginal_rate
from .home_sale import apply_home_sale as _apply_home_sale
from .home_sale import apply_next_housing_sale as _apply_next_housing_sale
from .home_sale import first_death_home_basis as _first_death_home_basis
from .home_sale import surviving_spouse_sec121_window as _surviving_spouse_sec121_window
from .income import apply_income as _apply_income
from .portfolio_growth_and_net_worth import apply_portfolio_growth_and_net_worth as _apply_portfolio_growth_and_net_worth
from .roth_conversion_and_agi_tax import apply_agi_and_tax as _apply_agi_and_tax
from .roth_conversion_and_agi_tax import apply_roth_conversion_stage as _apply_roth_conversion_stage
from .spending_and_rmd import apply_spending_and_rmd as _apply_spending_and_rmd
from .withdrawal_cascade_gap_assembly import apply_gap_assembly as _apply_gap_assembly
from .withdrawal_cascade_hsa_priority_draws import apply_hsa_priority_draws as _apply_hsa_priority_draws
from .withdrawal_cascade_hsa_reimbursement_correction import apply_hsa_reimbursement_correction as _apply_hsa_reimbursement_correction
from .withdrawal_cascade_investment_tax import apply_investment_tax_cascade as _apply_investment_tax_cascade
from .withdrawal_cascade_taxable_trust import apply_taxable_trust_withdrawal as _apply_taxable_trust_withdrawal
from .withdrawal_cascade_ira_true_up import (
    apply_priority_3_pretax_elective as _apply_priority_3_pretax_elective,
    apply_priority_4b_final_pretax_draw as _apply_priority_4b_final_pretax_draw,
)
from .withdrawal_cascade_daf_makeup import apply_daf_carryforward_makeup as _apply_daf_carryforward_makeup
from .withdrawal_cascade_final_draws import apply_final_draws as _apply_final_draws
from .year_state import MutableYearState, TaxStack, YearFlow, create_initial_year_state
# System review 4.2: explicit name list instead of `from ..planning_engines
# import *` -- determined via AST analysis of every Name this module
# actually loads that isn't locally defined or otherwise imported, cross-
# checked against planning_engines' real exports (no ambiguous/unresolved
# names). Prerequisite for any future split of planning_engines.py: a
# reader (or refactoring tool) can now see the real dependency surface here
# instead of "everything, maybe."
from ..engine_kernels import (
    EvDeath,
    EvIncome,
    EvWarning,
    FEDERAL_BRACKETS_BASE_YEAR,
    FEDERAL_BRACKETS_MFJ,
    IRMAA_TIERS_BASE_YEAR,
    TAX_BASE_YEAR,
    ensure_engine_config,
    liquidity_buffer_years_for_year,
    marginal_rate,
    state_income_tax,
)
from .. import engine_kernels as _legacy_pe
from .. import core as _ar  # consolidated from account_registry
from .. import core as _aa  # consolidated from account_access
from .. import tax_kernel as _tk
from ..equity_comp import equity_comp_year_events as _equity_comp_year_events
from ..core import EvLotSale, state_for_year
from ..core import qlac_premium_limit
from ..module_catalog import module_enabled
from . import rental_property as _rental
from . import housing_next_steps as _housing_next
from . import index_paths as _index_paths
from . import medicare_premiums as _medicare_premiums
from . import social_security_factors as _ss_factors
from . import tax_paths as _tax_paths
from . import year_factors as _year_factors
from . import gain_stacking as _gain_stacking
from . import other_asset_sale_tax as _other_asset_sale
from . import note_installment_gain as _note_installment
from . import working_balance_transfer as _working_balance_transfer
from .roth_conversion_and_agi_tax import rental_passive_magi as _rental_passive_magi

# withdrawal_engine/conversion_engine/inheritance_engine/growth_engine were
# consolidated into planning_engines.py itself; call sites below use
# _legacy_pe directly (system review 4.1) rather than four separate
# _we/_ce/_ie/_ge aliases that all pointed at the identical module -- the
# distinct names implied four separate collaborators that no longer exist
# and that no linter or refactoring tool could see were the same target.


def _year_deaths_rollover_and_appreciation(
        bal, bal_basis_free, c, cst_balance, cst_funded_total, emit, filing, first_death_done, row, startup,
        year):
    """Deaths and filing status, spousal rollover and CST funding, appreciation, divorce and QLAC for one year."""
    # ── Deaths / filing status (extracted stage) ─────────────────────────
    # filing/first_death_done are multi-year state: seeded once before
    # the loop from year_state, then carried and reassigned across every
    # iteration. Python does not mutate a caller's local through a
    # function parameter, so the updated values must come back via the
    # return value and be reassigned here -- NOT dropped, or every later
    # year silently keeps the pre-death filing status. See
    # deaths_and_spousal_rollover.py's Stage1Result docstring.
    _stage1 = _apply_deaths_and_filing_status(
        c,
        year=year,
        filing=filing,
        first_death_done=first_death_done,
    )
    h_alive = _stage1.h_alive
    w_alive = _stage1.w_alive
    n_alive = _stage1.n_alive
    filing = _stage1.filing
    first_death_done = _stage1.first_death_done
    row['h_alive'] = h_alive
    row['w_alive'] = w_alive
    row['filing'] = filing

    # ── Spousal rollover & CST funding (extracted stage) ─────────────────
    # cst_balance/cst_funded_total are multi-year state, same care as
    # filing/first_death_done above -- see Stage2Result's docstring.
    _stage2 = _apply_spousal_rollover_and_cst_funding(
        c,
        year=year,
        h_alive=h_alive,
        w_alive=w_alive,
        bal=bal,
        bal_basis_free=bal_basis_free,
        cst_balance=cst_balance,
        cst_funded_total=cst_funded_total,
        account_transfers_in=row['_account_transfers_in'],
        account_transfers_out=row['_account_transfers_out'],
        emit=emit,
    )
    cst_balance = _stage2.cst_balance
    cst_funded_total = _stage2.cst_funded_total
    spousal_rollover = _stage2.spousal_rollover
    estate_trust = _stage2.estate_trust
    cst_funded_yr = _stage2.cst_funded_yr
    row['spousal_rollover'] = spousal_rollover
    row['estate_trust'] = estate_trust
    row['cst_funded_yr'] = cst_funded_yr
    row['cst_excluded_from_survivor_estate'] = cst_funded_total

    # ── Appreciation / Divorce / QLAC (extracted stage) ──────────────────
    # Grow CST/startup equity, depreciate autos, apply the year's
    # one-time divorce split and QLAC premium withdrawal. See
    # appreciation_divorce_qlac.py for the full per-event breakdown.
    # cst_balance/startup/autos_val are plain floats: Python does not
    # mutate a caller's local through a function parameter, so the
    # updated values must come back via the return value and be
    # reassigned here -- NOT dropped. bal and the account-flow dicts
    # mutate in place through the reference, same as any dict.
    _stage3 = _apply_appreciation_divorce_qlac(
        c,
        year=year,
        h_alive=h_alive,
        w_alive=w_alive,
        bal=bal,
        cst_balance=cst_balance,
        startup=startup,
        account_deposits=row['_account_deposits'],
        account_deposit_sources=row['_account_deposit_sources'],
        account_transfers_out=row['_account_transfers_out'],
        account_withdrawals=row['_account_withdrawals'],
    )
    cst_balance = _stage3.cst_balance
    startup = _stage3.startup
    autos_val = _stage3.autos_val
    row['cst_balance'] = _stage3.cst_balance
    row['startup_sale_proceeds'] = _stage3.startup_sale_proceeds
    row['divorce_split_amount'] = _stage3.divorce_split_amount
    row['qlac_purchase_yr'] = _stage3.qlac_purchase_yr
    return (autos_val, cst_balance, cst_funded_total, filing, first_death_done, h_alive, n_alive, startup,
            w_alive)


def _year_rental_sale_and_gain_stack_tax(
        _compute_fed_tax_path, _fed_brackets_path, _note_paid, _ordinary_fed_tax_path, _rental_book,
        _rental_year, _seed_yr, agi, c, earned_net, filing, h_over_65, home_sale_ltcg_gain,
        home_sale_ltcg_tax, irmaa_magi_current, nonqual_ann, note_int_yr, portfolio_ordinary,
        portfolio_qualified, retirement_dist, roth_conv, row, ss_taxable, state_tax, taxable_inc, total_tax,
        total_tax_pre_niit, year):
    """Rental sale tax and the stacked capital-gain tax on note, other-asset and rental gains for one year."""
    # ── Rental sale tax (WP12.2) ─────────────────────────────────────────
    # The long-term part of a rental sale gain joins the home-sale gain in
    # the LTCG channel the cascade's LTCG/NIIT fixed point starts from. Two
    # fixed adjustments go into every later total_tax_pre_niit
    # recombination as other_fixed_tax: the 25% cap on unrecaptured 1250
    # gain (already in ordinary income above; trued up after Priority 4b)
    # and state tax on the long-term part (the design taxes all of the gain
    # as ordinary for state purposes).
    _rental_fixed_tax = 0.0
    _state_investment_inc = note_int_yr + portfolio_ordinary + portfolio_qualified

    def _state_tax_at(investment_inc, _earned=earned_net, _ret=retirement_dist, _ss=ss_taxable,
                      _nq=nonqual_ann, _conv=roth_conv, _over65=h_over_65):
        return _gain_stacking.state_tax_at(c, year, filing, investment_inc, _earned, _ret, _ss, _nq, _conv, _over65)

    _rental_state_taxed_gain = 0.0
    if _rental_year is not None:
        _rental_tax = _rental.apply_sale_tax(
            c, row, _rental_year, _rental_book, year=year, filing=filing,
            taxable_inc=taxable_inc, home_sale_ltcg_gain=home_sale_ltcg_gain,
            home_sale_ltcg_tax=home_sale_ltcg_tax,
            fed_brackets=_fed_brackets_path(year, filing), compute_fed_tax_fn=_ordinary_fed_tax_path,
            qualified_dividends=portfolio_qualified,
            state_tax=state_tax, state_tax_fn=_state_tax_at,
            investment_inc=_state_investment_inc)
        _rental_state_taxed_gain = max(0.0, _rental_tax.ltcg_gain - float(home_sale_ltcg_gain or 0.0))
        home_sale_ltcg_gain = _rental_tax.ltcg_gain
        total_tax += _rental_tax.ltcg_tax - home_sale_ltcg_tax + _rental_tax.fixed_adjustment
        home_sale_ltcg_tax = _rental_tax.ltcg_tax
        total_tax_pre_niit += _rental_tax.fixed_adjustment
        _rental_fixed_tax = _rental_tax.fixed_adjustment
        row['total_tax'] = total_tax
        row['net_income'] = row['gross_income'] - total_tax

    # H1: the taxable gain of a home or rental sale (after any section 121
    # exclusion; unrecaptured 1250 gain is already ordinary income above) is part
    # of AGI, of MAGI for NIIT and of IRMAA MAGI. ``agi`` stays the ordinary
    # income the bracket maths run on (the gain is taxed separately as LTCG).
    if _seed_yr is not None and float(_seed_yr.get('gain_ltcg') or 0.0) > 0:
        # Net long-term gain already realized this year (ledger): rides the same line as home and rental sale
        # gains, so it is in AGI/NIIT/IRMAA MAGI and the cascade taxes it (and nets losses against it) as LTCG.
        home_sale_ltcg_gain = float(home_sale_ltcg_gain or 0.0) + float(_seed_yr['gain_ltcg'])
        row['realized_ledger_ltcg_gain'] = float(_seed_yr['gain_ltcg'])
    # Other Asset sale (start-up equity, art ...): the long-term gain rides the same LTCG line; collectible
    # and short-term gains are taxed as a fixed amount below (projection_stages/other_asset_sale_tax.py).
    _oa_gains = _other_asset_sale.sale_gains(c, year)
    if _oa_gains.ltcg_gain > 0:
        home_sale_ltcg_gain = float(home_sale_ltcg_gain or 0.0) + _oa_gains.ltcg_gain
    # Note Receivable installment gain (projection_stages/note_installment_gain.py): long-term on the same
    # LTCG line; short-term stacked on ordinary income together with the Other Asset ordinary gains.
    _note_gains = _note_installment.year_gains(_note_paid)
    if _note_gains.lt > 0:
        home_sale_ltcg_gain = float(home_sale_ltcg_gain or 0.0) + _note_gains.lt
    _stack_gains = _oa_gains._replace(ordinary_gain=_oa_gains.ordinary_gain + _note_gains.st)
    _note_stack_share = (_note_gains.st / _stack_gains.stacked_gain) if _stack_gains.stacked_gain > 0 else 0.0
    sale_gain_in_agi = max(0.0, float(home_sale_ltcg_gain or 0.0))
    if sale_gain_in_agi > 0:
        irmaa_magi_current += sale_gain_in_agi
        row['irmaa_magi_current'] = irmaa_magi_current
        row['sale_cap_gain_in_agi'] = sale_gain_in_agi
    def _oa_stacked_tax(_taxable, _agi, _g=_stack_gains, _sg=sale_gain_in_agi,
                        _sb=_state_investment_inc + _rental_state_taxed_gain):
        return _gain_stacking.other_asset_stacked_tax(
            c, year, filing, _compute_fed_tax_path, _state_tax_at, _taxable, _agi, _g, _sg, _sb,
            note_int_yr + portfolio_ordinary + portfolio_qualified,
            row.get('_niit_ws_taxable', 0), row.get('_niit_hs_taxable', 0))

    _stack_tax_total = 0.0  # federal + state + NIIT on the stacked (collectible / short-term) gains
    if _oa_gains.items or _note_gains.st > 0:
        _oa_tax = _oa_stacked_tax(taxable_inc, agi)
        _stack_tax_total = _oa_tax.total
        if _oa_tax.total > 0:
            total_tax += _oa_tax.total
            total_tax_pre_niit += _oa_tax.total
            _rental_fixed_tax += _oa_tax.total
            row['total_tax'] = total_tax
            row['net_income'] = row['gross_income'] - total_tax
        if _stack_gains.stacked_gain > 0:
            irmaa_magi_current += _stack_gains.stacked_gain
            row['irmaa_magi_current'] = irmaa_magi_current
    if _oa_gains.items:
        row['other_asset_sale_ltcg_gain'] = _oa_gains.ltcg_gain
        row['other_asset_sale_collectible_gain'] = _oa_gains.collectible_gain
        row['other_asset_sale_ordinary_gain'] = _oa_gains.ordinary_gain
        row['other_asset_sale_stacked_tax'] = _stack_tax_total * (1.0 - _note_stack_share)
    if _note_gains.total > 0:
        row['note_gain_st'] = _note_gains.st
        row['note_gain_lt'] = _note_gains.lt
        row['note_gain_stacked_tax'] = _stack_tax_total * _note_stack_share
    return (_note_gains, _note_stack_share, _oa_gains, _oa_stacked_tax, _rental_fixed_tax,
            _rental_state_taxed_gain, _stack_gains, _stack_tax_total, _state_investment_inc, _state_tax_at,
            home_sale_ltcg_gain, home_sale_ltcg_tax, irmaa_magi_current, sale_gain_in_agi, total_tax,
            total_tax_pre_niit)


def _year_daf_makeup_and_final_sweep(
        _compute_fed_tax_path, agi, bal, c, char, daf_agi_limit, daf_agi_limit_pct,
        daf_deduction_carryforward, daf_deduction_yr, ded, emit, fed_tax, filing, gap, hsa_bank_balance,
        hsa_wd, item_ded, other_cash_need_yr, qbi_ded, row, spend, std_ded, taxable_inc, total_spend_need,
        total_tax, year):
    """DAF carryforward make-up, then Priority 4c, Priority 5 and the unfunded-gap or surplus sweep."""
    # ── DAF carryforward make-up (design doc Stage 10, sub-stage #8) ─────
    # `agi` above is a first-pass estimate computed before the elective-
    # withdrawal sizing loop (Priority 3/4b) ran; by this point in the
    # cascade it has converged (Priority 3/4b are the only places agi is
    # still mutated). See withdrawal_cascade_daf_makeup.py's
    # apply_daf_carryforward_makeup docstring for the full rationale.
    _daf_makeup = _apply_daf_carryforward_makeup(
        row, year=year, agi=agi, daf_agi_limit_pct=daf_agi_limit_pct,
        daf_agi_limit=daf_agi_limit, daf_deduction_carryforward=daf_deduction_carryforward,
        item_ded=item_ded, std_ded=std_ded, qbi_ded=qbi_ded, qbi_elig=c['qbi_elig'],
        fed_tax=fed_tax, taxable_inc=taxable_inc, total_tax=total_tax, gap=gap,
        char=char, ded=ded, daf_deduction_yr=daf_deduction_yr,
        total_spend_need=total_spend_need, other_cash_need_yr=other_cash_need_yr,
        filing=filing, brk_inf=c['brk_inf'], compute_fed_tax_fn=_compute_fed_tax_path,
    )
    gap = _daf_makeup.gap
    fed_tax = _daf_makeup.fed_tax
    taxable_inc = _daf_makeup.taxable_inc
    total_tax = _daf_makeup.total_tax
    char = _daf_makeup.char
    item_ded = _daf_makeup.item_ded
    ded = _daf_makeup.ded
    daf_deduction_yr = _daf_makeup.daf_deduction_yr
    daf_deduction_carryforward = _daf_makeup.daf_deduction_carryforward

    # ── Priority 4c, Priority 5, and unfunded-gap/surplus sweep ──────────
    # (design doc Stage 10, sub-stages #9, #10, #11)
    _final_draws = _apply_final_draws(
        c, bal, row, year=year, gap=gap, hsa_bank_balance=hsa_bank_balance,
        hsa_wd=hsa_wd, spend=spend, emit=emit,
    )
    gap = _final_draws.gap
    hsa_bank_balance = _final_draws.hsa_bank_balance
    hsa_wd = _final_draws.hsa_wd
    roth_wd = _final_draws.roth_wd
    h_roth_wd = _final_draws.h_roth_wd
    w_roth_wd = _final_draws.w_roth_wd
    surplus = _final_draws.surplus
    return (char, daf_deduction_carryforward, daf_deduction_yr, ded, fed_tax, gap, hsa_bank_balance,
            hsa_wd, item_ded, taxable_inc, total_tax)


def _year_post_pass_and_net_worth(
        _compute_fed_tax_path, _equity_events, _equity_on, _irmaa_tier_path, agi, amt_credit_carry,
        autos_val, bal, c, cst_balance, ded, earned_net, emit, fed_tax, filing, h_alive, h_over_65,
        home_equity, home_val, ira_wd, irmaa_magi_current, mort_bal_yr, n_medicare, nonqual_ann, note_bal,
        note_int_yr, portfolio_ordinary, portfolio_qualified, portfolio_tax_exempt, retirement_dist,
        roth_conv, row, rows, ss_taxable, ss_total, startup, taxable_inc, total_tax, w_alive, year):
    """AMT and equity-comp true-up, effective marginal rate, cash-flow breakdown, portfolio growth and net worth."""
    # ── Advanced modules: equity-comp long-term-gain and AMT post-pass ───
    # Extracted to amt_equity_comp_true_up.apply_amt_and_equity_comp_true_up
    # (ticket 3.10 step 6). See that module's docstring for why
    # total_tax/amt_credit_carry come back via Stage11Result rather than
    # propagating through the function boundary on their own, and why
    # the report fields are Optional.
    _stage11 = _apply_amt_and_equity_comp_true_up(
        c,
        year=year,
        filing=filing,
        equity_on=_equity_on,
        equity_events=_equity_events,
        taxable_inc=taxable_inc,
        fed_tax=fed_tax,
        total_tax=total_tax,
        amt_credit_carry=amt_credit_carry,
        bal=bal,
    )
    total_tax = _stage11.total_tax
    amt_credit_carry = _stage11.amt_credit_carry
    if _stage11.equity_comp_ltcg_gain is not None:
        row['equity_comp_ltcg_gain'] = _stage11.equity_comp_ltcg_gain
        row['equity_comp_ltcg_tax'] = _stage11.equity_comp_ltcg_tax
    if _stage11.amt_tax is not None:
        row['amt_tax'] = _stage11.amt_tax
        row['amt_credit_used'] = _stage11.amt_credit_used
        row['amt_credit_carryforward'] = _stage11.amt_credit_carryforward

    # total_tax already includes current-year LTCG and NIIT from the fixed-point pass above.
    row['total_tax'] = total_tax

    # ── Effective marginal rate ─────────────────────────────────────────
    # See `compute_effective_marginal_rate` in effective_marginal_rate.py
    # for the full rationale (SS torpedo, why IRMAA is/isn't perturbed,
    # why both sides of the delta are recomputed through the same calls).
    row['effective_marginal_rate'], row['effective_marginal_rate_irmaa_cliff'] = (
        _compute_effective_marginal_rate(
            c,
            year=year,
            filing=filing,
            agi=agi,
            ded=ded,
            ss_taxable=ss_taxable,
            ss_total=ss_total,
            portfolio_tax_exempt=portfolio_tax_exempt,
            earned_net=earned_net,
            retirement_dist=retirement_dist,
            ira_wd=ira_wd,
            note_int_yr=note_int_yr,
            portfolio_ordinary=portfolio_ordinary,
            portfolio_qualified=portfolio_qualified,
            nonqual_ann=nonqual_ann,
            roth_conv=roth_conv,
            nii=row.get('nii', 0.0),
            n_medicare=n_medicare,
            irmaa_magi_current=irmaa_magi_current,
            h_over_65=h_over_65,
            compute_fed_tax=_compute_fed_tax_path,
            irmaa_tier=_irmaa_tier_path,
        )
    )

    row['net_income'] = row.get('gross_income', agi) - total_tax

    # ── Canonical cash-flow breakdown (single source of truth) ───────────
    # Extracted to cashflow_breakdown.compute_cashflow_breakdown (ticket
    # 3.10 step 4): read-only reshape of fields already finalized on
    # `row` by this point in the cascade. See that module's docstring
    # for the reconciliation guarantees (verified exact in
    # tests/test_cashflow_breakdown_single_source_of_truth.py) and why
    # it takes the whole `row` dict rather than an enumerated param list.
    row['cashflow_breakdown'], row['gross_cash_flow_yr'] = _compute_cashflow_breakdown(row)

    # ── Portfolio growth (EOY) + annuity PV + Net Worth ──────────────────
    # Extracted to portfolio_growth_and_net_worth.apply_portfolio_growth_
    # and_net_worth (ticket 3.10 step: Stage 14, last stage in the loop).
    # Mutates `bal` (growth) and `row` (balances, PVs, net-worth/liability
    # breakdown) in place; nothing it computes is read again this year or
    # carried into the next, so it returns None. See that module's
    # docstring for the full rationale.
    _apply_portfolio_growth_and_net_worth(
        c,
        year=year,
        h_alive=h_alive,
        w_alive=w_alive,
        bal=bal,
        row=row,
        emit=emit,
        home_equity=home_equity,
        home_val=home_val,
        autos_val=autos_val,
        startup=startup,
        note_bal=note_bal,
        cst_balance=cst_balance,
        mort_bal_yr=mort_bal_yr,
        rental_equity=row.get('rental_equity'),
        rental_mortgage_balance=float(row.get('rental_mortgage_balance', 0.0) or 0.0),
    )
    rows.append(row)
    return amt_credit_carry, total_tax


@dataclass(frozen=True, slots=True)
class _RunContext:
    """What the year loop's stages share that is fixed for the whole run.

    The plan config, the output rows and event sink, module switches, and the
    path helpers bound to ``c`` (ARC-001: their maths lives in index_paths,
    medicare_premiums, tax_paths, year_factors and social_security_factors).
    """

    c: dict
    rows: list
    emit: Callable
    equity_on: bool
    disability_on: bool
    rental_book: Any
    note_items: list
    realized_seed: Any
    first_death_home_yr: int | None
    second_death_yr: int
    qualified_dividends_by_year: dict
    path_factor: Callable
    sehi_deduction_source_amount: Callable
    medicare_month_fraction: Callable
    infl_factor: Callable
    survivor_factor: Callable
    infl_ratio: Callable
    ss_ratio: Callable
    ss_first_claim_year_month_fraction: Callable
    fra_for_birth_year: Callable
    ss_claim_factor: Callable
    ss_spousal_excess_factor: Callable
    ss_survivor_reduction_factor: Callable
    bracket_factor_for_year: Callable
    inflate_brackets_path: Callable
    fed_brackets_path: Callable
    ordinary_fed_tax_path: Callable
    compute_fed_tax_path: Callable
    ira_elective_ordinary_tax_delta: Callable
    standard_deduction_path: Callable
    irmaa_surcharge_path: Callable
    irmaa_tier_path: Callable
    spending_factor: Callable
    basis_stepup_fraction: Callable
    taxable_portfolio_income_for_year: Callable
    early_dist_tax_fn_for_year: Callable
    ss_funding_factor: Callable


def _step_deaths(run, st, yf, tx):
    """Stage 3: deaths and filing status, spousal rollover, CST funding, appreciation, divorce, QLAC."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    bal_basis_free = st.basis_free_balances
    (st.autos_value, st.cst_balance, st.cst_funded_total, st.filing_status, st.first_death_done, yf.h_alive,
     yf.n_alive, st.startup_value, yf.w_alive) = _year_deaths_rollover_and_appreciation(
        bal=bal, bal_basis_free=bal_basis_free, c=c, cst_balance=st.cst_balance,
        cst_funded_total=st.cst_funded_total, emit=emit, filing=st.filing_status,
        first_death_done=st.first_death_done, row=row, startup=st.startup_value, year=year)


def _step_home_and_housing_sales(run, st, yf, tx):
    """Stage 4: home appreciation or sale, the first-death basis step-up, and next-housing sales."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    bal_basis_free = st.basis_free_balances
    # ── Home value appreciation & planned sale (extracted stage) ─────────
    # Appreciate or sell the home, pay off HELOC/mortgage at sale, and
    # route sale proceeds. See home_sale.py for the full step-by-step
    # breakdown and for why report fields are written directly onto
    # `row` (in place) rather than bundled into the return value: the
    # legacy engine sets a different subset of row keys depending on
    # which branch runs, and the full-row snapshot regression test
    # pins that exact key set. home_val/home_equity/mort_bal_yr ARE
    # plain floats returned via HomeSaleResult and must be reassigned
    # here -- same caveat as the appreciation/divorce/QLAC stage above.
    yf.sec121_survivor_window = _surviving_spouse_sec121_window(
        c, year=year, first_death_yr=run.first_death_home_yr)
    # WP12.3: a home converted to a rental is sold with the converted-home
    # rules (recapture, dual basis, two-of-five test); None otherwise.
    _home_val_before_sale = st.home_value
    _converted_home_terms = (
        run.rental_book.converted_home_sale_terms(year, st.filing_status)
        if run.rental_book is not None and st.home_value > 0
        and year in (int(c.get('home_sale_yr') or 0), run.second_death_yr) else None)
    _stage4 = _apply_home_sale(
        c,
        row,
        year=year,
        home_val=st.home_value,
        filing=st.filing_status,
        second_death_yr=run.second_death_yr,
        bal=bal,
        bal_basis_free=bal_basis_free,
        emit=emit,
        adjusted_basis=st.home_basis_adjusted,
        surviving_spouse_window=yf.sec121_survivor_window,
        converted_home=_converted_home_terms,
    )
    if run.rental_book is not None and _home_val_before_sale > 0 and _stage4.home_val <= 0:
        run.rental_book.record_home_sale(year, _stage4.economics)
    st.home_value = _stage4.home_val
    yf.home_equity = _stage4.home_equity
    yf.mort_bal_yr = _stage4.mort_bal_yr

    # WI-308 / FIN-008: first-death §1014 adjustment of the deceased's
    # share of the home, at this year's (end-of-year, post-appreciation)
    # value -- the FMV a sale next year is priced from. Jointly held, so
    # decedent_owned=False: half under common law (§2040(b)), full under
    # community property. Recorded on the row for audit.
    if run.first_death_home_yr is not None and year == run.first_death_home_yr:
        _home_step_frac = run.basis_stepup_fraction(decedent_owned=False)
        if st.home_value > 0:
            _home_basis_before = float(c.get('home_basis', 0) or c['home_val'] * 0.5)
            st.home_basis_adjusted = _first_death_home_basis(
                _home_basis_before, st.home_value, _home_step_frac)
            row['home_basis_first_death_step_up'] = st.home_basis_adjusted - _home_basis_before
            row['home_basis_after_first_death'] = st.home_basis_adjusted
        for _nh_step in c.get('next_housing_steps', []) or []:
            if str(_nh_step.get('type') or 'purchase').strip().lower() != 'purchase':
                continue
            try:
                _nh_price = float(_nh_step.get('purchase_price', 0.0) or 0.0)
                _nh_start = int(_nh_step.get('start_year') or 0)
                _nh_end = int(_nh_step.get('end_year') or 0)
                _nh_sale = int(_nh_step.get('sale_year') or 0)
            except (TypeError, ValueError) as _exc:
                _log_fallback("next_housing_step.fields", _exc, year=year)
                continue
            if (_nh_price <= 0 or not _nh_start or year < _nh_start
                    or (_nh_end and year > _nh_end) or (_nh_sale and year >= _nh_sale)):
                continue
            _nh_fmv = _nh_price * ((1.0 + float(c.get('home_appr', 0.0) or 0.0)) ** max(0, year - _nh_start + 1))
            st.next_housing_basis_adjusted[id(_nh_step)] = _first_death_home_basis(
                _nh_price, _nh_fmv, _home_step_frac)

    # ── Second-home sale (next_housing_steps `sale_year`) ────────────────
    # A next_housing_steps purchase step can itself be sold with a real
    # gain/§121/cascade-visible deposit, the same treatment the original
    # home gets above -- see home_sale.py's apply_next_housing_sale
    # docstring for why this needs no cross-year state (unlike
    # home_val/mort_bal_yr just above, a step's own value/mortgage
    # balance is a pure function of its config and the year).
    for _nh_step in c.get('next_housing_steps', []) or []:
        try:
            _nh_sale_year = int(_nh_step.get('sale_year') or 0)
        except Exception:
            _nh_sale_year = 0
        if _nh_sale_year != year:
            continue
        _nh_inputs = _housing_next.next_housing_sale_inputs(c, _nh_step, _nh_sale_year)
        if _nh_inputs is None:
            continue
        _nh_gross, _nh_mort_payoff = _nh_inputs
        _apply_next_housing_sale(
            c, row,
            year=year,
            step_id=str(_nh_step.get('id') or 'next_housing'),
            gross_proceeds=_nh_gross,
            mort_payoff=_nh_mort_payoff,
            basis=st.next_housing_basis_adjusted.get(
                id(_nh_step), float(_nh_step.get('purchase_price', 0.0) or 0.0)),
            filing=st.filing_status,
            bal=bal,
            bal_basis_free=bal_basis_free,
            emit=emit,
            surviving_spouse_window=yf.sec121_survivor_window,
        )


def _step_note_receivable(run, st, yf, tx):
    """Note receivable principal and interest for the year, and the remaining note balances."""
    c = run.c
    year = yf.year
    # Note Receivable — sum principal/interest across every note, since
    # each note (e.g. "Quillfeather Note") can have its own face value,
    # payment schedule, and interest-by-year detail.
    yf.note_princ_yr = 0.0
    yf.note_int_yr = 0.0
    yf.note_paid = []  # (note, principal paid this year), for the installment-sale gain
    for _nitem in run.note_items:
        _nfirst = _nitem.get('first_payment_year', c['plan_start'])
        _nlast = _nitem.get('last_payment_year', c['plan_start'])
        if _nfirst <= year <= _nlast:
            _nprinc_yr = _nitem.get('annual_principal', 0.0) if year < _nlast else _nitem.get('final_principal', 0.0)
            yf.note_paid.append((_nitem, _nprinc_yr))
            yf.note_princ_yr += _nprinc_yr
            yf.note_int_yr += _nitem.get('interest_by_year', {}).get(year, 0)
            st.note_balances[id(_nitem)] = max(0.0, st.note_balances[id(_nitem)] - _nprinc_yr)
        if year >= _nlast:
            # No payment is received after the last one, so nothing is left to count in net worth (a face value
            # above the scheduled principal would otherwise sit in net worth for every later year).
            st.note_balances[id(_nitem)] = 0.0
    st.note_balance = sum(st.note_balances.values()) if run.note_items else max(0, st.note_balance - yf.note_princ_yr)


def _step_income(run, st, yf, tx):
    """Stage 5: earned, payroll, Social Security, annuity, note, disability and rental income."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    bal_basis_free = st.basis_free_balances
    # ── Income (extracted stage) ─────────────────────────────────────────
    # Earned/payroll/401k/HSA-contrib/Social Security/annuity/note income.
    # See income.py for the full per-topic breakdown. earned_base and the
    # sixteen other returned locals are read as bare names by later
    # stages this same iteration (spending, Roth sizing, AGI/tax, the
    # withdrawal cascade, the equity-comp/AMT post-pass) -- Python does
    # not propagate a reassigned scalar parameter back to the caller, so
    # they must come back via the return value and be reassigned here,
    # NOT dropped. bal and row mutate in place through the reference,
    # same as any dict.
    _stage5 = _apply_income(
        c,
        year=year,
        h_age=yf.h_age,
        w_age=yf.w_age,
        h_alive=yf.h_alive,
        w_alive=yf.w_alive,
        bal=bal,
        row=row,
        note_princ_yr=yf.note_princ_yr,
        note_int_yr=yf.note_int_yr,
        equity_on=run.equity_on,
        disability_on=run.disability_on,
        sehi_deduction_source_amount=run.sehi_deduction_source_amount,
        ss_ratio=run.ss_ratio,
        ss_first_claim_year_month_fraction=run.ss_first_claim_year_month_fraction,
        ss_claim_factor=run.ss_claim_factor,
        fra_for_birth_year=run.fra_for_birth_year,
        ss_spousal_excess_factor=run.ss_spousal_excess_factor,
        ss_survivor_reduction_factor=run.ss_survivor_reduction_factor,
        ss_funding_factor=run.ss_funding_factor,
        rental_book=run.rental_book,
    )
    yf.earned_base = _stage5.earned_base
    yf.net_earned_taxable = _stage5.net_earned_taxable
    yf.pretax_contributions_yr = _stage5.pretax_contributions
    yf.half_se_ded = _stage5.half_se_ded
    yf.sehi_ded = _stage5.sehi_ded
    tx.qbi_ded = _stage5.qbi_ded
    yf.payroll_tax = _stage5.payroll_tax
    yf.business_expenses_yr = _stage5.business_expenses_yr
    yf.h_ss = _stage5.h_ss
    yf.w_ss = _stage5.w_ss
    yf.pension = _stage5.pension
    yf.wife_single_ann = _stage5.wife_single_ann
    yf.wife_joint_ann = _stage5.wife_joint_ann
    yf.h_single_ann = _stage5.h_single_ann
    yf.h_joint_ann = _stage5.h_joint_ann
    yf.equity_events = _stage5.equity_events
    yf.di_taxable = _stage5.di_taxable
    yf.di_cash = _stage5.di_cash
    yf.rental_year = _stage5.rental_year
    if yf.rental_year is not None:
        # Sale proceeds go to the taxable account like a home sale's; the
        # operating cash (and any underwater sale) reaches the gap below.
        yf.rental_deposited = _rental.deposit_sale_proceeds(c, row, bal, bal_basis_free, yf.rental_year, run.rental_book)
    if yf.earned_base > 0:
        emit(EvIncome(year, 'earned', yf.earned_base, c['entity']))


def _step_spending_and_rmd(run, st, yf, tx):
    """Stages 6-7: spending need, health premiums, RMDs, QCD and DAF, and the portfolio income split."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    # ── Spending + RMD sizing/application (design doc Stages 6+7, merged) ──
    # These were split by ~270 lines in the legacy engine (RMD sizing feeds
    # QCD, which feeds total_spend_need, before RMD application finally
    # ran); see spending_and_rmd.py's module docstring for why they are
    # now one extracted function/module instead, and why the internal
    # statement order is preserved exactly rather than reordered.
    _spending_rmd = _apply_spending_and_rmd(
        c, year=year, h_age=yf.h_age, w_age=yf.w_age, h_alive=yf.h_alive, w_alive=yf.w_alive,
        n_alive=yf.n_alive, filing=st.filing_status, bal=bal, row=row,
        net_earned_taxable=yf.net_earned_taxable, half_se_ded=yf.half_se_ded, sehi_ded=yf.sehi_ded,
        pension=yf.pension, wife_single_ann=yf.wife_single_ann, wife_joint_ann=yf.wife_joint_ann,
        h_single_ann=yf.h_single_ann, h_joint_ann=yf.h_joint_ann, note_int_yr=yf.note_int_yr,
        h_ss=yf.h_ss, w_ss=yf.w_ss, business_expenses_yr=yf.business_expenses_yr,
        lifetime_exemption_used=st.lifetime_exemption_used,
        spend_guardrail_state=st.spend_guardrail_state,
        recent_gift_totals=st.recent_gift_totals,
        spending_factor=run.spending_factor, survivor_factor=run.survivor_factor,
        infl_factor=run.infl_factor, infl_ratio=run.infl_ratio, path_factor=run.path_factor,
        next_housing_for_year=functools.partial(_housing_next.next_housing_for_year, c, run.infl_ratio),
        medicare_month_fraction=run.medicare_month_fraction,
        taxable_portfolio_income_for_year=run.taxable_portfolio_income_for_year,
        emit=emit,
        converted_home_share=(run.rental_book.converted_home_share(year)
                              if run.rental_book is not None else 0.0),
    )
    if yf.rental_year is not None:
        # WP12.3: the converted home's carrying costs the spending stage
        # moved out of spending join its Schedule E and cash flow.
        _conv_costs = _spending_rmd.converted_home_costs
        if _conv_costs:
            yf.rental_year = run.rental_book.with_carrying_costs(
                yf.rental_year, _conv_costs,
                float((c.get('mort_interest_schedule') or {}).get(year, 0.0) or 0.0) * _conv_costs['share'],
                _rental.converted_link_interest(
                    run.rental_book.converted_links, bal.get('_liability_balances') or {}, year)
                * _conv_costs['share'])
        _rental.write_flow_fields(row, yf.rental_year, yf.rental_deposited)
        _rental.annotate_owners(row, run.rental_book)
        if run.rental_book.link_warnings:
            row['rental_loan_link_warnings'] = list(run.rental_book.link_warnings)
    # Multi-year state: must be reassigned here, not just read, so next
    # year's call sees this year's update (same reasoning as Stage 3's
    # cst_balance/startup -- see Stage3Result's docstring).
    st.lifetime_exemption_used = _spending_rmd.lifetime_exemption_used
    st.spend_guardrail_state = _spending_rmd.spend_guardrail_state
    # This-year outputs read by later stages (withdrawal cascade, Stage 9's
    # ACA/wellness patch, Roth conversion planner, spending-tier reporting).
    yf.total_spend_need = _spending_rmd.total_spend_need
    yf.spend = _spending_rmd.spend
    yf.rec_extra = _spending_rmd.rec_extra
    yf.lump_yr = _spending_rmd.lump_yr
    yf.mort_yr = _spending_rmd.mort_yr
    yf.re_tax_yr = _spending_rmd.re_tax_yr
    yf.rent_yr = _spending_rmd.rent_yr
    yf.housing_operating_yr = _spending_rmd.housing_operating_yr
    yf.ltc_prem_yr = _spending_rmd.ltc_prem_yr
    yf.business_expenses_yr = _spending_rmd.business_expenses_yr
    yf.rmd_h = _spending_rmd.rmd_h
    yf.rmd_w = _spending_rmd.rmd_w
    yf.rmd_taxable_total = _spending_rmd.rmd_taxable_total
    yf.heloc_interest_yr = _spending_rmd.heloc_interest_yr
    yf.heloc_repayment_principal_yr = _spending_rmd.heloc_repayment_principal_yr
    yf.heloc_draw_yr = _spending_rmd.heloc_draw_yr
    yf.bridge_people = _spending_rmd.bridge_people
    yf.bridge_premium_gross = _spending_rmd.bridge_premium_gross
    bridge_premium_yr = _spending_rmd.bridge_premium_yr
    yf.aca_ptc_pre_conversion = _spending_rmd.aca_ptc_pre_conversion
    yf.aca_ptc_yr = _spending_rmd.aca_ptc_yr
    yf.partb_yr = _spending_rmd.partb_yr
    yf.partd_yr = _spending_rmd.partd_yr
    yf.partg_yr = _spending_rmd.partg_yr
    yf.medicare_fraction_people = _spending_rmd.medicare_fraction_people
    yf.h_medicare_frac = _spending_rmd.h_medicare_frac
    yf.w_medicare_frac = _spending_rmd.w_medicare_frac
    yf.wellness_shock_yr = _spending_rmd.wellness_shock_yr
    yf.wellness_base_yr = _spending_rmd.wellness_base_yr
    yf.wellness_premium_yr = _spending_rmd.wellness_premium_yr
    yf.wellness_transaction_premium_yr = _spending_rmd.wellness_transaction_premium_yr
    yf.wellness_detail_budget_yr = _spending_rmd.wellness_detail_budget_yr
    yf.wellness_medical_yr = _spending_rmd.wellness_medical_yr
    yf.wellness_dental_yr = _spending_rmd.wellness_dental_yr
    yf.wellness_vision_yr = _spending_rmd.wellness_vision_yr
    yf.wellness_rx_otc_yr = _spending_rmd.wellness_rx_otc_yr
    yf.wellness_other_yr = _spending_rmd.wellness_other_yr
    yf.portfolio_ordinary = _spending_rmd.portfolio_ordinary
    if yf.seed_yr is not None and float(yf.seed_yr.get('gain_ordinary') or 0.0) > 0:
        # Net short-term gain already realized this year (ledger): ordinary investment income, so it reaches
        # AGI, the bracket maths, NII and state tax, and the Roth-conversion sizing sees it.
        yf.portfolio_ordinary = yf.portfolio_ordinary + float(yf.seed_yr['gain_ordinary'])
        row['realized_ledger_ordinary_gain'] = float(yf.seed_yr['gain_ordinary'])
    yf.portfolio_qualified = _spending_rmd.portfolio_qualified
    run.qualified_dividends_by_year[year] = yf.portfolio_qualified
    yf.portfolio_tax_exempt = _spending_rmd.portfolio_tax_exempt
    yf.qcd_total_yr = _spending_rmd.qcd_total_yr
    yf.daf_contrib_yr = _spending_rmd.daf_contrib_yr
    yf.daf_gift_requested = _spending_rmd.daf_gift_requested
    yf.daf_is_inkind = _spending_rmd.daf_is_inkind
    yf.daf_grant_yr = _spending_rmd.daf_grant_yr


def _step_roth_conversion(run, st, yf, tx):
    """Stage 8: Roth conversion, between the rental passive-loss sizing preview and its final settlement."""
    c = run.c
    emit = run.emit
    rows = run.rows
    year = yf.year
    row = yf.row
    bal = st.balances
    bal_basis_free = st.basis_free_balances
    # ── Rental passive-loss limit, conversion-sizing preview (WP12.2) ───
    # Design 2026-10-05 section 4: the conversion is sized with the rental
    # allowance at the MAGI before the conversion; the final step below
    # uses the actual MAGI and logs the (bounded) difference.
    if yf.rental_year is not None:
        yf.rental_magi_terms = dict(
            net_earned_taxable=yf.net_earned_taxable, sehi_ded=yf.sehi_ded,
            rmd_taxable_total=yf.rmd_taxable_total, pension=yf.pension,
            wife_single_ann=yf.wife_single_ann, wife_joint_ann=yf.wife_joint_ann,
            h_single_ann=yf.h_single_ann, h_joint_ann=yf.h_joint_ann, note_int_yr=yf.note_int_yr,
            portfolio_ordinary=yf.portfolio_ordinary, portfolio_qualified=yf.portfolio_qualified,
            equity_ordinary_income=yf.equity_events['ordinary_income'], di_taxable=yf.di_taxable,
            capital_gains=(float(row.get('_home_sale_taxable_gain_pending', 0.0) or 0.0)
                           + yf.rental_year.total('unrecaptured_1250_gain')
                           + yf.rental_year.total('capital_gain')))
        yf.rental_sizing_magi = _rental_passive_magi(c, roth_conv=0.0, **yf.rental_magi_terms)
        yf.rental_sizing = run.rental_book.passive_result(yf.rental_year, yf.rental_sizing_magi, st.filing_status)
        yf.conv_portfolio_ordinary = yf.portfolio_ordinary + _rental.ordinary_income(yf.rental_year, yf.rental_sizing)
    else:
        yf.conv_portfolio_ordinary = yf.portfolio_ordinary

    # ── Roth Conversions (design doc Stage 8, extracted) ────────────────
    # See roth_conversion_and_agi_tax.py's apply_roth_conversion_stage
    # docstring for why the DAF in-kind gift is bundled into the same
    # function/call.
    _stage8 = _apply_roth_conversion_stage(
        c, bal, bal_basis_free, row,
        year=year, filing=st.filing_status, h_age=yf.h_age, w_age=yf.w_age,
        h_alive=yf.h_alive, w_alive=yf.w_alive,
        earned_base=yf.earned_base, net_earned_taxable=yf.net_earned_taxable,
        pretax_contributions=yf.pretax_contributions_yr,
        half_se_ded=yf.half_se_ded, sehi_ded=yf.sehi_ded, h_ss=yf.h_ss, w_ss=yf.w_ss,
        rmd_taxable_total=yf.rmd_taxable_total, pension=yf.pension,
        wife_single_ann=yf.wife_single_ann, wife_joint_ann=yf.wife_joint_ann,
        h_single_ann=yf.h_single_ann, h_joint_ann=yf.h_joint_ann,
        note_int_yr=yf.note_int_yr, note_princ_yr=yf.note_princ_yr,
        total_spend_need=yf.total_spend_need, spend=yf.spend,
        portfolio_ordinary=yf.conv_portfolio_ordinary, portfolio_qualified=yf.portfolio_qualified,
        portfolio_tax_exempt=yf.portfolio_tax_exempt, bridge_people=yf.bridge_people,
        daf_is_inkind=yf.daf_is_inkind, daf_gift_requested=yf.daf_gift_requested,
        daf_contrib_yr=yf.daf_contrib_yr,
        inflate_brackets_fn=run.inflate_brackets_path, standard_deduction_fn=run.standard_deduction_path,
        compute_fed_tax_fn=run.compute_fed_tax_path, emit=emit,
        rows=rows, medicare_fraction_people=yf.medicare_fraction_people,
        h_medicare_frac=yf.h_medicare_frac, w_medicare_frac=yf.w_medicare_frac,
        irmaa_surcharge_fn=run.irmaa_surcharge_path,
    )
    yf.roth_conv = _stage8.roth_conv
    yf.daf_contrib_yr = _stage8.daf_contrib_yr

    # ── Rental passive-loss limit, final (WP12.2) ───────────────────────
    # Actual MAGI (with the conversion); commits the suspended-loss
    # carryforward. The allowed Schedule E amount, the unrecaptured 1250
    # gain and a 1231 sale loss are ordinary income of the investment kind
    # (AGI, state, NII), so they ride on portfolio_ordinary from here on;
    # the spending stage's own row['portfolio_ordinary_income'] is unchanged.
    if yf.rental_year is not None:
        _rental_magi = _rental_passive_magi(c, roth_conv=yf.roth_conv, **yf.rental_magi_terms)
        _rental_passive = run.rental_book.settle_passive(yf.rental_year, _rental_magi, st.filing_status)
        yf.portfolio_ordinary = yf.portfolio_ordinary + _rental.ordinary_income(yf.rental_year, _rental_passive)
        _rental.write_passive_fields(row, _rental_passive, _rental_magi, yf.rental_sizing, yf.rental_sizing_magi)


def _step_agi_and_tax(run, st, yf, tx):
    """Stage 9: AGI, deductions and the provisional tax stack the withdrawal cascade re-solves."""
    c = run.c
    emit = run.emit
    rows = run.rows
    year = yf.year
    row = yf.row
    bal = st.balances
    # ── AGI / Tax (design doc Stage 9, extracted) ────────────────────────
    # See roth_conversion_and_agi_tax.py's apply_agi_and_tax docstring:
    # total_tax (and the agi/taxable_inc/fed_tax/state_tax it is built
    # from) is provisional here -- the still-inline withdrawal cascade
    # below both mutates agi/taxable_inc further and finalizes total_tax
    # only after its own LTCG/NIIT fixed point converges.
    _stage9 = _apply_agi_and_tax(
        c, bal, row, rows,
        year=year, filing=st.filing_status, h_age=yf.h_age, w_age=yf.w_age,
        h_alive=yf.h_alive, w_alive=yf.w_alive, n_alive=yf.n_alive,
        home_val=st.home_value, payroll_tax=yf.payroll_tax,
        net_earned_taxable=yf.net_earned_taxable, half_se_ded=yf.half_se_ded, sehi_ded=yf.sehi_ded,
        rmd_taxable_total=yf.rmd_taxable_total, roth_conv=yf.roth_conv, pension=yf.pension,
        wife_single_ann=yf.wife_single_ann, wife_joint_ann=yf.wife_joint_ann,
        h_single_ann=yf.h_single_ann, h_joint_ann=yf.h_joint_ann, h_ss=yf.h_ss, w_ss=yf.w_ss,
        note_int_yr=yf.note_int_yr, portfolio_ordinary=yf.portfolio_ordinary,
        portfolio_qualified=yf.portfolio_qualified, portfolio_tax_exempt=yf.portfolio_tax_exempt,
        equity_events=yf.equity_events, di_taxable=yf.di_taxable, qbi_ded=tx.qbi_ded,
        bridge_people=yf.bridge_people, aca_ptc_pre_conversion=yf.aca_ptc_pre_conversion,
        aca_ptc_yr=yf.aca_ptc_yr, bridge_premium_gross=yf.bridge_premium_gross,
        partb_yr=yf.partb_yr, partd_yr=yf.partd_yr, partg_yr=yf.partg_yr,
        wellness_transaction_premium_yr=yf.wellness_transaction_premium_yr,
        wellness_detail_budget_yr=yf.wellness_detail_budget_yr,
        wellness_premium_yr=yf.wellness_premium_yr, wellness_base_yr=yf.wellness_base_yr,
        total_spend_need=yf.total_spend_need,
        spend=yf.spend, rec_extra=yf.rec_extra, lump_yr=yf.lump_yr, mort_yr=yf.mort_yr,
        rent_yr=yf.rent_yr, housing_operating_yr=yf.housing_operating_yr, re_tax_yr=yf.re_tax_yr,
        ltc_prem_yr=yf.ltc_prem_yr, wellness_shock_yr=yf.wellness_shock_yr,
        heloc_interest_yr=yf.heloc_interest_yr, heloc_repayment_principal_yr=yf.heloc_repayment_principal_yr,
        business_expenses_yr=yf.business_expenses_yr,
        wellness_medical_yr=yf.wellness_medical_yr, wellness_dental_yr=yf.wellness_dental_yr,
        wellness_vision_yr=yf.wellness_vision_yr, wellness_rx_otc_yr=yf.wellness_rx_otc_yr,
        wellness_other_yr=yf.wellness_other_yr, qcd_total_yr=yf.qcd_total_yr, daf_grant_yr=yf.daf_grant_yr,
        daf_contrib_yr=yf.daf_contrib_yr, daf_deduction_carryforward=st.daf_deduction_carryforward,
        medicare_fraction_people=yf.medicare_fraction_people, h_medicare_frac=yf.h_medicare_frac,
        w_medicare_frac=yf.w_medicare_frac,
        standard_deduction_fn=run.standard_deduction_path, compute_fed_tax_fn=run.compute_fed_tax_path,
        irmaa_surcharge_fn=run.irmaa_surcharge_path, irmaa_tier_fn=run.irmaa_tier_path, emit=emit,
    )
    # Multi-year state: must be reassigned here, same reasoning as every
    # other cross-year local in this loop (Stage 3's cst_balance/startup,
    # Stage 6's lifetime_exemption_used/spend_guardrail_state, ...).
    st.daf_deduction_carryforward = _stage9.daf_deduction_carryforward
    # This-year outputs read by the still-inline withdrawal cascade
    # (agi/taxable_inc/fed_tax/state_tax/total_tax/... are re-mutated
    # there as its elective-withdrawal sizing loop and LTCG/NIIT fixed
    # point run), by the already-extracted Stage 11 (AMT/equity-comp)
    # and Stage 12 (effective marginal rate) which run after it, and by
    # the still-inline DAF-carryforward make-up pass further down.
    yf.total_spend_need = _stage9.total_spend_need
    tx.ss_taxable = _stage9.ss_taxable
    tx.ss_total = _stage9.ss_total
    tx.agi = _stage9.agi
    tx.taxable_inc = _stage9.taxable_inc
    tx.fed_tax = _stage9.fed_tax
    tx.state_tax = _stage9.state_tax
    tx.niit = _stage9.niit
    tx.irmaa_yr = _stage9.irmaa_yr
    irmaa_magi = _stage9.irmaa_magi
    tx.irmaa_magi_current = _stage9.irmaa_magi_current
    tx.n_medicare = _stage9.n_medicare
    tx.total_tax_pre_niit = _stage9.total_tax_pre_niit
    tx.total_tax = _stage9.total_tax
    tx.std_ded = _stage9.std_ded
    tx.item_ded = _stage9.item_ded
    tx.medical_ded = _stage9.medical_ded
    tx.medical_expense_yr = _stage9.medical_expense_yr
    tx.ded = _stage9.ded
    tx.qbi_ded = _stage9.qbi_ded
    yf.sehi_ded = _stage9.sehi_ded
    tx.char = _stage9.char
    tx.daf_agi_limit_pct = _stage9.daf_agi_limit_pct
    tx.daf_agi_limit = _stage9.daf_agi_limit
    tx.daf_deduction_yr = _stage9.daf_deduction_yr
    tx.retirement_dist = _stage9.retirement_dist
    tx.earned_net = _stage9.earned_net
    tx.nonqual_ann = _stage9.nonqual_ann
    tx.h_over_65 = _stage9.h_over_65
    tx.home_sale_ltcg_gain = _stage9.home_sale_ltcg_gain
    tx.home_sale_ltcg_tax = _stage9.home_sale_ltcg_tax
    gross_income = _stage9.gross_income
    net_income = _stage9.net_income


def _step_sale_gain_stack(run, st, yf, tx):
    """Rental, other-asset, note and ledger sale gains stacked on the brackets, with their tax."""
    c = run.c
    year = yf.year
    row = yf.row
    (tx.note_gains, tx.note_stack_share, tx.oa_gains, tx.oa_stacked_tax, tx.other_fixed_tax,
     tx.rental_state_taxed_gain, tx.stack_gains, tx.stack_tax_total, tx.state_investment_inc, tx.state_tax_at,
     tx.home_sale_ltcg_gain, tx.home_sale_ltcg_tax, tx.irmaa_magi_current, tx.sale_gain_in_agi, tx.total_tax,
     tx.total_tax_pre_niit) = _year_rental_sale_and_gain_stack_tax(
        _compute_fed_tax_path=run.compute_fed_tax_path, _fed_brackets_path=run.fed_brackets_path,
        _note_paid=yf.note_paid, _ordinary_fed_tax_path=run.ordinary_fed_tax_path, _rental_book=run.rental_book,
        _rental_year=yf.rental_year, _seed_yr=yf.seed_yr, agi=tx.agi, c=c, earned_net=tx.earned_net, filing=st.filing_status,
        h_over_65=tx.h_over_65, home_sale_ltcg_gain=tx.home_sale_ltcg_gain,
        home_sale_ltcg_tax=tx.home_sale_ltcg_tax, irmaa_magi_current=tx.irmaa_magi_current,
        nonqual_ann=tx.nonqual_ann, note_int_yr=yf.note_int_yr, portfolio_ordinary=yf.portfolio_ordinary,
        portfolio_qualified=yf.portfolio_qualified, retirement_dist=tx.retirement_dist, roth_conv=yf.roth_conv,
        row=row, ss_taxable=tx.ss_taxable, state_tax=tx.state_tax, taxable_inc=tx.taxable_inc,
        total_tax=tx.total_tax, total_tax_pre_niit=tx.total_tax_pre_niit, year=year)
    # ── Apply Trust portfolio growth BEFORE withdrawal cascade ────────────
    # (Trust growth is now applied at end-of-year with all other accounts below)


def _step_cash_gap(run, st, yf, tx):
    """Stage 10 #0: working-balance transfers and the year's spending gap."""
    c = run.c
    year = yf.year
    row = yf.row
    bal = st.balances
    # ── Spending gap and withdrawal cascade (design doc Stage 10, sub-stage #0) ──
    yf.other_cash_need_yr = float(row.get('other_cash_need_yr', 0.0) or 0.0)
    # Checking accounts and credit cards move to the year's standard balance (src/working_balances.py). The
    # cash need is the part the withdrawal order funds; the part freed goes to the first taxable account.
    if (c.get('checking_std_balance') is not None or c.get('checking_change_pct')
            or c.get('cc_std_balance') is not None or c.get('cc_change_pct')):
        _wb_need = _working_balance_transfer.apply_working_balance_transfers(
            c, bal, year, account_deposits=row['_account_deposits'],
            account_deposit_sources=row['_account_deposit_sources'], account_withdrawals=row['_account_withdrawals'])
        row['working_balance_cash_need'] = _wb_need
        yf.other_cash_need_yr += _wb_need
    tx.gap = _apply_gap_assembly(
        c, bal, row,
        year=year, h_ss=yf.h_ss, w_ss=yf.w_ss, pension=yf.pension,
        wife_single_ann=yf.wife_single_ann, wife_joint_ann=yf.wife_joint_ann,
        h_single_ann=yf.h_single_ann, h_joint_ann=yf.h_joint_ann,
        note_princ_yr=yf.note_princ_yr, note_int_yr=yf.note_int_yr,
        rmd_taxable_total=yf.rmd_taxable_total, earned_base=yf.earned_base,
        equity_events=yf.equity_events, di_cash=yf.di_cash,
        total_spend_need=yf.total_spend_need, total_tax=tx.total_tax,
        other_cash_need_yr=yf.other_cash_need_yr, rec_extra=yf.rec_extra, lump_yr=yf.lump_yr,
        heloc_draw_yr=yf.heloc_draw_yr, heloc_interest_yr=yf.heloc_interest_yr,
        heloc_repayment_principal_yr=yf.heloc_repayment_principal_yr,
        rental_cash=None if yf.rental_year is None else _rental.net_cash_flow(yf.rental_year),
        pretax_contributions=yf.pretax_contributions_yr,
    )


def _step_hsa_draws(run, st, yf, tx):
    """Stage 10 #1-#3: HSA priority draws and the HSA-reimbursement medical-deduction correction."""
    c = run.c
    year = yf.year
    row = yf.row
    bal = st.balances
    # ── Withdrawal Cascade — order matches client_data.csv Withdrawal Policy ──
    # Priority 1: RMD  (handled above, already applied to income)
    # Priority 2: HSA  (scheduled window draw, not gap-dependent)
    # Priority 3: IRA elective (gross-up; draws down pre-tax before forced RMDs grow)
    # Priority 4: Taxable/trust (above reserve floor; pro-rata by spouse/member)
    # Priority 5: Roth (tax-free last resort; maximise tax-free growth)
    # Priority 6: Home equity tap

    buf_yrs = liquidity_buffer_years_for_year(c, year)

    # ── Priorities 1b + 2: HSA priority draws (design doc Stage 10, sub-stages #1-#2) ──
    _hsa_priority = _apply_hsa_priority_draws(
        c, bal, row,
        year=year, medical_expense_yr=tx.medical_expense_yr,
        hsa_bank_balance=st.hsa_bank_balance, gap=tx.gap, spend=yf.spend,
    )
    tx.gap = _hsa_priority.gap
    st.hsa_bank_balance = _hsa_priority.hsa_bank_balance
    cl_hsa_wd = _hsa_priority.cl_hsa_wd
    yf.hsa_wd = _hsa_priority.hsa_wd

    # ── HSA-reimbursement medical-deduction correction (design doc Stage 10, sub-stage #3) ──
    # See withdrawal_cascade_hsa_reimbursement_correction.py's
    # apply_hsa_reimbursement_correction docstring for the full
    # rationale, including the load-bearing positional precondition
    # (must run after Priority 2, before Priority 3) and the two
    # historical regression bugs this exact position guards against.
    _hsa_reimb = _apply_hsa_reimbursement_correction(
        row, year=year, filing=st.filing_status, hsa_wd=yf.hsa_wd,
        medical_expense_yr=tx.medical_expense_yr, medical_ded=tx.medical_ded, agi=tx.agi,
        item_ded=tx.item_ded, ded=tx.ded, std_ded=tx.std_ded, qbi_ded=tx.qbi_ded, qbi_elig=c['qbi_elig'],
        fed_tax=tx.fed_tax, state_tax=tx.state_tax, payroll_tax=yf.payroll_tax, irmaa_yr=tx.irmaa_yr,
        home_sale_ltcg_tax=tx.home_sale_ltcg_tax, taxable_inc=tx.taxable_inc,
        total_tax_pre_niit=tx.total_tax_pre_niit, total_tax=tx.total_tax, gap=tx.gap,
        total_spend_need=yf.total_spend_need, other_cash_need_yr=yf.other_cash_need_yr,
        brk_inf=c['brk_inf'], compute_fed_tax_fn=run.compute_fed_tax_path,
        other_fixed_tax=tx.other_fixed_tax,
    )
    tx.gap = _hsa_reimb.gap
    tx.fed_tax = _hsa_reimb.fed_tax
    tx.taxable_inc = _hsa_reimb.taxable_inc
    tx.total_tax_pre_niit = _hsa_reimb.total_tax_pre_niit
    tx.total_tax = _hsa_reimb.total_tax
    tx.item_ded = _hsa_reimb.item_ded
    tx.ded = _hsa_reimb.ded
    tx.medical_ded = _hsa_reimb.medical_ded


def _step_pretax_and_taxable_draws(run, st, yf, tx):
    """Stage 10 #4-#5: Priority 3 pre-tax elective draw, then Priority 4 taxable/trust draw."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    yf.early_dist_fn = run.early_dist_tax_fn_for_year(year)
    # ── Priority 3: Pre-tax elective withdrawal (design doc Stage 10, sub-stage #4) ──
    yf.priority3 = _apply_priority_3_pretax_elective(
        c, bal, row,
        year=year, filing=st.filing_status, gap=tx.gap, agi=tx.agi, taxable_inc=tx.taxable_inc,
        fed_tax=tx.fed_tax, state_tax=tx.state_tax, payroll_tax=yf.payroll_tax, irmaa_yr=tx.irmaa_yr,
        total_tax_pre_niit=tx.total_tax_pre_niit, irmaa_magi_current=tx.irmaa_magi_current,
        retirement_dist=tx.retirement_dist, rmd_h=yf.rmd_h, rmd_w=yf.rmd_w, spend=yf.spend,
        ss_taxable=tx.ss_taxable, earned_net=tx.earned_net, note_int_yr=yf.note_int_yr,
        portfolio_ordinary=yf.portfolio_ordinary, portfolio_qualified=yf.portfolio_qualified,
        nonqual_ann=tx.nonqual_ann, roth_conv=yf.roth_conv, h_over_65=tx.h_over_65,
        brk_inf=c['brk_inf'], inflate_brackets_fn=run.inflate_brackets_path,
        ira_elective_tax_delta_fn=run.ira_elective_ordinary_tax_delta,
        other_fixed_tax=tx.other_fixed_tax,
        early_dist_tax_fn=yf.early_dist_fn,
    )
    tx.gap = yf.priority3.gap
    tx.agi = yf.priority3.agi
    tx.taxable_inc = yf.priority3.taxable_inc
    tx.fed_tax = yf.priority3.fed_tax
    tx.state_tax = yf.priority3.state_tax
    tx.total_tax_pre_niit = yf.priority3.total_tax_pre_niit
    tx.irmaa_magi_current = yf.priority3.irmaa_magi_current
    yf.ira_wd = yf.priority3.ira_wd
    yf.h_ira_elective = yf.priority3.h_ira_elective
    yf.w_ira_elective = yf.priority3.w_ira_elective
    yf.pretax_by_account = yf.priority3.pretax_by_account
    yf.ira_tax_true_up_iterations = yf.priority3.ira_tax_true_up_iterations
    # Reused unchanged by Priority 4b (sub-stage #7) below -- only ever
    # computed here, when this sub-stage's own `gap > 0` guard fires.
    yf.top_24_yr = yf.priority3.top_24_yr
    yf.irmaa_thr_yr = yf.priority3.irmaa_thr_yr
    yf.marg = yf.priority3.marg
    yf.ira_taxable_inc_orig = yf.priority3.ira_taxable_inc_orig
    yf.ira_retirement_dist_orig = yf.priority3.ira_retirement_dist_orig

    # ── Priority 4: Taxable/trust withdrawal (design doc Stage 10, sub-stage #5) ──
    _taxable_trust = _apply_taxable_trust_withdrawal(
        c, bal, row, year=year, gap=tx.gap, spend=yf.spend, emit=emit,
        basis_free=st.basis_free_balances,
    )
    tx.gap = _taxable_trust.gap
    yf.trust_wd = _taxable_trust.trust_wd
    yf.ht_wd = _taxable_trust.ht_wd
    yf.wt_wd = _taxable_trust.wt_wd
    yf.trust_by_account = _taxable_trust.trust_by_account


def _step_investment_tax(run, st, yf, tx):
    """Stage 10 #6: the LTCG/NIIT fixed point on taxable draws, with its Social Security and state-tax addends."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    bal_basis_free = st.basis_free_balances
    # ── LTCG/NIIT fixed-point funding on taxable withdrawals ────────────
    # A taxable draw can create LTCG and NIIT; paying those taxes can in turn
    # require another taxable draw.  Earlier versions added the first LTCG/
    # NIIT result to the gap and let the next bucket fund it, which subtly
    # shifted depletion into pre-tax/Roth.  This bounded loop re-solves the
    # taxable-draw/investment-tax coupling before moving on.
    # (design doc Stage 10, sub-stage #6 -- see
    # withdrawal_cascade_investment_tax.py's apply_investment_tax_cascade
    # docstring, and cap_loss_carryforward's threading note on
    # WithdrawalCascadeInvestmentTaxResult specifically.)
    def _aca_ptc_with_gain(extra_magi, _agi=tx.agi + tx.sale_gain_in_agi):
        return _gain_stacking.aca_ptc_with_gain(c, year, extra_magi, _agi, yf.portfolio_tax_exempt, tx.ss_total,
                                                tx.ss_taxable, yf.bridge_people)

    def _ss_extra_from_gain(extra_gain, _non_ss=tx.agi - tx.ss_taxable + tx.sale_gain_in_agi):
        return _gain_stacking.ss_extra_from_gain(tx.ss_total, _non_ss, extra_gain, yf.portfolio_tax_exempt, st.filing_status)

    _inv_tax = _apply_investment_tax_cascade(
        c, bal, bal_basis_free, row,
        year=year, gap=tx.gap, agi=tx.agi + tx.sale_gain_in_agi, taxable_inc=tx.taxable_inc, filing=st.filing_status,
        total_tax_pre_niit=tx.total_tax_pre_niit, total_spend_need=yf.total_spend_need,
        other_cash_need_yr=yf.other_cash_need_yr,
        home_sale_ltcg_tax=tx.home_sale_ltcg_tax, home_sale_ltcg_gain=tx.home_sale_ltcg_gain,
        niit=tx.niit, cap_loss_carryforward_st=st.cap_loss_carryforward_st,
        cap_loss_carryforward_lt=st.cap_loss_carryforward_lt,
        trust_wd=yf.trust_wd, ht_wd=yf.ht_wd, wt_wd=yf.wt_wd, trust_by_account=yf.trust_by_account,
        note_int_yr=yf.note_int_yr, portfolio_ordinary=yf.portfolio_ordinary,
        portfolio_qualified=yf.portfolio_qualified, spend=yf.spend, emit=emit,
        bracket_factor_fn=run.bracket_factor_for_year, compute_fed_tax_fn=run.compute_fed_tax_path,
        aca_ptc_fn=_aca_ptc_with_gain if yf.bridge_people > 0 else None,
        ss_extra_fn=_ss_extra_from_gain if tx.ss_total > 0 else None,
        # The stage-9 state base carries no capital gain: the cascade adds state tax on the
        # year's net gain (home sale, ledger, brokerage draws), stacked above the rental sale's
        # long-term gain, which apply_sale_tax already state-taxed.
        # The stacked (short-term / collectible) gains were state-taxed on that same base, so they sit
        # under this gain too.
        state_gain_tax_fn=(lambda g, _b=tx.state_investment_inc + tx.rental_state_taxed_gain
                           + tx.stack_gains.stacked_gain:
                           tx.state_tax_at(_b + g) - tx.state_tax_at(_b)),
        state_taxed_gain_already=tx.rental_state_taxed_gain,
        # Schedule D: long-term gain is stacked on all ordinary income, the stacked gains included.
        ltcg_stack_extra=tx.stack_gains.stacked_gain,
    )
    tx.gap = _inv_tax.gap
    tx.ltcg_gain = _inv_tax.ltcg_gain
    tx.ltcg_tax = _inv_tax.ltcg_tax
    tx.niit = _inv_tax.niit
    tx.tlh_ordinary_credit = _inv_tax.tlh_ordinary_credit
    st.cap_loss_carryforward_st = _inv_tax.cap_loss_carryforward_st
    st.cap_loss_carryforward_lt = _inv_tax.cap_loss_carryforward_lt
    yf.trust_wd = _inv_tax.trust_wd
    yf.ht_wd = _inv_tax.ht_wd
    yf.wt_wd = _inv_tax.wt_wd
    yf.trust_by_account = _inv_tax.trust_by_account
    tx.total_tax = _inv_tax.total_tax
    investment_tax_iterations = _inv_tax.investment_tax_iterations
    investment_tax_funded_by_taxable = _inv_tax.investment_tax_funded_by_taxable
    # WI-024 phase 2 (Social Security): extra taxable benefit caused by the brokerage
    # gain, and the ordinary tax on it, kept through every later recombination.
    tx.ss_gain_extra = _inv_tax.ss_extra_taxable
    if tx.ss_gain_extra > 0:
        tx.total_tax_pre_niit += _inv_tax.ss_extra_tax
        tx.other_fixed_tax += _inv_tax.ss_extra_tax
        tx.ss_taxable += tx.ss_gain_extra
        row['ss_taxable'] = tx.ss_taxable
        row['ss_extra_taxable_from_brokerage_gain'] = tx.ss_gain_extra
        row['ss_extra_tax_from_brokerage_gain'] = _inv_tax.ss_extra_tax
    # State tax on the year's capital gain: a fixed addend through every later recombination.
    if _inv_tax.state_gain_tax > 0:
        tx.total_tax_pre_niit += _inv_tax.state_gain_tax
        tx.other_fixed_tax += _inv_tax.state_gain_tax
    # Federal ordinary tax on the net short-term lot gain: likewise a fixed addend.
    if _inv_tax.st_gain_tax > 0:
        tx.total_tax_pre_niit += _inv_tax.st_gain_tax
        tx.other_fixed_tax += _inv_tax.st_gain_tax
        row['st_gain_tax_from_lot_sales'] = _inv_tax.st_gain_tax


def _step_final_pretax_draw(run, st, yf, tx):
    """Stage 10 #7: Priority 4b final pre-tax draw, IRMAA MAGI, gain-stack true-ups and reported AGI."""
    c = run.c
    year = yf.year
    row = yf.row
    bal = st.balances
    # ── Priority 4b: Final pre-tax draw before any Roth withdrawal ───────
    # (design doc Stage 10, sub-stage #7 -- near-duplicate of sub-stage
    # #4 above; see withdrawal_cascade_ira_true_up.py's
    # apply_priority_4b_final_pretax_draw docstring)
    _priority4b = _apply_priority_4b_final_pretax_draw(
        c, bal, row,
        year=year, filing=st.filing_status, gap=tx.gap, agi=tx.agi, taxable_inc=tx.taxable_inc,
        fed_tax=tx.fed_tax, state_tax=tx.state_tax, payroll_tax=yf.payroll_tax, irmaa_yr=tx.irmaa_yr,
        total_tax_pre_niit=tx.total_tax_pre_niit, ltcg_tax=tx.ltcg_tax, niit=tx.niit,
        tlh_ordinary_credit=tx.tlh_ordinary_credit, total_spend_need=yf.total_spend_need,
        other_cash_need_yr=yf.other_cash_need_yr, irmaa_magi_current=tx.irmaa_magi_current,
        retirement_dist=tx.retirement_dist, rmd_h=yf.rmd_h, rmd_w=yf.rmd_w, spend=yf.spend,
        ss_taxable=tx.ss_taxable, earned_net=tx.earned_net, note_int_yr=yf.note_int_yr,
        portfolio_ordinary=yf.portfolio_ordinary, portfolio_qualified=yf.portfolio_qualified,
        nonqual_ann=tx.nonqual_ann, roth_conv=yf.roth_conv, h_over_65=tx.h_over_65,
        ira_wd=yf.ira_wd, h_ira_elective=yf.h_ira_elective, w_ira_elective=yf.w_ira_elective,
        pretax_by_account=yf.pretax_by_account, ira_tax_true_up_iterations=yf.ira_tax_true_up_iterations,
        top_24_yr=yf.top_24_yr, irmaa_thr_yr=yf.irmaa_thr_yr, marg=yf.marg,
        ira_taxable_inc_orig=yf.ira_taxable_inc_orig, ira_retirement_dist_orig=yf.ira_retirement_dist_orig,
        brk_inf=c['brk_inf'], inflate_brackets_fn=run.inflate_brackets_path,
        ira_elective_tax_delta_fn=run.ira_elective_ordinary_tax_delta,
        other_fixed_tax=tx.other_fixed_tax,
        early_dist_tax_fn=yf.early_dist_fn,
        early_dist_tax_in=yf.priority3.early_dist_tax,
    )
    tx.gap = _priority4b.gap
    tx.agi = _priority4b.agi
    tx.taxable_inc = _priority4b.taxable_inc
    tx.fed_tax = _priority4b.fed_tax
    tx.state_tax = _priority4b.state_tax
    tx.total_tax_pre_niit = _priority4b.total_tax_pre_niit
    tx.total_tax = _priority4b.total_tax
    tx.irmaa_magi_current = _priority4b.irmaa_magi_current
    # WI-024 phase 1 / FIN-001: the net gain realized by selling taxable
    # (brokerage) holdings in the cascade is part of AGI, hence of IRMAA MAGI
    # (read two years later by the lookback). Net of the capital-loss usage
    # against gains, and excluding the home/rental sale gain already added
    # above (``sale_gain_in_agi``). IRMAA only: NIIT, ACA and Social Security
    # taxation (phase 2) are deliberately unchanged. ``agi`` is not changed.
    _brokerage_gain = max(0.0, float(tx.ltcg_gain or 0.0))
    _brokerage_used = min(max(0.0, float(row.get('cap_loss_used') or 0.0)), _brokerage_gain)
    _brokerage_net_gain = max(0.0, _brokerage_gain - _brokerage_used - tx.sale_gain_in_agi)
    if tx.ss_gain_extra > 0:
        tx.irmaa_magi_current += tx.ss_gain_extra
        row['agi'] = row['agi'] + tx.ss_gain_extra
        row['irmaa_magi_current'] = tx.irmaa_magi_current
    if _brokerage_net_gain > 0:
        tx.irmaa_magi_current += _brokerage_net_gain
        row['irmaa_magi_current'] = tx.irmaa_magi_current
        row['brokerage_gain_in_irmaa_magi'] = _brokerage_net_gain
    yf.ira_wd = _priority4b.ira_wd
    yf.h_ira_elective = _priority4b.h_ira_elective
    yf.w_ira_elective = _priority4b.w_ira_elective
    yf.pretax_by_account = _priority4b.pretax_by_account
    yf.ira_tax_true_up_iterations = _priority4b.ira_tax_true_up_iterations
    if _priority4b.early_dist_tax > 0.0:
        row['early_dist_tax'] = _priority4b.early_dist_tax
    if yf.rental_year is not None:
        # The elective draws above sit under the unrecaptured 1250 gain in
        # the stack, so re-cap it at the converged taxable income.
        _cap_delta = _rental.true_up_1250_cap(
            row, yf.rental_year, run.rental_book, year=year, filing=st.filing_status, taxable_inc=tx.taxable_inc,
            fed_brackets=run.fed_brackets_path(year, st.filing_status), compute_fed_tax_fn=run.ordinary_fed_tax_path,
            qualified_dividends=yf.portfolio_qualified)
        if _cap_delta:
            tx.total_tax_pre_niit += _cap_delta
            tx.total_tax += _cap_delta
            tx.gap += _cap_delta
            row['total_tax'] = tx.total_tax
            row['total_cash_need'] = yf.total_spend_need + tx.total_tax + yf.other_cash_need_yr
    if tx.stack_gains.stacked_gain > 0:
        # The elective draws sized above sit under the collectible / short-term gain in the stack: re-tax it at
        # the converged taxable income (as the rental 1250 cap is), and fund the difference.
        _oa_delta = tx.oa_stacked_tax(tx.taxable_inc, tx.agi).total - tx.stack_tax_total
        if abs(_oa_delta) > 1e-9:
            tx.stack_tax_total += _oa_delta
            if tx.oa_gains.items:
                row['other_asset_sale_stacked_tax'] = tx.stack_tax_total * (1.0 - tx.note_stack_share)
            if tx.note_gains.total > 0:
                row['note_gain_stacked_tax'] = tx.stack_tax_total * tx.note_stack_share
            tx.other_fixed_tax += _oa_delta
            tx.total_tax_pre_niit += _oa_delta
            tx.total_tax += _oa_delta
            tx.gap += _oa_delta
            row['total_tax'] = tx.total_tax
            row['total_cash_need'] = yf.total_spend_need + tx.total_tax + yf.other_cash_need_yr

    if tx.sale_gain_in_agi > 0:
        # Reported AGI = the ordinary-income AGI the brackets ran on + the sale gain.
        row['agi_ordinary'] = row['agi']
        row['agi'] = row['agi'] + tx.sale_gain_in_agi
    if tx.stack_gains.stacked_gain > 0:
        # The collectible / short-term gain is income too (taxed above as a fixed amount, not in the brackets).
        row.setdefault('agi_ordinary', row['agi'])
        row['agi'] = row['agi'] + tx.stack_gains.stacked_gain


def _step_daf_makeup_and_final_sweep(run, st, yf, tx):
    """Stage 10 #8 on: DAF carryforward make-up, Priority 4c, Priority 5 and the unfunded-gap or surplus sweep."""
    c = run.c
    emit = run.emit
    year = yf.year
    row = yf.row
    bal = st.balances
    (tx.char, st.daf_deduction_carryforward, tx.daf_deduction_yr, tx.ded, tx.fed_tax, tx.gap,
     st.hsa_bank_balance, yf.hsa_wd, tx.item_ded, tx.taxable_inc, tx.total_tax) = _year_daf_makeup_and_final_sweep(
        _compute_fed_tax_path=run.compute_fed_tax_path, agi=tx.agi, bal=bal, c=c, char=tx.char,
        daf_agi_limit=tx.daf_agi_limit, daf_agi_limit_pct=tx.daf_agi_limit_pct,
        daf_deduction_carryforward=st.daf_deduction_carryforward, daf_deduction_yr=tx.daf_deduction_yr,
        ded=tx.ded, emit=emit, fed_tax=tx.fed_tax, filing=st.filing_status, gap=tx.gap,
        hsa_bank_balance=st.hsa_bank_balance, hsa_wd=yf.hsa_wd, item_ded=tx.item_ded, other_cash_need_yr=yf.other_cash_need_yr, qbi_ded=tx.qbi_ded,
        row=row, spend=yf.spend, std_ded=tx.std_ded, taxable_inc=tx.taxable_inc,
        total_spend_need=yf.total_spend_need, total_tax=tx.total_tax, year=year)


def _step_post_pass(run, st, yf, tx):
    """AMT and equity-comp true-up, effective marginal rate, cash flow, growth and net worth; appends the row."""
    c = run.c
    emit = run.emit
    rows = run.rows
    year = yf.year
    row = yf.row
    bal = st.balances
    st.amt_credit_carry, tx.total_tax = _year_post_pass_and_net_worth(
        _compute_fed_tax_path=run.compute_fed_tax_path, _equity_events=yf.equity_events,
        _equity_on=run.equity_on, _irmaa_tier_path=run.irmaa_tier_path, agi=tx.agi,
        amt_credit_carry=st.amt_credit_carry, autos_val=st.autos_value, bal=bal, c=c, cst_balance=st.cst_balance,
        ded=tx.ded, earned_net=tx.earned_net, emit=emit, fed_tax=tx.fed_tax, filing=st.filing_status, h_alive=yf.h_alive,
        h_over_65=tx.h_over_65, home_equity=yf.home_equity, home_val=st.home_value, ira_wd=yf.ira_wd,
        irmaa_magi_current=tx.irmaa_magi_current, mort_bal_yr=yf.mort_bal_yr, n_medicare=tx.n_medicare,
        nonqual_ann=tx.nonqual_ann, note_bal=st.note_balance, note_int_yr=yf.note_int_yr,
        portfolio_ordinary=yf.portfolio_ordinary, portfolio_qualified=yf.portfolio_qualified,
        portfolio_tax_exempt=yf.portfolio_tax_exempt, retirement_dist=tx.retirement_dist, roth_conv=yf.roth_conv,
        row=row, rows=rows, ss_taxable=tx.ss_taxable, ss_total=tx.ss_total, startup=st.startup_value,
        taxable_inc=tx.taxable_inc, total_tax=tx.total_tax, w_alive=yf.w_alive, year=year)


def run_deterministic_projection_stage(c):
    """Primary year-by-year projection implementation.

    Workbook, PDF, API, and scenario builds call this module as the single
    projection source of truth.
    """
    c = ensure_engine_config(c, source='project')
    if hasattr(c.get('lot_engine'), 'begin_run'):
        c['lot_engine'].begin_run()  # no lot prices or purchases carried over from an earlier run
    rows = []
    event_log = []  # append-only event log for traceability

    # Clear any cached annuity payment state (prevents stale data when
    # scenarios deep-copy c with a populated cache from the base run).
    for _sk in ['wife_pension','wife_single','wife_joint','h_single','h_joint','h_qlac','wife_qlac']:
        if _sk in c and isinstance(c[_sk], dict):
            c[_sk].pop('_pmt_cache', None)

    def emit(ev):
        event_log.append(ev)

    def _add_account_flow(target, acct, amount):
        amount = float(amount or 0.0)
        if acct and abs(amount) > 1e-9:
            target[acct] = target.get(acct, 0.0) + amount

    def _tag_deposit_source(row, acct, source, amount):
        """Record a human-readable source label for a deposit, alongside the
        existing flat `_account_deposits` total (which remains unchanged and
        is still the authoritative per-account aggregate for reconciliation).
        """
        amount = float(amount or 0.0)
        if acct and abs(amount) > 1e-9:
            sources = row.setdefault('_account_deposit_sources', {})
            sources.setdefault(acct, []).append({'source': source, 'amount': amount})

    # TCJA warning
    emit(EvWarning(0, 'TCJA_PERMANENT',
         'Federal brackets and the standard deduction reflect the One Big '
         'Beautiful Bill Act (2025), which made the TCJA individual rates '
         'permanent; thresholds are indexed forward at the plan inflation '
         'assumption. A future change in law would change Roth conversion '
         'strategy and lifetime tax estimates materially.'))

    # The year loop's values live on three objects (year_state.py, and
    # documentation/DESIGN.md section 6.7): ``st`` carries what crosses a year
    # boundary, ``yf`` and ``tx`` hold one year's values and are fresh each year.
    # ``run`` holds what is fixed for the whole run.
    st: MutableYearState = create_initial_year_state(c)
    bal = st.balances

    # Account movement is registry-driven; no role-name balance aliases are used.

    # Tracks dollars in trust accounts that carry a stepped-up (cash) basis —
    # e.g. home-sale proceeds whose gain was already taxed at sale. These are
    # drawn first and incur no further LTCG tax.
    bal_basis_free = st.basis_free_balances
    # HELOC state — initialized once before the year loop
    if '_heloc_balance' not in bal:
        bal['_heloc_balance'] = 0.0
    # Additional liabilities (auto / student_loan / heloc / other) — initialize
    # each outstanding balance once before the year loop. Stored on `bal` under a
    # private key so a liability-free plan keeps the dict empty and unchanged.
    if '_liability_balances' not in bal:
        bal['_liability_balances'] = {}
        # H2: a Liabilities row a rental carries as its loan is not counted here.
        _rental_loan_ids = _rental.linked_liability_ids(c)
        for _li_idx, _li in enumerate(c.get('liabilities', []) or []):
            _li_key = _li.get('liability_id') or f'liability_{_li_idx}'
            if _li_key in _rental_loan_ids:
                continue
            bal['_liability_balances'][_li_key] = float(_li.get('balance', 0.0) or 0.0)
    # Per-note remaining balances (Note Receivable is repeatable — one or more
    # named notes, e.g. "Quillfeather Note"). Each note amortizes on its own
    # first/last payment schedule; st.note_balance is only the aggregate
    # remaining balance shown on the balance sheet.
    _note_items = c.get('note_items') or []
    st.note_balances = {id(n): float(n.get('face_value', 0.0) or 0.0) for n in _note_items}

    # HSA expense-bank accumulation (optimization refactor, Option B):
    # cumulative substantiated unreimbursed qualified medical expense,
    # available to justify a tax-free HSA draw at any later date (the
    # "shoebox strategy" -- see documentation/archive/superpowers/plans/
    # 2026-08-26-hsa-expense-bank-and-double-dip-spec.md). Seeded from the
    # user's entered historical figure (blank means nothing entered yet, not
    # unlimited -- it accrues from here); grown every year by that year's
    # medical_expense_yr; drawn down by Priority 1b/4c's HSA draws, the two
    # sites that enforce it. Never reset across years.
    st.hsa_bank_balance = float(c.get('hsa_expense_bank')) if c.get('hsa_expense_bank') is not None else 0.0
    # The DAF deduction carryforward, lifetime exemption used, ISO credit carry,
    # spending guardrail state and recent gift totals start at their
    # MutableYearState defaults ([], 0.0, 0.0, {}, []); see year_state.py.

    # ── Survivor spending factor ────────────────────────────────────────────
    # A one-person household does not spend what a two-person household spends.
    # The factor applies to core spending and recurring extras (travel, large
    # discretionary) ONLY.
    #
    # Deliberately NOT scaled:
    #   * housing (mortgage/rent/operating/RE tax/HELOC/home improvement) —
    #     the survivor lives in the same house, so those costs do not halve;
    #   * wellness and LTC premiums — those are already built per person and
    #     drop on their own at the first death (~0.53 of the joint figure on
    #     the frozen fixture). Applying the factor on top would compound two
    #     reductions (0.53 x 0.65 ~ 0.34 of joint), which is wrong;
    #   * lumps and business expenses — neither is per-capita consumption.
    #
    # Guarded on household_size: a genuinely single-member plan has
    # w_death_yr forced to w_dob_yr ("already dead") so its w_alive is False
    # in every year. Without this guard such a household would look like a
    # permanent survivor and have its whole plan scaled, even though its
    # spend_base is already one person's spending.
    _survivor_factor_input = c.get('survivor_spend_factor', 0.65)
    try:
        _survivor_factor_input = float(_survivor_factor_input)
    except (TypeError, ValueError):
        _survivor_factor_input = 0.65
    _survivor_spend_factor = min(1.0, max(0.0, _survivor_factor_input))
    _household_is_couple = int(c.get('household_size', len(c.get('members') or []) or 1)) > 1

    # The second death is when the household ceases to exist. For a genuinely
    # single-member plan data_io forces w_death_yr into the past, so max() is
    # still that member's own death.
    _second_death_yr = max(int(c['h_death_yr']), int(c['w_death_yr']))
    # WI-308 / FIN-008: the first spousal death drives two home-sale rules --
    # a §1014 basis adjustment on the deceased's share of the residence (and
    # of any next_housing_steps purchase owned at that death), and the
    # §121(b)(4) two-year surviving-spouse $500k exclusion. Only a genuine
    # couple whose deaths fall in different years has a "first" death that a
    # survivor outlives. The adjusted bases are carried on st.
    _first_death_home_yr = min(int(c['h_death_yr']), int(c['w_death_yr']))
    if not _household_is_couple or _first_death_home_yr >= _second_death_yr:
        _first_death_home_yr = None

    # WI-023 / FIN-003: the year's qualified dividends, registered by the year
    # loop as soon as the portfolio income split is known. Every stage that
    # prices a taxable-income level through ``compute_fed_tax_path`` (stage 9,
    # Roth planner, IRA true-up, DAF/HSA corrections, effective marginal rate,
    # capital-loss offset value) then sees the same preferential stack.
    _qualified_dividends_by_year: dict[int, float] = {}

    # Advanced planning modules (Phase 3 engine integration). Gated through
    # module_enabled() — the same question every other call site asks — so the
    # engine and the sheets can never disagree about which modules are on (W7,
    # #330 F3). This deliberately replaces a raw c['opt'] read, which skipped
    # both the FORCE_* env flags and effective_enabled_modules()' prerequisite
    # auto-selection: a module auto-enabled as some other module's prerequisite
    # was on for sheet purposes while the engine still modelled it as off, so
    # its sheet was built from a projection that excluded its own subject.
    _equity_on = module_enabled(c, 'equity_compensation') and bool(c.get('equity_comp'))
    _disability_on = module_enabled(c, 'disability_income_insurance')
    # WP12.2: Rental Properties. None when the feature is off or no property is
    # entered; every rental step below is skipped then, so nothing moves.
    _rental_book = _rental.rental_book_for(c)

    # Realized-sales ledger seed (step 3b.1, src/realized_seed.py): ``None`` for an empty ledger, so nothing below
    # runs and every row is unchanged. Only the plan's first year carries it.
    _realized_seed = c.get('realized_seed') or None

    # ARC-001: calculations live in index_paths / medicare_premiums / tax_paths /
    # year_factors / social_security_factors; these are bindings to ``c`` only.
    run = _RunContext(
        c=c, rows=rows, emit=emit,
        equity_on=_equity_on, disability_on=_disability_on, rental_book=_rental_book,
        note_items=_note_items, realized_seed=_realized_seed,
        first_death_home_yr=_first_death_home_yr, second_death_yr=_second_death_yr,
        qualified_dividends_by_year=_qualified_dividends_by_year,
        path_factor=functools.partial(_index_paths.path_factor, c),
        sehi_deduction_source_amount=functools.partial(_medicare_premiums.sehi_deduction_source_amount, c),
        medicare_month_fraction=_medicare_premiums.medicare_month_fraction,
        infl_factor=functools.partial(_year_factors.infl_factor, c),
        survivor_factor=functools.partial(
            _year_factors.survivor_factor, _household_is_couple, _survivor_spend_factor),
        infl_ratio=functools.partial(_index_paths.infl_ratio, c),
        ss_ratio=functools.partial(_index_paths.ss_ratio, c),
        ss_first_claim_year_month_fraction=_ss_factors.ss_first_claim_year_month_fraction,
        fra_for_birth_year=_ss_factors.fra_for_birth_year,
        ss_claim_factor=_ss_factors.ss_claim_factor,
        ss_spousal_excess_factor=_ss_factors.ss_spousal_excess_factor,
        ss_survivor_reduction_factor=_ss_factors.ss_survivor_reduction_factor,
        bracket_factor_for_year=functools.partial(_tax_paths.bracket_factor_for_year, c),
        inflate_brackets_path=functools.partial(_tax_paths.inflate_brackets_path, c),
        fed_brackets_path=functools.partial(_tax_paths.fed_brackets_path, c),
        ordinary_fed_tax_path=functools.partial(_tax_paths.ordinary_fed_tax_path, c),
        compute_fed_tax_path=functools.partial(_tax_paths.compute_fed_tax_path, c, _qualified_dividends_by_year),
        ira_elective_ordinary_tax_delta=functools.partial(
            _tax_paths.ira_elective_ordinary_tax_delta, c, _qualified_dividends_by_year),
        standard_deduction_path=functools.partial(_tax_paths.standard_deduction_path, c),
        irmaa_surcharge_path=functools.partial(_tax_paths.irmaa_surcharge_path, c),
        irmaa_tier_path=functools.partial(_tax_paths.irmaa_tier_path, c),
        spending_factor=functools.partial(_year_factors.spending_factor, c),
        basis_stepup_fraction=functools.partial(_year_factors.basis_stepup_fraction, c),
        taxable_portfolio_income_for_year=functools.partial(_year_factors.taxable_portfolio_income_for_year, c, bal),
        early_dist_tax_fn_for_year=functools.partial(_year_factors.early_dist_tax_fn_for_year, c),
        ss_funding_factor=functools.partial(_year_factors.ss_funding_factor, c),
    )

    for year in range(c['plan_start'], c['plan_end']+1):
        yf = YearFlow(year=year)
        tx = TaxStack()
        yf.seed_yr = run.realized_seed if (run.realized_seed and int(run.realized_seed.get('year', 0)) == year) else None
        yf.h_age = year - c['h_dob_yr']
        yf.w_age = year - c['w_dob_yr']
        row = {'year': year, 'h_age': yf.h_age, 'w_age': yf.w_age, 'filing': st.filing_status}
        row['_account_opening'] = {acct_id: float(bal.get(acct_id, 0.0) or 0.0) for acct_id in c['all_acct_ids']}
        row['_account_deposits'] = {}
        row['_account_deposit_sources'] = {}
        row['_account_transfers_in'] = {}
        row['_account_transfers_out'] = {}
        row['_account_conversions_in'] = {}
        row['_account_conversions_out'] = {}
        row['_account_withdrawals'] = {}
        row['_account_growth'] = {}
        row['_account_trading_costs'] = {}
        yf.row = row

        # The year's stages, in order. Each reads and writes run/st/yf/tx (DESIGN.md section 6.7).
        _step_deaths(run, st, yf, tx)
        _step_home_and_housing_sales(run, st, yf, tx)
        _step_note_receivable(run, st, yf, tx)
        _step_income(run, st, yf, tx)
        _step_spending_and_rmd(run, st, yf, tx)
        _step_roth_conversion(run, st, yf, tx)
        _step_agi_and_tax(run, st, yf, tx)
        _step_sale_gain_stack(run, st, yf, tx)
        # Stage 10: the withdrawal cascade.
        _step_cash_gap(run, st, yf, tx)
        _step_hsa_draws(run, st, yf, tx)
        _step_pretax_and_taxable_draws(run, st, yf, tx)
        _step_investment_tax(run, st, yf, tx)
        _step_final_pretax_draw(run, st, yf, tx)
        _step_daf_makeup_and_final_sweep(run, st, yf, tx)
        # AMT/equity-comp true-up, growth and net worth; appends this year's row.
        _step_post_pass(run, st, yf, tx)
    if c.get('_record_lot_sales'):
        # Lot-sale events are NOT row keys; they ride on the config for the event log (draw forecast).
        c['_lot_sale_events'] = [ev._asdict() for ev in event_log if isinstance(ev, EvLotSale)]
    return rows
