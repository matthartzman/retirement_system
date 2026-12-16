from __future__ import annotations

from ..ss_earnings_test import earnings_test_withholding as _earnings_test_withholding
from ..tax_law import default_tax_law_dataset as _default_tax_law_dataset
from typing import Any, Callable, NamedTuple

from .. import core as _aa  # consolidated from account_access
from ..equity_comp import equity_comp_year_events as _equity_comp_year_events
from ..engine_kernels import EvIncome, annuity_cash_income
from .social_security_factors import (
    survivor_benefit_start_age,
    survivor_benefit_start_policy,
    survivor_claimed_base_and_ceiling,
    survivor_monthly_amount,
)


class IncomeResult(NamedTuple):
    """Every value this stage produces that later stages (same iteration)
    read as a bare local variable, returned as one typed bundle.

    ``bal`` and ``row`` are dicts mutated in place through the reference,
    the same way Stage 3 (``appreciation_divorce_qlac``) mutates ``bal``
    and the ``account_*`` flow dicts: every row key this stage writes
    (``row['earned']``, ``row['payroll_tax']``, ``row['h_ss']``,
    ``row['k401_contrib']``, the annuity fields via ``row.update(...)``,
    etc. -- about twenty keys, several only written when a condition
    fires) is written directly onto the passed-in ``row`` inside this
    function, so none of them need to travel back through the return
    value. Only the values genuinely consumed as bare Python locals by
    later stages *in the same year* -- spending, Roth conversion sizing,
    AGI/tax, the withdrawal cascade, the equity-comp/AMT post-pass --
    need to come back explicitly, because Python does not propagate a
    reassigned scalar parameter back to the caller.

    A plain tuple would invite a positional mix-up among fields that are
    all floats and easy to transpose (e.g. ``h_ss``/``w_ss``,
    ``half_se_ded``/``sehi_ded``) with real tax consequences that a
    snapshot/golden-master test might not surface for years. NamedTuple
    keeps the seventeen fields named and order-independent at zero
    runtime cost, without introducing the engine-wide ``YearState`` this
    decomposition is deliberately deferring.
    """
    earned_base: float
    net_earned_taxable: float
    half_se_ded: float
    sehi_ded: float
    qbi_ded: float
    payroll_tax: float
    business_expenses_yr: float
    h_ss: float
    w_ss: float
    pension: float
    wife_single_ann: float
    wife_joint_ann: float
    h_single_ann: float
    h_joint_ann: float
    equity_events: dict
    di_taxable: float
    di_cash: float
    # WP12.2: the year's rental flows (``rental_property.RentalYear``), or None when the
    # Rental Properties feature is off -- read by the AGI stage (passive-loss limit) and
    # the withdrawal cascade (cash).
    rental_year: Any = None
    # The year's 401(k) deferral plus HSA contribution: already out of
    # ``net_earned_taxable`` (AGI), and cash the household no longer has, so
    # the withdrawal cascade takes it out of take-home income.
    pretax_contributions: float = 0.0



def _apply_ss_earnings_test(c, bal, row, who, year, annual_benefit, monthly_benefit, earnings, claim_age, fra_override, ss_claim_factor, fra_for_birth_year):
    """WI-040 / FIN-007: withhold benefits for this year's earnings (before FRA) and credit the
    withheld months back from the year after FRA. Earnings belong to member 1: the plan holds
    one household earned-income stream that ends at member 1's last earned year."""
    fra = fra_for_birth_year(c[f'{who}_dob_yr'], fra_override)
    ds = _default_tax_law_dataset()
    credits = bal.get('_ss_months_withheld') or {}
    dob_month = int(c.get(f'{who}_dob_month') or 1)
    withheld = _earnings_test_withholding(
        ds, year=year, brk_inf=c['brk_inf'], dob_year=int(c[f'{who}_dob_yr']), dob_month=dob_month,
        fra_years=fra, earnings=earnings if who == 'h' else 0.0, annual_benefit=annual_benefit)
    if withheld > 0.0:
        credits[who] = credits.get(who, 0.0) + (withheld / monthly_benefit if monthly_benefit > 0 else 0.0)
        bal['_ss_months_withheld'] = credits
        row[f'{who}_ss_withheld_earnings_test'] = withheld
        return annual_benefit - withheld
    mw = credits.get(who, 0.0)
    if mw > 0.0 and claim_age < fra:
        from ..ss_earnings_test import fra_year_and_month
        if year > fra_year_and_month(int(c[f'{who}_dob_yr']), dob_month, fra)[0]:
            eff = min(fra, claim_age + mw / 12.0)
            base_factor = ss_claim_factor(claim_age, c[f'{who}_dob_yr'], fra_override)
            if base_factor > 0:
                return annual_benefit * ss_claim_factor(eff, c[f'{who}_dob_yr'], fra_override) / base_factor
    return annual_benefit

IL_REPLACEMENT_TAX_EXEMPTION = 1_000.0   # standard exemption off the replacement-tax base (CPA confirmed 2026-11)


def _scorp_replacement_tax(c, year, net_business_income):
    """Illinois S-corp replacement tax for one year: rate x (base - exemption).

    Applies only while the resident state for `year` is Illinois; the rate is the
    plan input state_corporate_surcharge_rate (scorp_state_rate, default 1.5%).
    """
    if str(_aa.state_for_year(c, year) or '').strip().lower() != 'illinois':
        return 0.0
    rate = float(c.get('scorp_state_rate', 0.0) or 0.0)
    return max(0.0, net_business_income - IL_REPLACEMENT_TAX_EXEMPTION) * rate if rate > 0 else 0.0


PTE_EARLIEST_YEAR = 2027  # the election is made at the start of the tax year and was not made for 2026


def pte_first_year(c):
    """First year the PTE tax applies: the plan input, else plan start + 1, never before PTE_EARLIEST_YEAR."""
    first = c.get('pte_first_year')
    if first is None:
        first = int(c.get('plan_start', PTE_EARLIEST_YEAR - 1)) + 1
    return max(int(first), PTE_EARLIEST_YEAR)


def _scorp_pte_tax(c, year, net_business_income):
    """Illinois pass-through-entity tax when the election is on, the year is at or after the first election year, and the resident state is Illinois."""
    if not c.get('pte_election') or year < pte_first_year(c) or str(_aa.state_for_year(c, year) or '').strip().lower() != 'illinois':
        return 0.0
    return max(0.0, net_business_income) * float(c.get('pte_rate', 0.0495) or 0.0)


def apply_income(
    c: dict[str, Any],
    *,
    year: int,
    h_age: int,
    w_age: int,
    h_alive: bool,
    w_alive: bool,
    bal: dict[str, float],
    row: dict[str, Any],
    note_princ_yr: float,
    note_int_yr: float,
    equity_on: bool,
    disability_on: bool,
    sehi_deduction_source_amount: Callable[..., float],
    ss_ratio: Callable[[int, int], float],
    ss_first_claim_year_month_fraction: Callable[[int, int, Any], float],
    ss_claim_factor: Callable[..., float],
    ss_spousal_excess_factor: Callable[..., float],
    ss_survivor_reduction_factor: Callable[..., float],
    ss_funding_factor: Callable[[int], float],
    fra_for_birth_year: Callable[..., float],
    rental_book: Any = None,
) -> IncomeResult:
    """Earned income, payroll/SE tax, 401(k)/HSA contributions, Social
    Security (incl. survivor benefit), annuity income, and note income --
    the largest single block in the legacy per-year loop, in original
    order:

    1. **Earned income** -- wages/SE/S-corp income, with scenario overrides
       for extension years and a live-plan YTD blend override, then halted
       and replaced by disability-insurance benefit income if a configured
       disability event is active for this year (an advanced-module,
       per-year event embedded here rather than a genuinely separable
       stage -- see the module-level note below).
    2. **Payroll / self-employment tax** -- sole-prop SE tax or S-corp
       payroll (employee + employer FICA), Additional Medicare tax, and
       the half-SE-tax / SEHI / QBI deductions, producing
       ``net_earned_taxable`` -- the earned-income figure (net of real
       Schedule C business expenses) that actually drives AGI, not the
       gross ``earned_base``.
    3. **401(k) contribution** -- deposited to the first owner-0 401(k)/
       pre-tax account, plus the one-time workplace-plan rollover to an
       IRA in the configured rollover year.
    4. **HSA contribution** -- deposited to the first owner-0 HSA account.
    5. **Social Security** -- each spouse's claimed benefit (direct
       SSA-quoted table lookup, or reduction/delayed-credit factor off
       PIA), the dual-entitlement excess-spousal top-up, the survivor
       benefit take-over after a death, and the SS funding-cut haircut.
    6. **Annuity income** -- pension, single-life, joint-life, and QLAC
       annuity cash flows, death-governed (folded into the existing
       single/joint annuity slots per #295, not tracked separately).
    7. **Note income** -- this year's note principal/interest, already
       computed by the home-sale stage just before this one; passed in
       read-only and written straight onto ``row`` here, matching the
       original code's placement of those two lines inside this section.

    ``bal`` (401k/HSA deposits) and ``row`` (every per-year reporting
    field this stage owns, including the account-flow sub-dicts hanging
    off it) are mutated in place -- dict mutation crosses the function
    boundary naturally in Python, exactly as with Stage 3's ``bal`` and
    ``account_*`` dicts. The seventeen values later stages read as bare
    locals in the same iteration come back via :class:`IncomeResult`;
    see its docstring for why a named tuple.

    The Social Security age-factor/date-math helpers (``ss_claim_factor``,
    ``ss_spousal_excess_factor``, ``ss_survivor_reduction_factor``,
    ``ss_ratio``, ``ss_first_claim_year_month_fraction``,
    ``ss_funding_factor``) and the
    SEHI-source helper (``sehi_deduction_source_amount``) are passed in
    rather than reimplemented here: in the legacy engine they are nested
    closures over ``c`` (and, transitively, over sibling closures like
    ``_wellness_premium_for_age``/``_path_ratio``) with no dependency on
    any loop-mutable state, so injecting them keeps this a pure move --
    duplicating tax/SSA date-math into a second implementation would risk
    silent drift that a golden-master test pinning only aggregate scalars
    might not catch.

    Equity-comp and disability-insurance per-year events are genuinely
    embedded here, not bolted on: disability directly zeroes
    ``earned_base`` and substitutes benefit income for the rest of this
    stage's SE/payroll-tax math to run against, so there is no clean seam
    to split it into its own function without threading that same
    zeroed-``earned_base`` handoff back out and in again. Both still call
    the existing, separately-owned helpers (``equity_comp_year_events``,
    imported here unchanged; the disability math was never a standalone
    helper in the legacy engine, only inline per-year logic) exactly as
    before -- this only relocates the orchestration.
    """
    # ── Earned income ──────────────────────────────────────────────────
    if c['earn_start'] <= year <= c['earn_end']:
        base_earn_end = c.get('base_earn_end', c['earn_end'])
        if year > base_earn_end:
            ext_growth  = c.get('scen_retire_inc_growth', c['earn_inc'])
            ext_base    = c['earned'] * (1 + c['earn_inc']) ** (base_earn_end - c['earn_start'])
            earned_base = ext_base * (1 + ext_growth) ** (year - base_earn_end)
        else:
            earned_base = c['earned'] * (1 + c['earn_inc']) ** (year - c['earn_start'])
    else:
        earned_base = 0.0
    earned_base = c.get('ytd_blend_earned_override', {}).get(year, earned_base)

    # ── Advanced modules: per-year tax events (all zero unless enabled) ───
    equity_events = {'ordinary_income': 0.0, 'amt_preference': 0.0, 'ltcg_gain': 0.0, 'cash_proceeds': 0.0}
    if equity_on:
        equity_events = _equity_comp_year_events(c.get('equity_comp', []), year, c['plan_start'])
    di_taxable = 0.0
    di_cash = 0.0
    if disability_on:
        _di = c.get('disability', {}) or {}
        _sim = int(_di.get('simulate_year', 0) or 0)
        _pols = _di.get('policies', []) or []
        if _sim and _pols:
            _bp = max((int(p.get('benefit_period_years', 0) or 0) for p in _pols), default=0)
            if _sim <= year < _sim + max(1, _bp):
                # Disability halts earned income; the DI benefit replaces it.
                earned_base = 0.0
                _annual = sum(float(p.get('monthly_benefit', 0.0) or 0.0) for p in _pols) * 12.0
                if year == _sim:
                    _elim = max((int(p.get('elimination_days', 0) or 0) for p in _pols), default=0)
                    _annual *= max(0.0, 365.0 - _elim) / 365.0
                di_cash = _annual
                # Benefit is taxable ordinary income when funded with pre-tax premium.
                if any(p.get('premium_pre_tax') for p in _pols):
                    di_taxable = _annual
                row['disability_benefit'] = _annual
                row['disability_benefit_taxable'] = di_taxable

    row['earned'] = earned_base
    if equity_events['ordinary_income'] > 0:
        row['equity_comp_ordinary_income'] = equity_events['ordinary_income']
    if equity_events['amt_preference'] > 0:
        row['equity_comp_amt_preference'] = equity_events['amt_preference']

    # ── Payroll / self-employment tax ───────────────────────────────────
    se_tax = 0.0; half_se_ded = 0.0; sehi_ded = 0.0; qbi_ded = 0.0
    payroll_tax = 0.0
    # net_earned_taxable is the earned-income figure that should actually
    # drive AGI/ordinary-income-tax and cash flow -- gross earned_base net
    # of the real Schedule C business expenses / home office deduction
    # (biz_exp/home_off), which previously only reduced the SE-tax and QBI
    # bases and never reduced AGI or appeared as a cash outflow anywhere.
    net_earned_taxable = 0.0
    business_expenses_yr = 0.0
    ss_test_earnings = 0.0   # wages / net SE earnings counted by the SS earnings test
    deferral_comp = 0.0      # compensation a 401(k) elective deferral can come out of
    if earned_base > 0:
        if c['entity'] == 'sole_prop':
            net_se   = earned_base - c['biz_exp'] - c['home_off']
            se_base  = net_se * c['se_factor']
            ss_se    = min(se_base, c['ss_wage_base']) * c['ss_se_rate']
            med_se   = se_base * c['med_se_rate']
            se_tax   = ss_se + med_se
            if c['se_half_ded']:
                half_se_ded = se_tax / 2
            sehi_source = sehi_deduction_source_amount(year, h_age, w_age, h_alive, w_alive)
            sehi_ded = min(sehi_source, net_se)
            if c['qbi_elig']:
                qbi_base = net_se - half_se_ded - sehi_ded
                qbi_ded  = qbi_base * 0.20
            payroll_tax = se_tax
            net_earned_taxable = net_se
            deferral_comp = max(0.0, net_se - half_se_ded)
            ss_test_earnings = max(0.0, net_se)
            business_expenses_yr = c['biz_exp'] + c['home_off']
        else:
            # S-Corp: payroll tax only on W-2 salary, not the full distribution
            # Extension years may use a scenario salary override
            base_earn_end = c.get('base_earn_end', c['earn_end'])
            if year > base_earn_end and 'scen_retire_salary' in c:
                salary = c['scen_retire_salary']
            else:
                salary = c['scorp_salary']
            salary       = min(salary, earned_base)   # can't exceed total income
            # Employee + employer FICA on salary only.  Employer FICA is a
            # business expense that reduces distributable income/QBI.
            ss_ee   = min(salary, c['ss_wage_base']) * c['ss_ee_rate']
            ss_er   = min(salary, c['ss_wage_base']) * c['ss_ee_rate']   # employer match
            med_ee  = salary * c['med_ee_rate']
            med_er  = salary * c['med_ee_rate']
            employer_fica = ss_er + med_er
            payroll_tax  = ss_ee + ss_er + med_ee + med_er
            distribution = max(0, earned_base - c['biz_exp'] - c['home_off'] - salary - employer_fica)
            # Illinois 1.5% Personal Property Replacement Income Tax (FIN-008, 35 ILCS 5/201(c)):
            # an entity-level tax on the S-corp's Illinois net income less the standard
            # exemption. It is deductible by the entity, so like employer FICA it reduces
            # the distribution, the QBI base and the owner's federal taxable income.
            # Base approximation: net business income after salary and employer FICA, all
            # treated as Illinois-apportioned (base and PTE approach approved by the CPA, 2026-11).
            replacement_tax = _scorp_replacement_tax(c, year, distribution)
            distribution = max(0, distribution - replacement_tax)
            row['scorp_replacement_tax'] = replacement_tax
            # Illinois PTE tax election (CPA-approved approach): the entity pays rate x its net income after the
            # replacement tax, deducts it federally (outside the SALT cap) like any entity expense, and the owner
            # takes a credit against the Illinois tax (applied in apply_agi_and_tax).
            pte_tax = _scorp_pte_tax(c, year, distribution)
            row['scorp_pte_base'] = distribution if pte_tax > 0 else 0.0   # income the owner's Illinois return excludes
            distribution = max(0, distribution - pte_tax)
            row['scorp_pte_tax'] = pte_tax
            replacement_tax += pte_tax   # both are paid from cash by the entity
            # SEHI: deducted via W-2 box 1 treatment. Real law requires the
            # premium to actually be added to the shareholder-employee's W-2
            # Box 1 wages for the personal SEHI deduction to be allowed at
            # all; when sehi_added_to_w2 is off, no deduction is allowed.
            sehi_source = sehi_deduction_source_amount(year, h_age, w_age, h_alive, w_alive)
            sehi_ded = min(sehi_source, salary + distribution) if c.get('scorp_sehi_on_w2', True) else 0.0
            # QBI on distribution (salary excluded from QBI base)
            if c['qbi_elig']:
                qbi_base = distribution - sehi_ded
                qbi_ded  = max(0, qbi_base * 0.20)
            # The Illinois replacement tax and the optional PTE tax election are modeled above.
            net_earned_taxable = salary + distribution
            deferral_comp = max(0.0, salary)   # a deferral comes out of W-2 wages, never the distribution
            ss_test_earnings = salary   # S-corp distributions are not earnings
            # The replacement tax is paid by the entity out of cash, like a business expense.
            business_expenses_yr = c['biz_exp'] + c['home_off'] + replacement_tax

        # Additional Medicare tax applies to Medicare wages / SE earnings,
        # not to S-corp distributions.
        add_med_base = se_base if c['entity'] == 'sole_prop' else salary
        if add_med_base > c['add_med_thr']:
            payroll_tax += (add_med_base - c['add_med_thr']) * c['add_med_rate']

    row['sehi_deduction_source'] = sehi_deduction_source_amount(year, h_age, w_age, h_alive, w_alive) if earned_base > 0 else 0.0
    row['payroll_tax'] = payroll_tax
    row['business_expenses_yr'] = business_expenses_yr

    # Remaining-year proration for the current calendar year (see
    # ytd_projection_blend.py) — today's live balance already reflects
    # whatever contributions have actually happened so far this year, so
    # only the remaining fraction of the year's contribution is added.
    _contrib_proration = c.get('ytd_blend_contrib_proration', {}).get(year, 1.0)

    # ── 401k contribution ───────────────────────────────────────────────
    k401_contrib = 0.0
    if c['earn_start'] <= year <= c['earn_end']:
        k401_limit_yr = c['k401_lim'] * ((1 + c.get('brk_inf', c.get('inf', 0.025))) ** max(0, year - c['plan_start'])) if c.get('k401_limit_indexed', True) else c['k401_lim']
        k401_contrib = min(c['k401_mo']*12, k401_limit_yr, deferral_comp) * _contrib_proration
        row['k401_limit_used'] = k401_limit_yr
        _k401_acct = _aa.first_account(c, owner_idx=0, acct_type='401k') or _aa.first_pretax(c, 0)
        _aa.deposit(bal, _k401_acct, k401_contrib)
        _add_account_flow(row['_account_deposits'], _k401_acct, k401_contrib)
        _tag_deposit_source(row, _k401_acct, '401(k) Contribution', k401_contrib)
    row['k401_contrib'] = k401_contrib

    # workplace plan rollover after contributions end
    ROLLOVER_401K_YEAR = c['rollover_401k_yr']
    # Both sides are resolved with accounts() rather than first_account():
    # first_account() falls back to all_acct_ids[0] when nothing matches, so
    # a household with no owner-0 401(k) — or no owner-0 traditional IRA —
    # would silently resolve to an arbitrary account of any tax type, and
    # this block would move a whole balance into (or out of) e.g. checking.
    # The destination also excludes the source: with a 401(k) and no IRA the
    # pre-tax fallback used to resolve back to the source account, and
    # crediting then zeroing the same account destroyed the balance outright.
    _k401_ids = _aa.accounts(c, owner_idx=0, acct_type='401k')
    _k401_id = _k401_ids[0] if _k401_ids else None
    _dest_ids = list(_aa.accounts(c, owner_idx=0, acct_type='traditional_ira')) or [
        _a for _a in _aa.accounts(c, owner_idx=0, tax='pre_tax') if _a != _k401_id]
    _ira_dest = _dest_ids[0] if _dest_ids else None
    _rolled = False
    if year == ROLLOVER_401K_YEAR and _k401_id and _ira_dest and bal.get(_k401_id, 0) > 0:
        amt = bal.get(_k401_id, 0)
        bal[_ira_dest] = bal.get(_ira_dest, 0) + amt
        bal[_k401_id] = 0.0
        _add_account_flow(row['_account_transfers_out'], _k401_id, amt)
        _add_account_flow(row['_account_transfers_in'], _ira_dest, amt)
        _rolled = True
    row['k401_rollover'] = 1.0 if _rolled else 0.0

    # ── HSA contribution ─────────────────────────────────────────────────
    hsa_contrib = 0.0
    hsa_people_eligible = (1 if h_alive and h_age < 65 else 0) + (1 if w_alive and w_age < 65 else 0)
    if year <= c['hsa_last_contrib'] and (not c.get('hsa_requires_hdhp', True) or hsa_people_eligible > 0):
        hsa_limit_yr = c['hsa_contrib_base'] * ((1 + c.get('brk_inf', c.get('inf', 0.025))) ** max(0, year - c['plan_start'])) if c.get('hsa_limit_indexed', True) else c['hsa_contrib_base']
        catchups = ((1 if h_alive and 55 <= h_age < 65 else 0) + (1 if w_alive and 55 <= w_age < 65 else 0)) * c.get('hsa_catchup', 0.0)
        hsa_contrib = (hsa_limit_yr + catchups) * _contrib_proration
        row['hsa_limit_used'] = hsa_limit_yr
        row['hsa_catchups_used'] = catchups
        _hsa_acct = _aa.first_hsa(c, 0)
        _aa.deposit(bal, _hsa_acct, hsa_contrib)
        _add_account_flow(row['_account_deposits'], _hsa_acct, hsa_contrib)
        _tag_deposit_source(row, _hsa_acct, 'HSA Contribution', hsa_contrib)
    row['hsa_contrib'] = hsa_contrib

    # ── Pre-tax contributions leave AGI ─────────────────────────────────
    # A traditional 401(k) deferral comes out of W-2 wages / net SE income
    # and an HSA contribution is an above-the-line deduction (Form 8889; a
    # >2% S-corp shareholder's W-2-routed contribution nets the same way),
    # so both reduce the earned income every AGI, state-tax and Roth-sizing
    # reader uses. FICA/SE tax above is unchanged: neither is exempt from it
    # here. A sole proprietor's own-plan deferral also reduces QBI; an S-corp
    # QBI base is the distribution, which a wage deferral never touches.
    pretax_contributions = k401_contrib + hsa_contrib
    net_earned_taxable -= pretax_contributions
    if c['entity'] == 'sole_prop' and c['qbi_elig'] and k401_contrib > 0:
        qbi_ded = max(0.0, qbi_ded - 0.20 * k401_contrib)
    row['pretax_payroll_deductions'] = pretax_contributions
    # Inputs for the Section 199A limits applied in apply_agi_and_tax (FIN-001): the QBI base the
    # tentative 20% deduction came from, and the W-2 wages paid by the business (S-corp salary).
    row['_qbi_income'] = qbi_ded / 0.20 if (c['qbi_elig'] and qbi_ded > 0) else 0.0
    row['_qbi_w2_wages'] = salary if (earned_base > 0 and c['entity'] != 'sole_prop') else 0.0

    # ── Social Security ──────────────────────────────────────────────────
    # Each spouse's benefit table (ss_benefit_age_62..70) holds the actual
    # SSA-quoted monthly amount for every claim age - real government
    # figures, not back-solved estimates. The claimed amount is a direct
    # table lookup at the configured claim age, so it always moves the
    # correct direction (lower before FRA, higher after) by construction.
    h_claim_age = max(62, min(70, int(c.get('h_ss_claim_age', c.get('ss_claim_age', 70)) or 70)))
    w_claim_age = max(62, min(70, int(c.get('w_ss_claim_age', c.get('ss_claim_age', 70)) or 70)))
    # System review 2026-09-07 N2: h_ss_claim_year/w_ss_claim_year are
    # already the precise year derived from claim_date (when present) --
    # deriving h_ss_yr as h_dob_yr + h_claim_age instead threw that
    # precision away by round-tripping back through a whole-year age.
    # Falls back to the age-derived year for callers that never ran
    # through data_io._ss_claim_from_date_or_age (e.g. a bare synthetic
    # config dict in a unit test).
    h_ss_yr = int(c.get('h_ss_claim_year') or (c['h_dob_yr'] + h_claim_age))
    w_ss_yr = int(c.get('w_ss_claim_year') or (c['w_dob_yr'] + w_claim_age))
    # Fractional claim age (e.g. 66.33), used only for the SSA
    # reduction/delayed-credit factor below, which already interpolates
    # by month -- it was simply never given anything but a whole-year
    # age before. The whole-year h_claim_age/w_claim_age above is kept
    # for the benefit-table lookup, which is genuinely keyed on whole
    # SSA-quoted ages.
    h_claim_age_precise = float(c.get('h_ss_claim_age_precise', h_claim_age) or h_claim_age)
    w_claim_age_precise = float(c.get('w_ss_claim_age_precise', w_claim_age) or w_claim_age)
    h_benefit_table = c.get('h_ss_benefit_table', {}) or {}
    w_benefit_table = c.get('w_ss_benefit_table', {}) or {}
    h_pia = float(c.get('h_ss_pia', 0.0) or 0.0) or h_benefit_table.get(67, 0.0)
    w_pia = float(c.get('w_ss_pia', 0.0) or 0.0) or w_benefit_table.get(67, 0.0)
    h_fra_override = c.get('h_fra_age')
    w_fra_override = c.get('w_fra_age')
    # Prefer the real SSA-quoted table entry for the chosen claim age. If
    # that specific age wasn't entered, derive it from the FRA/PIA amount
    # via the SSA reduction/delayed-credit factor instead of defaulting
    # flatly to the FRA amount (which is only correct when claiming at FRA).
    # h_monthly_claim / w_monthly_claim are each spouse's OWN reduced (or
    # delayed-credited) retirement benefit — the record used both for the
    # living benefit below and, unchanged, for the survivor benefit further
    # down.  The spousal excess is added only to the living benefit; it is
    # deliberately NOT baked into these records (a survivor benefit derives
    # from the deceased's own retirement record, never their spousal top-up).
    h_monthly_claim = h_benefit_table.get(h_claim_age) or (h_pia * ss_claim_factor(h_claim_age_precise, c['h_dob_yr'], h_fra_override))
    w_monthly_claim = w_benefit_table.get(w_claim_age) or (w_pia * ss_claim_factor(w_claim_age_precise, c['w_dob_yr'], w_fra_override))
    spousal_on = bool(c.get('spousal_benefits_enabled', True))

    # Excess-spousal benefit (SSA dual-entitlement method).  A claimant who is
    # also entitled to their own retirement benefit receives their own reduced
    # benefit PLUS the excess spousal amount:
    #     own_reduced + max(0, 0.5*worker_PIA - own_PIA) * excess_factor
    # This is NOT max(own, 0.5*worker_PIA): the greater-of form would discard
    # the claimant's permanent early-claim reduction on their own record and
    # overstate the benefit for life.  The excess is computed off PIAs (full,
    # unreduced benefits), floored at zero when the claimant's own PIA already
    # meets/exceeds half the worker's PIA, and only THEN reduced on the
    # spousal schedule (ss_spousal_excess_factor, no delayed credits).  Two
    # gates apply: (1) the WORKER must have actually filed — the spousal
    # amount cannot be paid until the year the worker claims — and (2) both
    # spouses must be alive (once a spouse dies the survivor logic below
    # governs).  The reduction factor is set by the claimant's age when the
    # spousal benefit first becomes payable, i.e. the later of their own
    # filing year and the worker's filing year.
    h_ss = 0.0
    if h_alive and year >= h_ss_yr:
        h_monthly = h_monthly_claim
        if spousal_on and w_alive and year >= w_ss_yr:
            _h_sp_start_age = max(h_ss_yr, w_ss_yr) - c['h_dob_yr']
            _h_sp_factor = ss_spousal_excess_factor(_h_sp_start_age, c['h_dob_yr'], h_fra_override)
            h_monthly += max(0.0, 0.5 * w_pia - h_pia) * _h_sp_factor
        h_ss = h_monthly * 12 * ss_ratio(year, h_ss_yr) * ss_first_claim_year_month_fraction(year, h_ss_yr, c.get('h_ss_claim_month', c.get('h_dob_month')))
        h_ss = _apply_ss_earnings_test(c, bal, row, 'h', year, h_ss, h_monthly * ss_ratio(year, h_ss_yr), ss_test_earnings, h_claim_age_precise, h_fra_override, ss_claim_factor, fra_for_birth_year)
    w_ss = 0.0
    if w_alive and year >= w_ss_yr:
        w_monthly = w_monthly_claim
        if spousal_on and h_alive and year >= h_ss_yr:
            _w_sp_start_age = max(w_ss_yr, h_ss_yr) - c['w_dob_yr']
            _w_sp_factor = ss_spousal_excess_factor(_w_sp_start_age, c['w_dob_yr'], w_fra_override)
            w_monthly += max(0.0, 0.5 * h_pia - w_pia) * _w_sp_factor
        w_ss = w_monthly * 12 * ss_ratio(year, w_ss_yr) * ss_first_claim_year_month_fraction(year, w_ss_yr, c.get('w_ss_claim_month', c.get('w_dob_month')))

    # SS survivor benefit is symmetrical: survivor receives the larger
    # claimed benefit record (subject to survivor percentage), regardless of
    # which spouse dies first.
    #
    # FIN-001 (system review 2026-09-25): this used to take a one-time
    # snapshot at the death year -- zero if the worker died before their
    # planned claim year, frozen at its death-year nominal dollar amount
    # forever after (no COLA), and paid at any survivor age with no age-60
    # gate or early-survivor-claim reduction. Rebuilt to derive the
    # survivor's benefit each year from the deceased's own record: if the
    # worker had already claimed, the widow(er) limit (the greater of their
    # claimed amount and 82.5% of PIA); if they died before claiming, their
    # PIA plus any delayed retirement credits earned up to death. That base
    # amount is indexed by COLA through the CURRENT year (not frozen at
    # death), gated on the survivor being at least 60, and reduced for an
    # early survivor claim exactly like a worker's own early retirement
    # claim is.
    _survivor_uses_deceased_claim_age = bool(c.get('survivor_benefit_uses_deceased_claim_age', True))

    def _survivor_base_and_reference_year(record_pia, record_monthly_claim, record_claim_yr, record_dob_yr, record_fra_override, death_yr, record_benefit_table):
        if not _survivor_uses_deceased_claim_age:
            # Policy override (survivor_benefit_uses_deceased_claim_age =
            # FALSE): ignore the deceased's actual claim record/age and value
            # the survivor benefit as if they had delayed to age 70, same
            # dollar figure this flag has always selected. Indexed from the
            # deceased's actual claim year, same as the pre-fix code did for
            # this branch.
            return record_benefit_table.get(70, record_pia), record_claim_yr, None
        if death_yr >= record_claim_yr:
            # Already claimed (W1-03, R1214-FIN-03). The widow(er) benefit is the deceased's
            # PIA, or their actual benefit if that includes delayed credits, reduced for the
            # survivor's age. RIB-LIM (82.5% of PIA, or the deceased's own reduced benefit if
            # larger) is a CEILING on that reduced amount, and applies only when the deceased
            # claimed below PIA; a deceased who claimed at or after FRA keeps their full
            # (delayed-credit) amount and no ceiling applies.
            _base, _ceiling = survivor_claimed_base_and_ceiling(record_pia, record_monthly_claim)
            return _base, record_claim_yr, _ceiling
        # Died before claiming: PIA plus DRCs earned to death (no reduction
        # for dying before FRA -- the full, un-reduced PIA applies; a claim
        # age past FRA credits delayed retirement credits up to age 70).
        age_at_death = death_yr - record_dob_yr
        drc_claim_age = max(67.0, min(70.0, float(age_at_death)))
        drc_factor = ss_claim_factor(drc_claim_age, record_dob_yr, record_fra_override) if age_at_death > 67 else 1.0
        return record_pia * drc_factor, death_yr, None

    # W4-10: when the survivor benefit starts (survivor_benefit_start). The default 'earliest'
    # keeps the prior behaviour; the switch policies let the survivor take their own benefit
    # first and the unreduced survivor benefit from survivor full retirement age.
    _survivor_start_policy = survivor_benefit_start_policy(c)

    def _survivor_start_age(surv, base, ceiling, ref_yr, own_monthly, own_claim_yr, deceased_death_yr, fra_override):
        return survivor_benefit_start_age(
            _survivor_start_policy, survivor_dob_yr=c[f'{surv}_dob_yr'], survivor_fra_override=fra_override,
            deceased_death_yr=deceased_death_yr,
            survivor_last_yr=min(int(c.get('plan_end', year) or year), int(c.get(f'{surv}_death_yr') or year)),
            base=base, ceiling=ceiling, ref_yr=ref_yr, own_monthly=own_monthly, own_claim_yr=own_claim_yr,
            survivor_pct=float(c['ss_surv']), ss_ratio=ss_ratio)

    if not h_alive and w_alive and year > c['h_death_yr']:
        h_survivor_base, h_survivor_ref_yr, h_survivor_ceiling = _survivor_base_and_reference_year(
            h_pia, h_monthly_claim, h_ss_yr, c['h_dob_yr'], h_fra_override, c['h_death_yr'], h_benefit_table)
        # The reduction factor is fixed at the survivor's age when the survivor
        # benefit starts (age 60, their age the year after the death if older,
        # or survivor FRA under a switch policy), not recomputed off the growing
        # current age -- SSA's "the percentage is set once you start collecting".
        w_survivor_start_age = _survivor_start_age('w', h_survivor_base, h_survivor_ceiling, h_survivor_ref_yr,
                                                   w_monthly_claim, w_ss_yr, c['h_death_yr'], w_fra_override)
        if w_age >= w_survivor_start_age:
            w_reduction = ss_survivor_reduction_factor(w_survivor_start_age, c['w_dob_yr'], w_fra_override)
            _h_mo = survivor_monthly_amount(h_survivor_base, h_survivor_ceiling, w_reduction)
            h_ss_at_death = _h_mo * 12 * ss_ratio(year, h_survivor_ref_yr)
        else:
            h_ss_at_death = 0.0
        w_ss = max(w_ss, h_ss_at_death * c['ss_surv'])
        h_ss = 0
    if not w_alive and h_alive and year > c['w_death_yr']:
        w_survivor_base, w_survivor_ref_yr, w_survivor_ceiling = _survivor_base_and_reference_year(
            w_pia, w_monthly_claim, w_ss_yr, c['w_dob_yr'], w_fra_override, c['w_death_yr'], w_benefit_table)
        h_survivor_start_age = _survivor_start_age('h', w_survivor_base, w_survivor_ceiling, w_survivor_ref_yr,
                                                   h_monthly_claim, h_ss_yr, c['w_death_yr'], h_fra_override)
        if h_age >= h_survivor_start_age:
            h_reduction = ss_survivor_reduction_factor(h_survivor_start_age, c['h_dob_yr'], h_fra_override)
            _w_mo = survivor_monthly_amount(w_survivor_base, w_survivor_ceiling, h_reduction)
            w_ss_at_death = _w_mo * 12 * ss_ratio(year, w_survivor_ref_yr)
        else:
            w_ss_at_death = 0.0
        h_ss = max(h_ss, w_ss_at_death * c['ss_surv'])
        w_ss = 0

    row['h_ss_claim_age_used'] = h_claim_age
    row['w_ss_claim_age_used'] = w_claim_age

    _ss_funding_factor_yr = ss_funding_factor(year)
    if _ss_funding_factor_yr != 1.0:
        h_ss *= _ss_funding_factor_yr
        w_ss *= _ss_funding_factor_yr
    row['ss_funding_factor'] = _ss_funding_factor_yr
    row['ss_funding_discount_pct'] = max(0.0, 1.0 - _ss_funding_factor_yr)
    row['h_ss'] = h_ss
    row['w_ss'] = w_ss

    # ── Annuity income (death-governed) ─────────────────────────────────
    pension = annuity_cash_income(c['wife_pension'], year) if w_alive else 0
    # #295: a QLAC is a deferred single-life annuity purchased with
    # qualified (pre-tax) dollars -- same shape and tax treatment
    # (100% taxable, no cash/dividend component) as this household's
    # existing Single Annuity slot, so its income is folded directly
    # into wife_single_ann/h_single_ann: every downstream consumer of
    # that value (AGI, ACA premium credit, federal/state tax, terminal
    # net worth's annuity PV) already treats it as "this person's fully
    # taxable single-life annuity income for the year" and needs no
    # separate wiring. wife_qlac_ann/h_qlac_ann are still tracked
    # separately on the row for reporting visibility.
    wife_qlac_ann = annuity_cash_income(c['wife_qlac'], year) if (w_alive and c['wife_qlac'].get('enabled')) else 0
    h_qlac_ann = annuity_cash_income(c['h_qlac'], year) if (h_alive and c['h_qlac'].get('enabled')) else 0
    wife_single_ann = (annuity_cash_income(c['wife_single'], year) if w_alive else 0) + wife_qlac_ann
    wife_joint_ann  = (annuity_cash_income(c['wife_joint'], year)
                      if (w_alive or h_alive) else 0)
    if not w_alive and h_alive:
        wife_joint_ann *= c['js_pct']
    h_single_ann    = (annuity_cash_income(c['h_single'], year) if h_alive else 0) + h_qlac_ann
    h_joint_ann     = (annuity_cash_income(c['h_joint'], year)
                      if (h_alive or w_alive) else 0)
    if not h_alive and w_alive:
        h_joint_ann *= c['js_pct']

    row.update({'pension': pension,
                'wife_single_ann': wife_single_ann,
                'wife_joint_ann': wife_joint_ann,
                'h_single_ann': h_single_ann,
                'h_joint_ann': h_joint_ann,
                'wife_qlac_ann': wife_qlac_ann,
                'h_qlac_ann': h_qlac_ann})

    # ── Note income ──────────────────────────────────────────────────────
    row['note_princ'] = note_princ_yr
    row['note_int']   = note_int_yr

    # ── Rental properties (WP12.2) ───────────────────────────────────────
    # Rent, expenses, debt service, depreciation and any sale, per property.
    # The net reaches AGI after the passive-loss limit (AGI stage) and cash
    # through the withdrawal cascade; None (feature off) adds nothing.
    rental_year = rental_book.year_flows(year) if rental_book is not None else None

    return IncomeResult(
        earned_base=earned_base,
        net_earned_taxable=net_earned_taxable,
        half_se_ded=half_se_ded,
        sehi_ded=sehi_ded,
        qbi_ded=qbi_ded,
        payroll_tax=payroll_tax,
        business_expenses_yr=business_expenses_yr,
        h_ss=h_ss,
        w_ss=w_ss,
        pension=pension,
        wife_single_ann=wife_single_ann,
        wife_joint_ann=wife_joint_ann,
        h_single_ann=h_single_ann,
        h_joint_ann=h_joint_ann,
        equity_events=equity_events,
        di_taxable=di_taxable,
        di_cash=di_cash,
        rental_year=rental_year,
        pretax_contributions=pretax_contributions,
    )


def _add_account_flow(target: dict[str, float], acct: str | None, amount: float) -> None:
    amount = float(amount or 0.0)
    if acct and abs(amount) > 1e-9:
        target[acct] = target.get(acct, 0.0) + amount


def _tag_deposit_source(target: dict[str, Any], acct: str | None, source: str, amount: float) -> None:
    """Record a human-readable source label for a deposit, alongside the
    existing flat account-deposits total (which remains unchanged and is
    still the authoritative per-account aggregate for reconciliation).
    """
    amount = float(amount or 0.0)
    if acct and abs(amount) > 1e-9:
        sources = target.setdefault('_account_deposit_sources', {}).setdefault(acct, [])
        sources.append({'source': source, 'amount': amount})
