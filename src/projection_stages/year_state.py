from __future__ import annotations

"""Per-year state for the deterministic projection's year loop.

The year loop in ``deterministic_engine.run_deterministic_projection_stage``
runs about twenty stages a year that share roughly 150 values. Those values
live on three objects, split by how long they last:

* ``MutableYearState`` -- carried from one year to the next (balances, filing
  status, carryforwards). Created once per run by ``create_initial_year_state``.
* ``YearFlow`` -- this year's inputs and stage outputs (ages, income, spending,
  RMDs, Roth conversion, withdrawal draws). A fresh one each year.
* ``TaxStack`` -- this year's AGI-to-total-tax figures and the cash gap. Stage 9
  sets them; the withdrawal cascade keeps re-solving them. A fresh one each year.

Nothing on ``YearFlow`` or ``TaxStack`` reaches the next year: a value that
must survive a year boundary belongs on ``MutableYearState``. Every field of
the two per-year classes starts as ``None`` (slots, no ``__dict__``), so a stage
that reads a value before the stage that sets it fails loudly instead of
reading zero. See documentation/DESIGN.md section 6.7.
"""

from dataclasses import dataclass, field
from typing import Any, Mapping


@dataclass
class MutableYearState:
    """State carried across year boundaries. Updated in place by the year loop."""

    balances: dict[str, float] = field(default_factory=dict)
    basis_free_balances: dict[str, float] = field(default_factory=dict)
    home_value: float = 0.0
    autos_value: float = 0.0
    startup_value: float = 0.0
    note_balance: float = 0.0
    filing_status: str = "MFJ"
    first_death_done: bool = False
    cst_funded_total: float = 0.0
    cst_balance: float = 0.0
    # Net capital-loss carryforward (magnitudes, >= 0) rolled between years, by
    # character (IRC 1222): harvested/realized losses beyond current-year gains
    # + the $3k ordinary offset accumulate here and offset future gains first.
    cap_loss_carryforward_st: float = 0.0
    cap_loss_carryforward_lt: float = 0.0
    # Per-note remaining balances, keyed by id(note item). note_balance above is
    # only the aggregate shown on the balance sheet.
    note_balances: dict[int, float] = field(default_factory=dict)
    # WI-308 / FIN-008: the original home's post-first-death basis (None until
    # that death), and each next_housing_steps purchase's, keyed by id(step).
    home_basis_adjusted: float | None = None
    next_housing_basis_adjusted: dict[int, float] = field(default_factory=dict)
    # Item 4.2 (P4): unused DAF-contribution deduction carried forward up to 5
    # years (IRC 170(b)(1)(G)/(d)(1)); entries are [origin_year, amount_remaining],
    # consumed oldest first.
    daf_deduction_carryforward: list = field(default_factory=list)
    # HSA expense bank: cumulative unreimbursed qualified medical expense that
    # can justify a tax-free HSA draw later. Never reset across years.
    hsa_bank_balance: float = 0.0
    # Item 4.8 (P11): federal lifetime exemption used by taxable gifts so far.
    lifetime_exemption_used: float = 0.0
    # ISO minimum-tax credit carried across years.
    amt_credit_carry: float = 0.0
    # Item 3.5 (F6): running state of the spending guardrail policy ({} before
    # the first active year).
    spend_guardrail_state: dict = field(default_factory=dict)
    # Item 3.6 (F5): gift totals of this year and the two before (New York's
    # 3-year gift add-back).
    recent_gift_totals: list = field(default_factory=list)

    @property
    def cap_loss_carryforward(self) -> float:
        """Both characters together: the number the reports and the $3k-offset reader want."""
        return self.cap_loss_carryforward_st + self.cap_loss_carryforward_lt


def create_initial_year_state(config: Mapping[str, Any]) -> MutableYearState:
    balances = {str(k): float(v or 0.0) for k, v in dict(config.get("balances", {}) or {}).items()}
    for acct_id in config.get("all_acct_ids", []) or []:
        balances.setdefault(str(acct_id), 0.0)
    return MutableYearState(
        balances=balances,
        basis_free_balances={str(aid): 0.0 for aid in config.get("taxable_ids", []) or []},
        home_value=float(config.get("home_val", 0.0) or 0.0),
        autos_value=float(config.get("autos", 0.0) or 0.0),
        startup_value=float(config.get("startup_eq", 0.0) or 0.0),
        note_balance=float(config.get("note_face", 0.0) or 0.0),
        filing_status=str(config.get("filing_status", "MFJ") or "MFJ"),
        # Realized-sales ledger (step 3b.1): the net loss pool entered/earned before the plan starts. Absent seed
        # (empty ledger) leaves the exact 0.0 default.
        cap_loss_carryforward_st=_seed_pools(config.get("realized_seed"))[0],
        cap_loss_carryforward_lt=_seed_pools(config.get("realized_seed"))[1],
    )


def _seed_pools(seed: Any) -> tuple[float, float]:
    """The ledger seed's loss pool as (short-term, long-term). A seed with only ``loss_pool`` is long-term."""
    seed = seed or {}
    if "loss_pool_st" in seed or "loss_pool_lt" in seed:
        return float(seed.get("loss_pool_st", 0.0) or 0.0), float(seed.get("loss_pool_lt", 0.0) or 0.0)
    return 0.0, float(seed.get("loss_pool", 0.0) or 0.0)


@dataclass(slots=True)
class YearFlow:
    """One year's inputs and stage outputs. A fresh instance each year."""

    # Year identity, set when the year opens.
    year: int | None = None
    h_age: int | None = None
    w_age: int | None = None
    row: dict | None = None
    seed_yr: dict | None = None  # the realized-sales ledger seed, in its own year only
    # Deaths (stage 3).
    h_alive: bool | None = None
    w_alive: bool | None = None
    n_alive: int | None = None
    # Home sale (stage 4).
    home_equity: float | None = None
    mort_bal_yr: float | None = None
    sec121_survivor_window: Any = None
    # Note receivable.
    note_princ_yr: float | None = None
    note_int_yr: float | None = None
    note_paid: list | None = None
    # Income (stage 5).
    earned_base: float | None = None
    net_earned_taxable: float | None = None
    pretax_contributions_yr: float | None = None
    half_se_ded: float | None = None
    sehi_ded: float | None = None
    payroll_tax: float | None = None
    business_expenses_yr: float | None = None
    h_ss: float | None = None
    w_ss: float | None = None
    pension: float | None = None
    wife_single_ann: float | None = None
    wife_joint_ann: float | None = None
    h_single_ann: float | None = None
    h_joint_ann: float | None = None
    equity_events: dict | None = None
    di_taxable: float | None = None
    di_cash: float | None = None
    rental_year: Any = None
    rental_deposited: Any = None
    # Spending and RMDs (stages 6-7).
    total_spend_need: float | None = None
    spend: float | None = None
    rec_extra: float | None = None
    lump_yr: float | None = None
    mort_yr: float | None = None
    re_tax_yr: float | None = None
    rent_yr: float | None = None
    housing_operating_yr: float | None = None
    ltc_prem_yr: float | None = None
    rmd_h: float | None = None
    rmd_w: float | None = None
    rmd_taxable_total: float | None = None
    heloc_interest_yr: float | None = None
    heloc_repayment_principal_yr: float | None = None
    heloc_draw_yr: float | None = None
    bridge_people: int | None = None
    bridge_premium_gross: float | None = None
    aca_ptc_pre_conversion: float | None = None
    aca_ptc_yr: float | None = None
    partb_yr: float | None = None
    partd_yr: float | None = None
    partg_yr: float | None = None
    medicare_fraction_people: float | None = None
    h_medicare_frac: float | None = None
    w_medicare_frac: float | None = None
    wellness_shock_yr: float | None = None
    wellness_base_yr: float | None = None
    wellness_premium_yr: float | None = None
    wellness_transaction_premium_yr: float | None = None
    wellness_detail_budget_yr: float | None = None
    wellness_medical_yr: float | None = None
    wellness_dental_yr: float | None = None
    wellness_vision_yr: float | None = None
    wellness_rx_otc_yr: float | None = None
    wellness_other_yr: float | None = None
    portfolio_ordinary: float | None = None
    portfolio_qualified: float | None = None
    portfolio_tax_exempt: float | None = None
    qcd_total_yr: float | None = None
    daf_contrib_yr: float | None = None
    daf_gift_requested: float | None = None
    daf_is_inkind: bool | None = None
    daf_grant_yr: float | None = None
    # Rental passive-loss sizing preview and Roth conversion (stage 8).
    rental_magi_terms: dict | None = None
    rental_sizing: Any = None
    rental_sizing_magi: float | None = None
    conv_portfolio_ordinary: float | None = None
    roth_conv: float | None = None
    # Withdrawal cascade (stage 10).
    other_cash_need_yr: float | None = None
    hsa_wd: float | None = None
    early_dist_fn: Any = None
    priority3: Any = None
    ira_wd: float | None = None
    h_ira_elective: float | None = None
    w_ira_elective: float | None = None
    pretax_by_account: dict | None = None
    ira_tax_true_up_iterations: int | None = None
    top_24_yr: float | None = None
    irmaa_thr_yr: float | None = None
    marg: float | None = None
    ira_taxable_inc_orig: float | None = None
    ira_retirement_dist_orig: float | None = None
    trust_wd: float | None = None
    ht_wd: float | None = None
    wt_wd: float | None = None
    trust_by_account: dict | None = None


@dataclass(slots=True)
class TaxStack:
    """One year's AGI-to-total-tax figures and cash gap. A fresh instance each year.

    Stage 9 sets them; the withdrawal cascade, the gain-stack and true-up
    passes, the DAF make-up and the post-pass keep re-solving them.
    """

    # Stage 9 (AGI and tax).
    agi: float | None = None
    taxable_inc: float | None = None
    fed_tax: float | None = None
    state_tax: float | None = None
    niit: float | None = None
    irmaa_yr: float | None = None
    irmaa_magi_current: float | None = None
    n_medicare: int | None = None
    total_tax_pre_niit: float | None = None
    total_tax: float | None = None
    std_ded: float | None = None
    item_ded: float | None = None
    medical_ded: float | None = None
    medical_expense_yr: float | None = None
    ded: float | None = None
    qbi_ded: float | None = None
    char: float | None = None
    daf_agi_limit_pct: float | None = None
    daf_agi_limit: float | None = None
    daf_deduction_yr: float | None = None
    retirement_dist: float | None = None
    earned_net: float | None = None
    nonqual_ann: float | None = None
    h_over_65: bool | None = None
    ss_taxable: float | None = None
    ss_total: float | None = None
    home_sale_ltcg_gain: float | None = None
    home_sale_ltcg_tax: float | None = None
    # Sale gains stacked on the brackets (rental, other assets, notes, ledger).
    sale_gain_in_agi: float | None = None
    other_fixed_tax: float | None = None  # fixed tax addends every later recombination keeps
    state_investment_inc: float | None = None
    rental_state_taxed_gain: float | None = None
    stack_gains: Any = None
    stack_tax_total: float | None = None
    state_tax_at: Any = None
    oa_stacked_tax: Any = None
    oa_gains: Any = None
    note_gains: Any = None
    note_stack_share: float | None = None
    # Withdrawal cascade.
    gap: float | None = None
    ltcg_gain: float | None = None
    ltcg_tax: float | None = None
    tlh_ordinary_credit: float | None = None
    ss_gain_extra: float | None = None
