from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, NamedTuple

from ..engine_kernels import EvLotSale, EvTax, EvWithdraw
from .. import engine_kernels as _legacy_pe
from .. import tax_kernel as _tk
from .. import tlh as _tlh
from .. import gain_harvest as _gh
from ..core import niit_tax
from ..taxes import capital_loss_ordinary_limit


class WithdrawalCascadeInvestmentTaxResult(NamedTuple):
    """Everything sub-stage #6 (design doc addendum, "step 4") produces
    that code outside it still needs.

    ``cap_loss_carryforward`` is genuine *cross-year* state, carried on
    ``MutableYearState.cap_loss_carryforward`` (seeded by
    ``create_initial_year_state``), as ``hsa_bank_balance`` is. The caller
    (``deterministic_engine._step_investment_tax``) MUST write this field
    back to that state on every call, or next year's capital-loss waterfall
    silently reads a stale (in practice, always-zero) value.

    ``ltcg_tax``/``niit``/``tlh_ordinary_credit`` are returned individually
    rather than only as the recombined ``total_tax`` -- sub-stage #7
    (Priority 4b, ``withdrawal_cascade_ira_true_up.py``) re-runs the same
    ``total_tax = total_tax_pre_niit + ltcg_tax + niit - tlh_ordinary_credit``
    recombination itself after its own true-up changes
    ``total_tax_pre_niit``, so it needs the three addends, not just their
    sum.

    ``trust_wd``/``ht_wd``/``wt_wd``/``trust_by_account`` are both inputs
    (from sub-stage #5, ``withdrawal_cascade_taxable_trust.py``) and
    outputs here -- this sub-stage's fixed-point loop can add to them on
    each iteration.
    """
    gap: float
    ltcg_gain: float
    ltcg_tax: float
    niit: float
    tlh_ordinary_credit: float
    cap_loss_carryforward: float
    trust_wd: float
    ht_wd: float
    wt_wd: float
    trust_by_account: dict[str, float]
    total_tax: float
    investment_tax_iterations: int
    investment_tax_funded_by_taxable: float
    # WI-024 phase 2 (Social Security): extra taxable benefit caused by the cascade's
    # gain and the ordinary tax on it (0.0 unless the engine supplied ss_extra_fn).
    ss_extra_taxable: float = 0.0
    ss_extra_tax: float = 0.0
    # State income tax on the year's net capital gain (0.0 unless the engine
    # supplied state_gain_tax_fn); see _InvestmentTaxState.state_gain_tax_fn.
    state_gain_tax: float = 0.0


@dataclass
class _InvestmentTaxState:
    """Small, block-scoped mutable state shared by ``_refresh_investment_
    taxes`` across every call within a single year's sub-stage #6 run.

    Replaces the original inline code's two ``nonlocal``-closures-over-
    outer-locals with an explicit object passed at each call site --
    same shape (mutate shared state, side-effecting helper), but every
    read/write is now visible at a function boundary instead of hidden
    behind ``nonlocal``. Deliberately narrow: this is the "small, private,
    module-scoped dataclass" the design doc addendum calls for, not the
    engine-wide ``YearState`` (still not needed here) nor a general
    cascade-wide state object (explicitly out of scope for this
    extraction).
    """
    ltcg_tax: float
    ltcg_gain: float
    niit: float
    available_losses: float
    agi: float
    taxable_inc: float
    filing: str
    base_nii_without_ltcg: float
    # WI-024 phase 2 (NIIT): gain already inside ``agi`` (home/rental sale gain
    # added by H1); only the rest of the cascade gain is added to NIIT MAGI.
    gain_in_agi_already: float = 0.0
    # WI-024 phase 2 (ACA): optional ``aca_ptc_fn(extra_magi) -> premium tax credit``
    # built by the engine; ``aca_loss`` is the credit lost to the cascade's gain so far.
    aca_ptc_fn: Any = None
    aca_loss: float = 0.0
    # WI-024 phase 2 (Social Security taxation): ``ss_extra_fn(extra_gain) -> extra
    # taxable benefit`` and ``fed_tax_fn(taxable) -> ordinary-stack federal tax``.
    ss_extra_fn: Any = None
    fed_tax_fn: Any = None
    ss_extra: float = 0.0
    ss_tax: float = 0.0
    # State income tax on capital gains: the stage-9 state base carries no gain,
    # so ``state_gain_tax_fn(gain) -> extra state tax`` taxes the net gain here.
    # ``state_taxed_gain_already`` (a rental sale's long-term gain, state-taxed
    # by the rental stage) is not taxed again.
    state_gain_tax_fn: Any = None
    state_taxed_gain_already: float = 0.0
    state_gain_tax: float = 0.0
    # Ordinary-rate gains taxed outside the brackets as a fixed amount (Other Asset short-term / collectible gain,
    # a note's short-term installment gain): still ordinary income under the LTCG stack (Schedule D worksheet).
    ltcg_stack_extra: float = 0.0


def _charge_trading_cost(bal: dict[str, float], row: dict[str, Any], account: str, cost: float) -> None:
    """Take a harvest's trading cost out of ``account`` and into the row's roll-forward ledger.

    The ledger records what actually left (the balance never goes below zero), so opening + flows + growth
    - trading costs still foots to the ending balance.
    """
    before = float(bal.get(account, 0.0) or 0.0)
    bal[account] = max(0.0, before - cost)
    _add_account_flow(row.setdefault('_account_trading_costs', {}), account, before - bal[account])


def _apply_tax_loss_harvesting(
    c: dict[str, Any],
    bal: dict[str, float],
    row: dict[str, Any],
    year: int,
    emit: Callable[[Any], None] | None = None,
) -> tuple[float, float]:
    """Tax-loss harvesting, "apply" mode only. Loops over harvest-lot
    candidates (not years), realizing each qualifying loss and resetting
    that lot's basis to market with a current-year acquisition date -- a
    single mutation on the lot object living inside ``c``'s lot engine,
    not on any local/``row``/``bal`` scalar (easy to miss when inventorying
    what this function writes). A transaction cost is charged against
    ``bal[account]``. Independent of gain-harvesting and of the
    fixed-point loop below -- runs once, produces two scalars, done.

    Sets ``row['tlh_harvested_loss']``/``row['tlh_transaction_cost']`` and
    returns ``(harvested_loss, tlh_txn_cost)``.
    """
    harvested_loss = 0.0
    tlh_txn_cost = 0.0
    if str(c.get('tlh_policy', 'off')).lower() == 'apply':
        _tlh_bps = float(c.get('tlh_transaction_cost_bps', 0.0) or 0.0) / 10000.0
        for _cand in _tlh.select_harvest_lots(
            c, year,
            min_loss_dollars=float(c.get('tlh_min_loss_dollars', 500.0) or 0.0),
            min_loss_pct=float(c.get('tlh_min_loss_pct', 0.05) or 0.0),
            annual_ceiling=float(c.get('tlh_annual_ceiling', 0.0) or 0.0),
        ):
            _lot = _cand['lot']
            harvested_loss += _cand['loss']
            _cost = _cand['market_value'] * _tlh_bps
            tlh_txn_cost += _cost
            if emit is not None and c.get('_record_lot_sales'):
                emit(EvLotSale(year, _cand['account'], _cand['symbol'], _lot.purchase_date, _cand['market_value'],
                               _cand['basis'], -_cand['loss'], bool(_cand['long_term']), 'tlh'))
            _lot.cost_basis = _cand['market_value']
            _lot.purchase_date = f'{year}-01-01'
            _acct = _cand['account']
            _charge_trading_cost(bal, row, _acct, _cost)
    row['tlh_harvested_loss'] = harvested_loss
    row['tlh_transaction_cost'] = tlh_txn_cost
    return harvested_loss, tlh_txn_cost


def _apply_gain_harvesting(
    c: dict[str, Any],
    bal: dict[str, float],
    row: dict[str, Any],
    year: int,
    taxable_inc: float,
    bracket_factor_fn: Callable[[int], float],
    emit: Callable[[Any], None] | None = None,
) -> tuple[float, float]:
    """0%-bracket gain harvesting, "apply" mode only. Symmetric counterpart
    to ``_apply_tax_loss_harvesting`` above (system review 2026-07-21, P2):
    realizes appreciated long-term lots up to the remaining 0%-LTCG-bracket
    headroom, resetting basis to market value tax-free. Same single-
    mutation technique as TLH, but no replacement-security logic --
    wash-sale rules disallow claiming a *loss* on a repurchased
    "substantially identical" security; they have no counterpart for
    gains. Headroom is computed from ``taxable_inc`` (already reflecting
    this year's Roth conversion decision), so this can never double-book
    the same ordinary-income bracket space the Roth conversion guardrail
    already consumed. Independent of TLH and of the fixed-point loop below.

    Sets ``row['gain_harvest_realized']``/
    ``row['gain_harvest_transaction_cost']`` and returns
    ``(gain_harvest_realized, gain_harvest_txn_cost)``.
    """
    gain_harvest_realized = 0.0
    gain_harvest_txn_cost = 0.0
    if str(c.get('gain_harvest_policy', 'off')).lower() == 'apply':
        _gh_bps = float(c.get('gain_harvest_transaction_cost_bps', 0.0) or 0.0) / 10000.0
        _gh_bracket_factor = bracket_factor_fn(year)
        _gh_headroom = _gh.compute_zero_bracket_headroom(
            c.get('ltcg_0_top', 0.0), _gh_bracket_factor, taxable_inc,
        )
        for _cand in _gh.select_gain_harvest_lots(
            c, year, headroom=_gh_headroom,
            min_gain_dollars=float(c.get('gain_harvest_min_gain_dollars', 500.0) or 0.0),
            min_gain_pct=float(c.get('gain_harvest_min_gain_pct', 0.0) or 0.0),
        ):
            _lot = _cand['lot']
            gain_harvest_realized += _cand['gain']
            _cost = _cand['market_value'] * _gh_bps
            gain_harvest_txn_cost += _cost
            if emit is not None and c.get('_record_lot_sales'):
                emit(EvLotSale(year, _cand['account'], _cand['symbol'], _lot.purchase_date, _cand['market_value'],
                               _cand['basis'], _cand['gain'], True, 'gain_harvest'))
            _lot.cost_basis = _cand['market_value']
            _lot.purchase_date = f'{year}-01-01'
            _acct = _cand['account']
            _charge_trading_cost(bal, row, _acct, _cost)
    row['gain_harvest_realized'] = gain_harvest_realized
    row['gain_harvest_transaction_cost'] = gain_harvest_txn_cost
    return gain_harvest_realized, gain_harvest_txn_cost


def _realize_taxable_gain(
    c: dict[str, Any],
    bal_basis_free: dict[str, float],
    year: int,
    draws_by_account: dict[str, float],
    emit: Callable[[Any], None] | None = None,
) -> float:
    """Consumes basis-free dollars first, then computes the taxable gain on
    the remainder via the lot engine (or the flat ``trust_gain_fraction``
    when lots aren't in use). Returns ``(gain, loss)``: the gains of the lots
    sold at a profit and the losses of those sold under water, both
    non-negative and not netted here: the loss joins the capital-loss pool
    the cascade already keeps (``available_losses``). ``bal_basis_free`` is mutated in place, like
    ``bal``/``row`` elsewhere in this stage decomposition. Was an inline
    closure (``_realize_taxable_gain``) closing over ``bal_basis_free``,
    ``year``, ``c``; now an ordinary function taking them explicitly.
    """
    gain = 0.0
    loss = 0.0
    taxable_draw = 0.0
    lot_engine = c.get('lot_engine')
    for _aid, _draw in dict(draws_by_account or {}).items():
        _draw = float(_draw or 0.0)
        bf = min(_draw, bal_basis_free.get(_aid, 0.0))
        bal_basis_free[_aid] = max(0.0, bal_basis_free.get(_aid, 0.0) - bf)
        acct_taxable_draw = max(0.0, _draw - bf)
        taxable_draw += acct_taxable_draw
        if acct_taxable_draw > 0 and lot_engine and getattr(lot_engine, 'use_lots', False):
            # Mutating pass only: a preview (mutate=False) never records a sale.
            recs = lot_engine.gain_on_withdrawal_detail(_aid, acct_taxable_draw, current_year=year, mutate=True)
            if lot_engine._has_lots(_aid):
                gain += sum(max(0.0, r['gain']) for r in recs)
                loss += sum(max(0.0, -r['gain']) for r in recs)
                if emit is not None and c.get('_record_lot_sales'):
                    for r in recs:
                        emit(EvLotSale(year, _aid, r['symbol'], r['purchase_date'], r['amount'], r['basis'],
                                       r['gain'], r['long_term'], 'withdrawal'))
            else:
                gain += acct_taxable_draw * lot_engine.fallback
    if taxable_draw > 0 and not (lot_engine and getattr(lot_engine, 'use_lots', False)):
        gain = taxable_draw * c.get('trust_gain_fraction', 0.50)
    return gain, loss


def _refresh_investment_taxes(
    c: dict[str, Any],
    state: _InvestmentTaxState,
    model_niit: bool,
    year: int,
) -> float:
    """Recomputes LTCG tax net of losses and NIIT off ``state``'s current
    ``ltcg_gain``/``available_losses``, mutating ``state.ltcg_tax``/
    ``state.niit`` in place and returning the *incremental* tax delta
    since the last call. Was an inline closure (``_refresh_investment_
    taxes``) using ``nonlocal ltcg_tax, niit, total_tax``; ``total_tax``
    was named in that ``nonlocal`` statement but never actually assigned
    inside the closure body (dead -- ``total_tax`` is rebuilt once,
    explicitly, by the recombination after the fixed-point loop and
    capital-loss waterfall, not incrementally here). Dropped at extraction
    time: an unused ``nonlocal`` target invites a future edit to believe
    this closure is expected to set ``total_tax`` directly, which is
    exactly the class of mistake that produced this file's documented
    $178.21 recombination-bypass regression once already, in the
    neighboring sub-stage #3.
    """
    # Capital losses (carryforward + harvested) offset realized gains
    # before any LTCG/NIIT is due.
    net_gain = max(0.0, state.ltcg_gain - state.available_losses)
    extra = max(0.0, net_gain - state.gain_in_agi_already)
    # WI-024 phase 2 (Social Security): the gain raises provisional income, so more of
    # the benefit is taxable. That extra is ordinary income: it is taxed on the ordinary
    # stack, sits below the gain in the preferential stack, and is part of AGI/MAGI.
    ss_extra = 0.0
    delta_ss = 0.0
    if state.ss_extra_fn is not None and extra > 0:
        ss_extra = max(0.0, float(state.ss_extra_fn(extra)))
        if state.fed_tax_fn is not None:
            base_t = max(0.0, state.taxable_inc)
            ss_tax = max(0.0, float(state.fed_tax_fn(base_t + ss_extra)) - float(state.fed_tax_fn(base_t)))
        else:
            ss_tax = 0.0
        delta_ss = max(0.0, ss_tax - state.ss_tax)
        state.ss_tax = ss_tax
    state.ss_extra = ss_extra
    stack_base = max(0, state.taxable_inc + ss_extra + state.ltcg_stack_extra)
    new_ltcg_tax = _tk.ltcg_tax_on_gain(c, net_gain, stack_base, year, state.filing) if net_gain > 0 else 0.0
    delta_ltcg = max(0.0, new_ltcg_tax - state.ltcg_tax)
    state.ltcg_tax = new_ltcg_tax
    delta_niit = 0.0
    if model_niit:
        # WI-024 phase 2 / FIN-001: NIIT MAGI includes the brokerage gain realized
        # in this cascade (net of loss usage; the sale gain already in ``agi`` is
        # not counted twice) and the extra taxable Social Security. Re-evaluated on
        # every pass of the fixed point.
        magi = state.agi + extra + ss_extra
        new_niit = niit_tax(state.base_nii_without_ltcg + net_gain, magi, state.filing)
        delta_niit = max(0.0, new_niit - state.niit)
        state.niit = new_niit
    delta_aca = 0.0
    if state.aca_ptc_fn is not None:
        # WI-024 phase 2 / FIN-001: the brokerage gain raises ACA MAGI, shrinking the
        # premium tax credit; the lost credit is extra cash need in the same fixed point.
        loss = max(0.0, float(state.aca_ptc_fn(0.0)) - float(state.aca_ptc_fn(extra + ss_extra)))
        delta_aca = max(0.0, loss - state.aca_loss)
        state.aca_loss = loss
    delta_state = 0.0
    if state.state_gain_tax_fn is not None:
        state_gain = max(0.0, net_gain - state.state_taxed_gain_already)
        new_state = max(0.0, float(state.state_gain_tax_fn(state_gain))) if state_gain > 0 else 0.0
        delta_state = max(0.0, new_state - state.state_gain_tax)
        state.state_gain_tax = new_state
    return delta_ltcg + delta_niit + delta_aca + delta_ss + delta_state


def apply_investment_tax_cascade(
    c: dict[str, Any],
    bal: dict[str, float],
    bal_basis_free: dict[str, float],
    row: dict[str, Any],
    *,
    year: int,
    gap: float,
    agi: float,
    taxable_inc: float,
    filing: str,
    total_tax_pre_niit: float,
    total_spend_need: float,
    other_cash_need_yr: float,
    home_sale_ltcg_tax: float,
    home_sale_ltcg_gain: float,
    niit: float,
    cap_loss_carryforward: float,
    trust_wd: float,
    ht_wd: float,
    wt_wd: float,
    trust_by_account: dict[str, float],
    note_int_yr: float,
    portfolio_ordinary: float,
    portfolio_qualified: float,
    spend: float,
    emit: Callable[[Any], None],
    bracket_factor_fn: Callable[[int], float],
    compute_fed_tax_fn: Callable[[float, int, str], float],
    aca_ptc_fn: Callable[[float], float] | None = None,
    ss_extra_fn: Callable[[float], float] | None = None,
    state_gain_tax_fn: Callable[[float], float] | None = None,
    state_taxed_gain_already: float = 0.0,
    ltcg_stack_extra: float = 0.0,
) -> WithdrawalCascadeInvestmentTaxResult:
    """Withdrawal Cascade sub-stage #6 (design doc addendum, "step 4"):
    the LTCG/NIIT fixed point + tax-loss harvesting + 0%-bracket gain
    harvesting + capital-loss waterfall, originally lines ~1074-1268.
    Runs after sub-stage #5 (Priority 4, taxable/trust withdrawal --
    ``withdrawal_cascade_taxable_trust.py``, whose ``trust_wd``/``ht_wd``/
    ``wt_wd``/``trust_by_account`` this sub-stage reads and can add to on
    each fixed-point iteration) and before sub-stage #7 (Priority 4b --
    ``withdrawal_cascade_ira_true_up.py``, which reads back ``ltcg_tax``/
    ``niit``/``tlh_ordinary_credit`` to re-run this sub-stage's own
    ``total_tax`` recombination after its own true-up).

    ``cap_loss_carryforward`` is cross-year state -- see
    ``WithdrawalCascadeInvestmentTaxResult``'s docstring; the caller must
    reassign its own local from the returned field every year.

    ``bal``, ``bal_basis_free``, and ``row`` are mutated in place, as
    elsewhere in this stage decomposition. TLH and gain-harvesting
    (``_apply_tax_loss_harvesting``/``_apply_gain_harvesting``) run once,
    before the fixed-point loop, and do not interact with each other or
    with the loop directly -- only through the ``available_losses``/
    ``ltcg_gain`` values they seed. The capital-loss waterfall runs once,
    unconditionally, after the loop's last iteration (never per-iteration),
    reading whatever ``ltcg_gain``/``available_losses`` the loop left
    behind.
    """
    ltcg_tax = home_sale_ltcg_tax
    ltcg_gain = home_sale_ltcg_gain
    investment_tax_iterations = 0
    investment_tax_funded_by_taxable = 0.0

    # ── Tax-loss harvesting (apply mode) ────────────────────────────────
    harvested_loss, _tlh_txn_cost = _apply_tax_loss_harvesting(c, bal, row, year, emit)
    # Loss pool available to offset gains this year: prior-year carryforward
    # plus anything harvested this year.
    available_losses = cap_loss_carryforward + harvested_loss

    # ── 0%-bracket gain harvesting (apply mode) ──────────────────────────
    _apply_gain_harvesting(c, bal, row, year, taxable_inc, bracket_factor_fn, emit)

    base_nii_without_ltcg = (note_int_yr + portfolio_ordinary + portfolio_qualified +
                             row.get('_niit_ws_taxable', 0) +
                             row.get('_niit_hs_taxable', 0))

    state = _InvestmentTaxState(
        ltcg_tax=ltcg_tax,
        ltcg_gain=ltcg_gain,
        niit=niit,
        available_losses=available_losses,
        agi=agi,
        taxable_inc=taxable_inc,
        filing=filing,
        base_nii_without_ltcg=base_nii_without_ltcg,
        gain_in_agi_already=max(0.0, float(home_sale_ltcg_gain or 0.0)),
        aca_ptc_fn=aca_ptc_fn,
        ss_extra_fn=ss_extra_fn,
        fed_tax_fn=(lambda t: compute_fed_tax_fn(t, year, filing)),
        state_gain_tax_fn=state_gain_tax_fn,
        state_taxed_gain_already=max(0.0, float(state_taxed_gain_already or 0.0)),
        ltcg_stack_extra=max(0.0, float(ltcg_stack_extra or 0.0)),
    )

    model_niit = c['model_niit']

    if state.ltcg_gain > 0 or state.available_losses > 0:
        inv_tax_delta = _refresh_investment_taxes(c, state, model_niit, year)
        gap += inv_tax_delta
    if trust_wd > 0:
        _gain, _loss = _realize_taxable_gain(c, bal_basis_free, year, trust_by_account, emit)
        state.ltcg_gain += _gain
        state.available_losses += _loss
        inv_tax_delta = _refresh_investment_taxes(c, state, model_niit, year)
        gap += inv_tax_delta

    max_tax_iters = max(0, int(c.get('tax_withdrawal_fixed_point_iterations', 3) or 0))
    for _tax_iter in range(max_tax_iters):
        if gap <= 1e-6:
            break
        add_res = _legacy_pe.withdraw_taxable_trust(
            c, bal, year, gap, spend, rank=(row.get('_owner_draw_rank') or {}).get('taxable'))
        add_wd = float(add_res.get('amount', 0.0) or 0.0)
        if add_wd <= 1e-6:
            break
        investment_tax_iterations += 1
        investment_tax_funded_by_taxable += add_wd
        trust_wd += add_wd
        ht_wd += float(add_res.get('h_amount', 0.0) or 0.0)
        wt_wd += float(add_res.get('w_amount', 0.0) or 0.0)
        add_by_account = dict(add_res.get('by_account', {}) or {})
        for _aid, _amt in add_by_account.items():
            trust_by_account[_aid] = trust_by_account.get(_aid, 0.0) + _amt
            row['_trust_by_account'][_aid] = row['_trust_by_account'].get(_aid, 0.0) + _amt
            _add_account_flow(row['_account_withdrawals'], _aid, _amt)
        gap = add_res['new_gap']
        if add_wd > 0:
            emit(EvWithdraw(year, 4, 'Taxable', add_wd, 'investment tax fixed-point'))
        _gain, _loss = _realize_taxable_gain(c, bal_basis_free, year, add_by_account, emit)
        state.ltcg_gain += _gain
        state.available_losses += _loss
        inv_tax_delta = _refresh_investment_taxes(c, state, model_niit, year)
        gap += inv_tax_delta

    # ── Capital-loss waterfall settle-up ─────────────────────────────────
    # The gain-offset portion is already reflected in ltcg_tax/niit above.
    # Whatever loss remains offsets up to $3,000 of ordinary income ($1,500
    # married filing separately, IRC 1211(b)), valued at the federal marginal
    # rate, and the rest rolls forward.
    _used_vs_gain = min(state.available_losses, max(0.0, state.ltcg_gain))
    _rem_loss = max(0.0, state.available_losses - _used_vs_gain)
    _ordinary_offset = min(capital_loss_ordinary_limit(filing), _rem_loss)
    cap_loss_carryforward = _rem_loss - _ordinary_offset
    tlh_ordinary_credit = 0.0
    if _ordinary_offset > 0 and taxable_inc > 0:
        _mtr = (compute_fed_tax_fn(taxable_inc, year, filing)
                - compute_fed_tax_fn(max(0.0, taxable_inc - _ordinary_offset), year, filing)) / _ordinary_offset
        tlh_ordinary_credit = _ordinary_offset * max(0.0, _mtr)
    # The credit lowers this year's tax after the draws were sized, so it lowers the cash still to find.
    gap -= tlh_ordinary_credit
    row['cap_loss_used'] = _used_vs_gain + _ordinary_offset
    row['cap_loss_carryforward'] = cap_loss_carryforward
    row['tlh_ordinary_credit'] = tlh_ordinary_credit
    # Tax value the gain-offset portion avoided (LTCG that would have been
    # due on the offset gain slice, stacked above ordinary income). Combined
    # with the ordinary-offset credit this is the realized-this-year tax
    # value of harvesting, which the Tax-Loss Harvesting sheet sums to a
    # net-of-transaction-cost lifetime figure.
    tlh_gain_offset_value = _tk.ltcg_tax_on_gain(c, _used_vs_gain, max(0.0, taxable_inc), year, filing) if _used_vs_gain > 0 else 0.0
    row['tlh_gain_offset_value'] = tlh_gain_offset_value
    row['tlh_tax_value'] = tlh_gain_offset_value + tlh_ordinary_credit

    row['trust_wd'] = trust_wd
    row['h_trust_wd'] = ht_wd
    row['w_trust_wd'] = wt_wd
    row['ltcg_gain'] = state.ltcg_gain
    row['ltcg_tax'] = state.ltcg_tax
    row['niit'] = state.niit
    row['investment_tax_iterations'] = investment_tax_iterations
    row['investment_tax_funded_by_taxable'] = investment_tax_funded_by_taxable
    if state.niit > 0:
        emit(EvTax(year, 'niit', state.niit, 0))
    if state.state_gain_tax > 0:
        row['state_tax_on_capital_gains'] = state.state_gain_tax
    total_tax = (total_tax_pre_niit + state.ss_tax + state.state_gain_tax + state.ltcg_tax + state.niit
                 - tlh_ordinary_credit)
    row['total_tax'] = total_tax
    row['net_income'] = row.get('gross_income', agi) - total_tax
    # Refresh total_cash_need now that ltcg_tax/niit reflect the fixed-point
    # investment-tax passes above; the earlier value (used to seed `gap`)
    # predates those passes and would otherwise understate cash need,
    # causing the cashflow sheet's recomputed Cash Bridge Gap to disagree
    # with the true engine gap (Surplus/unfunded_gap).
    if state.aca_loss > 1e-9:
        # The lost credit is a higher net bridge premium: carry it through the
        # premium and spend rows the cash-bridge reads.
        row['aca_ptc_loss_from_brokerage_gain'] = state.aca_loss
        row['aca_premium_tax_credit'] = max(0.0, float(row.get('aca_premium_tax_credit') or 0.0) - state.aca_loss)
        for _k in ('wellness_bridge_premium', 'wellness_premiums_yr', 'wellness_base_yr', 'total_spend'):
            if _k in row:
                row[_k] = float(row[_k] or 0.0) + state.aca_loss
    row['total_cash_need'] = total_spend_need + total_tax + other_cash_need_yr + state.aca_loss

    return WithdrawalCascadeInvestmentTaxResult(
        gap=gap,
        ltcg_gain=state.ltcg_gain,
        ltcg_tax=state.ltcg_tax,
        niit=state.niit,
        tlh_ordinary_credit=tlh_ordinary_credit,
        cap_loss_carryforward=cap_loss_carryforward,
        trust_wd=trust_wd,
        ht_wd=ht_wd,
        wt_wd=wt_wd,
        trust_by_account=trust_by_account,
        total_tax=total_tax,
        investment_tax_iterations=investment_tax_iterations,
        investment_tax_funded_by_taxable=investment_tax_funded_by_taxable,
        ss_extra_taxable=state.ss_extra,
        ss_extra_tax=state.ss_tax,
        state_gain_tax=state.state_gain_tax,
    )


def _add_account_flow(target: dict[str, float], acct: str | None, amount: float) -> None:
    amount = float(amount or 0.0)
    if acct and abs(amount) > 1e-9:
        target[acct] = target.get(acct, 0.0) + amount
