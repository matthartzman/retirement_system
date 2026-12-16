import os
from .workbook_common import (
    BLUE,
    DGRAY,
    FMT_DOLLAR,
    FMT_PCT,
    FMT_SCORE,
    FMT_YEAR,
    GREEN,
    LGRAY,
    NAVY,
    ORANGE,
    RED,
    STATE_TAX_RULES,
    TAX_BASE_YEAR,
    WHITE,
    col_factors,
    get_column_letter,
    indexed_federal_estate_exemption,
    estate_exemption_dsue_kwargs,
    federal_cst_exclusion,
    marginal_rate,
    module_enabled,
    qc,
    resolved_state_estate_exemption,
    salt_cap,
    section_title,
    standard_deduction,
    state_estate_tax,
    state_income_tax,
    supported_states,
    write_cell,
    write_hdr,
)
from ..person_labels import display_accounts_in_text as _display_accounts_in_text
from ..person_labels import member_nick
from .. import strategy_sweep
from ..core import PORTABILITY_ASSUMED_NOTICE, state_retirement_exclusion_count
from ..projection_stages.income import pte_first_year as _pte_first_year
from . import summary_figures
from .sheets_strategy_pair_worker import evaluate_claim_age_pair
from ..planning_engines import _SCENARIO_IRRELEVANT_KEYS, _roth_irmaa_target_threshold

# Keys stripped from the config handed to a pool worker. The first group is
# planning_engines._SCENARIO_IRRELEVANT_KEYS -- derived outputs no projection
# stage reads, which run_scenario() itself already excludes from its own
# deep-copy scope precisely because copying them was the dominant cost. The
# second group is the per-projection-run memo caches: a freshly spawned worker
# calls run_scenario(), which deep-copies whatever config it is given and
# rebuilds its memos from scratch, so shipping a populated memo (numpy arrays
# and all) across the process boundary buys the worker nothing and costs a
# full pickle round-trip on every one of the ~33 submits in a sweep.
_WORKER_STRIPPED_CONFIG_KEYS = frozenset(_SCENARIO_IRRELEVANT_KEYS) | {
    '_ann_pmt_memo',
    '_survivor_bucket_memo',
}

# Per-pair ceiling on how long we will wait for a pool worker. A single pair
# evaluation (projection plus its Monte Carlo run) normally takes well under a
# second to a few seconds, so this is generous headroom rather than a tight
# bound -- its only job is to make sure one wedged worker degrades the build
# to the serial path instead of hanging it forever.
_PAIR_RESULT_TIMEOUT_S = 120.0

# Multi-user server: the gateway caps each build's process pool through this variable so several
# users' builds do not oversubscribe the CPUs. Unset or invalid means today's cpu_count - 1.
BUILD_POOL_MAX_ENV = 'RETIREMENT_SYSTEM_BUILD_POOL_MAX'


def _pool_size_cap():
    default = max(1, (os.cpu_count() or 2) - 1)
    try:
        cap = int(str(os.environ.get(BUILD_POOL_MAX_ENV, '') or '').strip())
    except ValueError:
        return default
    return max(1, min(cap, default)) if cap > 0 else default
def build_sheet_retirement_strategy(ws, c, rows):
    """Retirement Strategy"""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'RETIREMENT STRATEGY & INVESTMENT POLICY STATEMENT', 8)

    # Item 291 Class 5/6: the key-risks row below was hardcoded 'Illinois
    # Residency' / '$4M IL exemption' regardless of the household's actual
    # resident state. Dispatched through the same state_estate_tax() used by
    # Sheet 14 (Class 2) so this summary agrees with the detailed section
    # rather than presenting a different picture of the same mechanism.
    _resident_state = str(c.get('state', '') or '')
    try:
        # Item 3.6 (F5): resolved_state_estate_exemption corrects the shipped
        # $4M (Illinois's own exemption) default for a non-Illinois resident
        # state to that state's real statutory exemption instead.
        _state_exempt = resolved_state_estate_exemption(_resident_state, float(c.get('il_exempt', 0.0) or 0.0)) or None
    except (TypeError, ValueError):
        _state_exempt = None
    _est_tax, _est_status = state_estate_tax(_resident_state, 1.0, _state_exempt)
    if _est_status == 'computed':
        _residency_label = f'{_resident_state} Residency'
        _residency_note = (
            f'Estate exposure above the ${_state_exempt/1e6:,.1f}M {_resident_state} exemption; '
            'see Sheet 13 & 14' if _state_exempt else 'See Sheet 13 & 14'
        )
    elif _est_status == 'not_modeled':
        _residency_label = f'{_resident_state} Residency'
        _residency_note = (
            f'{_resident_state} levies a state estate tax this engine does not yet compute '
            '(see Sheet 14) — consult a local estate attorney for actual exposure.'
        )
    else:
        _residency_label = f'{_resident_state} Residency' if _resident_state else 'State Residency'
        _residency_note = (
            f'{_resident_state} does not levy a state estate tax.' if _resident_state
            else 'Residence state not set.'
        )

    content = [
        ('WITHDRAWAL SEQUENCE STRATEGY', [
            ('Phase 1: Pre-SS / Pre-RMD',
             'Draw from: RMDs (mandatory), Trust headroom above liquidity buffer, '
             'Roth (tax-free). Defer IRA withdrawals. Execute Roth conversions only under the selected strategy and configured guardrails.'),
            ('Phase 2: Post-SS / Pre-RMD',
             'Social Security begins. Reduce taxable draws. Continue Roth conversions through the configured window.'),
            (f'Phase 3: RMD Era ({_member_qcd_facts(c)[2] or "RMD start"}+)',
             'RMDs from IRAs drive income. Supplement with SS, annuities, Trust. '
             'Consider QCDs for charitable giving to reduce AGI — QCDs are modeled by the '
             'projection when configured (Cashflow / Charitable Giving), reducing AGI, IRMAA '
             'tier, SS taxability and NIIT accordingly.'),
        ]),
        ('INVESTMENT POLICY STATEMENT', [
            ('Return Objective', f'{c["ret"]:.1%} nominal; ~{c["ret"]-c["inf"]:.1%} real'),
            ('Risk Tolerance', 'Moderate-aggressive; long horizon and annuity income reduce sequence risk'),
            ('Asset Allocation Target',
             '35% US Large | 10% US Small | 25% Intl Dev | 5% Intl Emg | 10% Commodities | 10% Cash | 5% Other'),
            ('Rebalancing', 'Annual review; rebalance when any bucket drifts >±5 percentage points'),
            ('Asset Location', 'Bonds/REIT/Commodities → IRA; High-growth small-cap → Roth; '
             'Tax-efficient equity → Trust'),
        ]),
        ('KEY RISKS & MITIGATIONS', [
            ('Longevity Risk', 'Modeled to age 92/95; annuities provide floor income for life'),
            ('Sequence-of-Returns', 'configurable reserve requirement can retain selected years of expenses; default is 0'),
            ('Long-Term Care', 'LTC stress test on Sheet 17; no LTC policy in force — consider hybrid life/LTC'),
            ('Premature Death', 'Survivor analysis on Sheet 18; joint annuities continue at 100% J&S'),
            ('Inflation Regime', 'Base case 2.5%; stress test at 4.5% on Sheet 16'),
            (_residency_label, _residency_note),
            ('Concentrated/Illiquid Holdings',
             'Startup equity $66K at 2%/yr — illiquid; annuity death benefits decline to $0 by 2042'),
        ]),
    ]

    r = 3
    for section_hdr, items in content:
        write_hdr(ws, r, 1, section_hdr, NAVY, WHITE, span=6); r+=1
        for label, detail in items:
            write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
            write_cell(ws, r, 2, detail)
            ws.merge_cells(start_row=r,start_column=2,end_row=r,end_column=6)
            r += 1
        r += 1

    ws.column_dimensions['A'].width = 32
    ws.column_dimensions['B'].width = 80


    # S-Corp vs LLC comparison section
    r += 1
    section_title(ws, r, f'S-CORPORATION vs. LLC — ENTITY COMPARISON FOR {str(member_nick(c, "member_1")).upper()}', bg='2E75B6', span=8); r += 1

    # Current entity detection
    entity = c.get('entity','s_corp')
    salary = c.get('scorp_salary', 80000)
    gross  = c.get('earned', 290000)
    net_se = gross - c.get('biz_exp',0) - c.get('home_off',0)
    dist   = max(0, net_se - salary)   # S-Corp distribution (not subject to SE tax)
    se_tax_savings = dist * 0.153      # approx SE/payroll tax avoided on distribution

    _il_pprt_rate = float(c.get('scorp_state_rate', 0.0) or 0.0)
    _il_pprt_modeled = _resident_state.strip().lower() == 'illinois' and _il_pprt_rate > 0
    _entity_tax_cell = (
        f'Modeled: {_il_pprt_rate:.1%} replacement tax on net income after salary, employer payroll tax and a $1,000 exemption; '
        + (f'the pass-through-entity (PTE) tax election is ON at {float(c.get("pte_rate", 0.0495) or 0.0):.2%} from {_pte_first_year(c)}, with the Illinois credit; there is no election for 2026' if c.get('pte_election')
           else 'the pass-through-entity (PTE) tax election is off (no election was made for 2026)')
        if _il_pprt_modeled else 'Not modeled in the projection')

    comparison_rows = [
        ('Category',                   'S-Corporation (CURRENT)',                  'Sole-Prop / Single-Member LLC'),
        ('SE / Payroll Tax Base',       f'Salary only (${salary:,.0f}/yr)',         f'Full net income (~${net_se:,.0f}/yr)'),
        ('SE Tax Savings vs SMLLC',     f'~${se_tax_savings:,.0f}/yr',              'Baseline (max SE tax)'),
        ('QBI Deduction',               '20% of distribution less SEHI, limited by income, W-2 wages and taxable income',    '20% of net income (simpler)'),
        ('Reasonable Compensation',     f'Required (${salary:,.0f} set in CSV)',     'Not applicable'),
        ('Administrative Cost',         '$1,500–$3,000/yr (payroll, returns)',       '$200–$500/yr (simpler)'),
        (f'{_resident_state or "State"} entity-level tax',  _entity_tax_cell,                           'None'),
        ('SEHI Deduction',              'Added to W-2 box 1; deducted via Sch 1',   'Deducted directly on Sch 1'),
        ('Retirement Contributions',    'Up to $70K total (employer + employee)',    'Same cap'),
        ('Audit Risk',                  'Moderate (reasonable salary scrutiny)',     'Higher SE income triggers'),
        ('Recommended at this income',  '★ YES — net savings ~${:,.0f}/yr'.format(max(0, se_tax_savings - 2500)),
                                        'Not recommended above $100K net income'),
    ]

    write_hdr(ws, r, 1, 'Category',               DGRAY, WHITE, span=3)
    write_hdr(ws, r, 4, 'S-Corporation (Current)', BLUE,  WHITE, span=3)
    write_hdr(ws, r, 7, 'LLC / Sole-Prop',         ORANGE,WHITE, span=2); r += 1

    for row_data in comparison_rows:
        cat, scorp, llc = row_data
        if cat == 'Category':
            continue
        is_rec = '★' in scorp or '★' in llc
        bg = 'E2EFDA' if is_rec else (LGRAY if comparison_rows.index(row_data) % 2 == 1 else None)
        write_cell(ws, r, 1, cat,   bold=True, bg=bg or LGRAY)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        write_cell(ws, r, 4, scorp, bg='E2EFDA' if '★' in scorp else bg)
        ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
        write_cell(ws, r, 7, llc,   bg='FCE4D6' if '★' in scorp else bg)
        ws.merge_cells(start_row=r, start_column=7, end_row=r, end_column=8)
        r += 1

    r += 1
    note = (f'At ${gross:,.0f} gross income with ${salary:,.0f} reasonable salary, '
            f'the S-Corp saves approximately ${se_tax_savings:,.0f} in payroll taxes '
            f'less ~$2,500 in administrative overhead = net ${max(0,se_tax_savings-2500):,.0f}/yr benefit. '
            'The QBI deduction applies the income-threshold phase-in, the W-2 wage limit, the taxable-income cap and the 2026 minimum deduction; the specified-service status and qualified property are the Plan Data inputs (default: not a specified service business, no property). '
            + (f'The Illinois replacement tax ({_il_pprt_rate:.1%}) is deducted from the distribution in the projection; the pass-through-entity tax election is ' + (f'on from {_pte_first_year(c)}, with the Illinois credit (the election is made at the start of the year and was not made for 2026). ' if c.get('pte_election') else 'off (turn it on in Plan Data, Cashflow, S-Corp; it cannot start before 2027). ')
               if _il_pprt_modeled else
               f'{_resident_state or "The configured state"} entity-level taxes on S-corp income are not modeled in the projection; enter any such tax as a business expense. ') +
            'Annuity PV/reserve figures elsewhere in the workbook are calibration-dependent and should be refreshed against current carrier illustrations before sale/replacement decisions.')
    write_cell(ws, r, 1, note, bg='F4F5F7', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
    r += 2

    # ── Withdrawal-Sequencing Strategy Comparison (system review 5.2) ──────
    # A deliberately separate, lower-fidelity comparison tool -- see
    # src/withdrawal_strategy_comparison.py's own module docstring for why
    # this is not the same precision as the plan's real engine numbers
    # elsewhere in this workbook.
    from ..withdrawal_strategy_comparison import compare_withdrawal_strategies
    write_hdr(ws, r, 1, 'Withdrawal-Sequencing Strategy Comparison (Approximate)', NAVY, WHITE, span=8); r += 1
    write_cell(ws, r, 1,
               'Compares this plan\'s actual account-draw order against alternative sequencing philosophies. '
               'Uses a simplified flat-rate tax model (not this workbook\'s full progressive/IRMAA-aware tax '
               'engine), so treat differences as directional, not exact -- the point is which order costs more, '
               'not the precise dollar figures. See Sheet 5/6/7 for the plan\'s exact numbers.',
               align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
    r += 2
    try:
        comparison = compare_withdrawal_strategies(c, rows)
    except Exception:
        comparison = []
    if comparison:
        write_hdr(ws, r, 1, 'Strategy', DGRAY, WHITE, span=3)
        write_hdr(ws, r, 4, 'Approx. Lifetime Tax', DGRAY, WHITE, span=2)
        write_hdr(ws, r, 6, 'Approx. Terminal Portfolio', DGRAY, WHITE, span=2)
        write_hdr(ws, r, 8, 'Years Short', DGRAY, WHITE); r += 1
        best_tax = min(s['lifetime_tax_approx'] for s in comparison)
        for s in comparison:
            is_best = abs(s['lifetime_tax_approx'] - best_tax) < 1.0
            bg = 'E2EFDA' if is_best else None
            write_cell(ws, r, 1, s['label'], bold=is_best, bg=bg)
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
            write_cell(ws, r, 4, s['lifetime_tax_approx'], fmt=FMT_DOLLAR, bold=is_best, bg=bg, align='right')
            ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=5)
            write_cell(ws, r, 6, s['terminal_total_nw_approx'], fmt=FMT_DOLLAR, bold=is_best, bg=bg, align='right')
            ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=7)
            write_cell(ws, r, 8, s['years_with_shortfall'], bold=is_best, bg=bg, align='right')
            r += 1
            write_cell(ws, r, 1, s['description'], align='left')
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
            r += 1
        r += 1
    else:
        write_cell(ws, r, 1, 'Withdrawal-sequencing comparison not available for this plan.', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        r += 2

    qc('9. Retirement Strategy', 'Withdrawal cascade and key risks documented', True, '')


def ss_breakeven_age(monthly_early, age_early, monthly_late, age_late):
    """Nominal cumulative-dollar breakeven age between claiming at
    ``age_early`` (getting ``monthly_early``/mo) and claiming later at
    ``age_late`` (getting the higher ``monthly_late``/mo) -- the age at
    which the later choice's bigger checks have caught up to the head
    start the earlier choice banked. No COLA, tax, or investment-return
    adjustment: the standard, simplified reference figure (item 3.7, F11
    Option 2), not a projection.

    Returns ``None`` when ``monthly_late`` is not actually higher (no
    crossing point exists -- delaying never pays off).
    """
    if monthly_late <= monthly_early:
        return None
    head_start = monthly_early * 12 * (age_late - age_early)
    monthly_delta = monthly_late - monthly_early
    return age_late + (head_start / monthly_delta) / 12


def ss_breakeven_row(person_label, benefit_table, age_early, age_late):
    """One breakeven comparison row for build_sheet_social_security's breakeven table, or
    None if either age is missing from ``benefit_table`` (SSA-quoted
    monthly benefit at that age was never entered).
    """
    m_early = benefit_table.get(age_early)
    m_late = benefit_table.get(age_late)
    if not m_early or not m_late:
        return None
    breakeven = ss_breakeven_age(m_early, age_early, m_late, age_late)
    return (
        person_label, age_early, m_early, age_late, m_late,
        f'{breakeven:.1f}' if breakeven is not None else 'Never (later age is not higher)',
    )


def build_sheet_social_security(ws, c, rows):
    """Social Security Timing — full spouse-pair projection sweep."""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'SOCIAL SECURITY CLAIMING STRATEGY', 10)

    # The remaining pair-evaluation machinery (monte_carlo, run_scenario,
    # _roth_discount_rate, LCV_FEASIBILITY_GATE_THRESHOLD, the after-tax
    # terminal estimator) moved with the pair evaluator into
    # sheets_strategy_pair_worker.py; only the two names this function still
    # calls directly are imported here.
    from ..planning_engines import (
        LCV_FEASIBILITY_GATE_THRESHOLD,
        _mc_survivor_bucket_flows,
        compute_baseline_lcv_and_eltr,
        mc_engine_is_exact,
    )

    # P3 (system review 2026-07-21): $1 of guaranteed income during the fixed
    # widow(er) period is treated as worth $1 of after-tax terminal wealth by
    # default -- deliberately not a large multiplier, since terminal wealth
    # should still dominate the ranking; this only needs to be big enough to
    # tip close calls toward the spouse-pair that protects the survivor.
    # Not `c.get(...) or 1.0`: 0.0 is a legitimate, meaningful override (used
    # by tests to isolate the unweighted score) and `or` would silently
    # coerce it back to 1.0 since 0.0 is falsy.
    _ss_survivor_weight_raw = c.get('ss_survivor_weight', 1.0)
    SS_SURVIVOR_WEIGHT = float(_ss_survivor_weight_raw if _ss_survivor_weight_raw is not None else 1.0)

    # Reduced-cost Monte Carlo settings for the sweep only: fewer paths and a
    # single-sim sensitivity grid (the grid always runs, so this is the
    # cheapest way to neutralize its cost) keep 81 MC runs fast. A single
    # fixed seed is reused for every pair so all pairs see the same simulated
    # market/mortality paths - differences in success rate/percentile are
    # then attributable to the claim-age choice, not random noise.
    SWEEP_MC_SIMS = 200
    SWEEP_MC_SEED = 4242

    base_rows = list(rows or [])
    # Perf fix (optimization refactor Phase 1 items 4-6): this sweep calls
    # monte_carlo() below for every pair it scores -- up to 81 times for a
    # full 9x9 claim-age grid, though item 2.3's coarse-then-refine gating
    # (below) now typically scores well under that -- and each call would
    # otherwise independently rebuild the survivor-economics bucket
    # trajectories (2 * n_years project() calls apiece) -- thousands of
    # extra project() calls in one workbook build, which measurably caused
    # subprocess timeouts in tests/test_all_modules_off_build_functional.py
    # on CI. Claim age changes the SS BENEFIT AMOUNT, not the household's
    # death-timing/mortality profile that drives which bucket a path falls
    # into, so building the buckets once from the base (pre-sweep) config
    # and reusing them across every claim-age pair is a safe, intentional
    # approximation -- consistent with this sweep's own existing approach of
    # reusing one fixed seed/path set across every pair scored so differences
    # are attributable to claim age, not simulation noise.
    _survivor_buckets_for_sweep = (
        _mc_survivor_bucket_flows(c, base_rows)
        if bool(c.get('mc_vectorized_survivor_economics', True)) else None
    )
    base_terminal = float(base_rows[-1].get('total_nw', 0.0) or 0.0) if base_rows else 0.0
    base_tax = sum(float(r.get('total_tax', 0.0) or 0.0) for r in base_rows)
    base_ss = sum(float(r.get('h_ss', 0.0) or 0.0) + float(r.get('w_ss', 0.0) or 0.0) for r in base_rows)
    # #293: LCV/NPV-of-future-taxes deltas need a base-plan (current claim
    # ages) figure to compare each swept pair against, same as
    # base_terminal/base_tax above.
    _base_metrics = compute_baseline_lcv_and_eltr(c, base_rows)
    base_lcv = float(_base_metrics.get('lcv', 0.0) or 0.0)
    h_current = int(c.get('h_ss_claim_age', c.get('ss_claim_age', 70)) or 70)
    w_current = int(c.get('w_ss_claim_age', c.get('ss_claim_age', 70)) or 70)

    _sweep_settings = {
        'SWEEP_MC_SIMS': SWEEP_MC_SIMS,
        'SWEEP_MC_SEED': SWEEP_MC_SEED,
        'SS_SURVIVOR_WEIGHT': SS_SURVIVOR_WEIGHT,
        'base_terminal': base_terminal,
        'base_tax': base_tax,
        'base_ss': base_ss,
        'base_lcv': base_lcv,
        'survivor_buckets': _survivor_buckets_for_sweep,
    }

    def _safe_project_pair(h_age, w_age, h_mort_age=None, w_mort_age=None, skip_mc=False):
        # Thin adapter over the module-level (picklable) worker so the serial
        # and the process-pool paths share one implementation. The pair logic
        # itself -- including every comment documenting its root-caused
        # historical bugs -- now lives in sheets_strategy_pair_worker.py.
        return evaluate_claim_age_pair(c, {
            'h_age': h_age, 'w_age': w_age,
            'h_mort_age': h_mort_age, 'w_mort_age': w_mort_age,
            'skip_mc': skip_mc,
        }, _sweep_settings)

    # #230: never sweep a claim age the person has already passed -- ages
    # before "today" in the plan can't actually be claimed anymore. Floor is
    # clamped to 70 too so a person already past 70 still gets the single
    # valid age-70 row instead of an empty range.
    plan_start_yr = int(c.get('plan_start', 2026) or 2026)
    h_cur_age = plan_start_yr - int(c.get('h_dob_yr', plan_start_yr - 62) or plan_start_yr - 62)
    w_cur_age = plan_start_yr - int(c.get('w_dob_yr', plan_start_yr - 62) or plan_start_yr - 62)
    h_floor = max(62, min(70, h_cur_age))
    w_floor = max(62, min(70, w_cur_age))

    # Item 2.3 (A4) gating: coarse-then-refine instead of an exhaustive
    # 62-70 x 62-70 grid (up to 81 pairs, each a full project() plus a
    # 200-sim monte_carlo()). Score every-other-age first (5x5=25 pairs at
    # a typical 62-70 range, always including 70 itself as an endpoint),
    # locate its best pair, then exhaustively re-score the FULL individual-
    # age neighborhood around that coarse best (up to another 25 pairs,
    # deduplicated against the coarse pass) rather than just its immediate
    # coarse-grid neighbors -- the review's own caveat on this option is
    # that a coarse pass can miss a non-convex optimum, and a full local
    # refinement (not a handful of offset checks) is what keeps that risk
    # low while still cutting typical total evaluations by roughly half.
    # Empirically verified to select the SAME recommended pair as the prior
    # exhaustive 81-pair sweep on the frozen household (see this file's own
    # test coverage and the item's commit message for the comparison).
    _COARSE_STEP = 2
    _evaluated: dict[tuple, dict] = {}

    def _evaluate_pair(spec: dict) -> dict:
        key = (spec['h_age'], spec['w_age'])
        if key not in _evaluated:
            _evaluated[key] = _safe_project_pair(spec['h_age'], spec['w_age'])
        return _evaluated[key]

    # Worker-isolation invariant (read this before changing anything the
    # sweep imports): pool workers are SPAWNED, so each re-imports the
    # whole module stack from scratch in a fresh interpreter. That is only
    # safe because (a) nothing in the projection stack a worker calls
    # imports market_data / live pricing -- if it ever does, each worker
    # would fetch its own quotes and Sheet 10 could silently score against
    # different prices than the rest of the workbook -- and (b)
    # TAX_REFERENCE_YEAR is read from os.environ at import time, which a
    # spawned child inherits from this process, so every worker resolves
    # the same tax year. If either fact ever changes, this sweep must pass
    # the value explicitly through _sweep_settings instead of relying on
    # the worker's fresh re-import reproducing it.
    def _evaluate_pairs(specs: list[dict]) -> list[dict]:
        """Score claim-age pairs in parallel, filling the _evaluated cache.

        Results are collected BY INDEX, not by completion order: the sweep's
        rank_score normalization and tie-breaking both depend on a stable
        candidate order. Falls back to serial evaluation if a pool cannot be
        created (restricted/frozen environments, single-core hosts) -- a slow
        sheet is always better than a failed build.
        """
        pending = [s for s in specs if (s['h_age'], s['w_age']) not in _evaluated]
        if len(pending) > 1:
            pool = None
            try:
                from concurrent.futures import ProcessPoolExecutor
                workers = min(len(pending), _pool_size_cap())
                # Strip derived outputs and per-run memos before the config is
                # pickled once per submit; see _WORKER_STRIPPED_CONFIG_KEYS.
                _worker_config = {
                    k: v for k, v in c.items()
                    if k not in _WORKER_STRIPPED_CONFIG_KEYS
                }
                pool = ProcessPoolExecutor(max_workers=workers)
                futures = [
                    pool.submit(evaluate_claim_age_pair, _worker_config, s, _sweep_settings)
                    for s in pending
                ]
                for s, fut in zip(pending, futures):
                    # concurrent.futures.TimeoutError IS a subclass of
                    # Exception (it is builtins.TimeoutError -> OSError ->
                    # Exception on 3.11+, and a plain Exception subclass
                    # before that), so a timed-out pair lands in the handler
                    # below and is re-scored serially like any other pool
                    # failure -- verified on this interpreter, not assumed.
                    _evaluated[(s['h_age'], s['w_age'])] = fut.result(
                        timeout=_PAIR_RESULT_TIMEOUT_S,
                    )
            except Exception as _pool_exc:
                # Print the exception TYPE as well as its message: this
                # handler wraps pool creation, submission AND every
                # fut.result(), so a genuine per-pair engine bug would
                # otherwise be mislabelled as "pool unavailable". The serial
                # re-run below is still the right fallback either way -- a
                # real bug re-raises loudly there.
                print(
                    f'  Sheet 10: parallel sweep unavailable '
                    f'({type(_pool_exc).__name__}: {_pool_exc}); scoring serially.'
                )
                if pool is not None:
                    # Don't leave a hung/queued pool running behind the serial
                    # re-run. cancel_futures only drops work that has not
                    # started (CPython cannot kill a worker already mid-call),
                    # but it stops new work being handed out, and wait=False
                    # lets the serial fallback start immediately.
                    pool.shutdown(wait=False, cancel_futures=True)
                    pool = None
                for s in pending:
                    _evaluated[(s['h_age'], s['w_age'])] = _safe_project_pair(
                        s['h_age'], s['w_age'],
                        h_mort_age=s.get('h_mort_age'),
                        w_mort_age=s.get('w_mort_age'),
                        skip_mc=s.get('skip_mc', False),
                    )
            finally:
                if pool is not None:
                    pool.shutdown(wait=True)
        else:
            for s in pending:
                _evaluated[(s['h_age'], s['w_age'])] = _safe_project_pair(
                    s['h_age'], s['w_age'],
                    h_mort_age=s.get('h_mort_age'),
                    w_mort_age=s.get('w_mort_age'),
                    skip_mc=s.get('skip_mc', False),
                )
        return [_evaluated[(s['h_age'], s['w_age'])] for s in specs]

    def _exact_pair_feasibility(pair: dict) -> float:
        exact = evaluate_claim_age_pair(c, {'h_age': pair['h_age'], 'w_age': pair['w_age']},
                                        {**_sweep_settings, 'exact_mc': True})
        pair['exact_mc_success_rate'] = exact.get('mc_success_rate')
        return float(exact.get('feasibility_probability', 0.0) or 0.0)

    _coarse_h = sorted(set(range(h_floor, 71, _COARSE_STEP)) | {70})
    _coarse_w = sorted(set(range(w_floor, 71, _COARSE_STEP)) | {70})
    _coarse_pairs = [{'h_age': h, 'w_age': w} for h in _coarse_h for w in _coarse_w]
    _evaluate_pairs(_coarse_pairs)
    _coarse_sweep = strategy_sweep.run_sweep(
        _coarse_pairs, _evaluate_pair, sort_key=lambda d: d['objective_value'],
    )
    _coarse_best = _coarse_sweep.best if _coarse_sweep.candidates else {'h_age': h_floor, 'w_age': w_floor}

    _refine_h = range(max(h_floor, _coarse_best['h_age'] - _COARSE_STEP), min(70, _coarse_best['h_age'] + _COARSE_STEP) + 1)
    _refine_w = range(max(w_floor, _coarse_best['w_age'] - _COARSE_STEP), min(70, _coarse_best['w_age'] + _COARSE_STEP) + 1)
    _seen_pairs = {(p['h_age'], p['w_age']) for p in _coarse_pairs}
    _refine_pairs = [
        {'h_age': h, 'w_age': w}
        for h in _refine_h for w in _refine_w
        if (h, w) not in _seen_pairs
    ]

    _evaluate_pairs(_refine_pairs)
    _sweep = strategy_sweep.run_sweep(
        _coarse_pairs + _refine_pairs,
        _evaluate_pair,
        sort_key=lambda d: d['objective_value'],
        fallback_best={'h_age': h_current, 'w_age': w_current, 'objective_value': 0.0, 'rank_score': 0},
        # R1214 W0-03 option A (W4-07): the search ran on the fast engine; re-check the pick on the exact engine.
        exact_recheck=None if mc_engine_is_exact(c) else _exact_pair_feasibility,
        exact_threshold=LCV_FEASIBILITY_GATE_THRESHOLD,
    )
    scenarios = _sweep.candidates
    # #200: normalize the raw dollar-scale objective into a 0-100 integer
    # rank score, matching the "Score (0-100) ranks relative to this set"
    # convention already used by the Roth-conversion candidate table below.
    # Must run on the full (pre-gate) sorted set, same as before extraction.
    _obj_vals = [d['objective_value'] for d in scenarios]
    _obj_lo, _obj_hi = (min(_obj_vals), max(_obj_vals)) if _obj_vals else (0.0, 0.0)
    _obj_span = _obj_hi - _obj_lo
    for d in scenarios:
        d['rank_score'] = int(round(100 * (d['objective_value'] - _obj_lo) / _obj_span)) if _obj_span else 100
    # Optimization-refactor Phase 4 (Option C, full sign-off): a pair that
    # fails the feasibility gate is hard-excluded from the RECOMMENDATION
    # regardless of its LCV score, though it still appears (ranked) in the
    # full disclosure table above. If every pair fails the gate, fall back
    # to ranking the full set so a recommendation is still produced.
    _all_scenarios_infeasible = _sweep.all_infeasible
    best = _sweep.best
    current = next((x for x in scenarios if x['h_age'] == h_current and x['w_age'] == w_current), None)

    # Item 3.8 (F11, Option 1 "restricted to the winner's neighbourhood"):
    # the sweep above scores every pair against ONE fixed mortality
    # assumption (h_mort_age/w_mort_age) -- but longevity is the dominant
    # driver of claiming decisions and, held fixed, cannot differentiate
    # the pairs at all. Re-score the top 3 ranked pairs (not the whole
    # grid -- "restricted to the neighbourhood" is what keeps this cheap)
    # at two additional longevity assumptions bracketing the configured
    # one, to show whether the recommendation is robust to how long the
    # household actually lives. Deliberately informational only -- like
    # item 3.7's breakeven table, this does NOT change `best` above; the
    # primary recommendation stays the single configured-longevity sweep
    # the rest of this sheet already explains.
    LONGEVITY_SENSITIVITY_YEARS = int(c.get('ss_longevity_sensitivity_years', 5) or 5)
    _h_mort_base = int(c.get('h_mort_age', 90) or 90)
    _w_mort_base = int(c.get('w_mort_age', 92) or 92)
    _longevity_variants = [
        ('Shorter lifespan', -LONGEVITY_SENSITIVITY_YEARS),
        ('Configured lifespan', 0),
        ('Longer lifespan', LONGEVITY_SENSITIVITY_YEARS),
    ]
    _top_pairs = scenarios[:3]
    longevity_rows = []  # (variant_label, [(h_age, w_age, objective_value, is_best_under_this_variant), ...])
    for variant_label, delta in _longevity_variants:
        variant_scores = []
        for pair in _top_pairs:
            if delta == 0:
                variant_scores.append((pair['h_age'], pair['w_age'], pair['objective_value']))
            else:
                h_variant_age = max(1, _h_mort_base + delta)
                w_variant_age = max(1, _w_mort_base + delta)
                variant_metrics = _safe_project_pair(
                    pair['h_age'], pair['w_age'],
                    h_mort_age=h_variant_age, w_mort_age=w_variant_age,
                    skip_mc=True,
                )
                variant_scores.append((pair['h_age'], pair['w_age'], variant_metrics['objective_value']))
        best_under_variant = max(variant_scores, key=lambda x: x[2]) if variant_scores else None
        longevity_rows.append((
            variant_label, delta,
            [(h, w, obj, (h, w) == (best_under_variant[0], best_under_variant[1]) if best_under_variant else False)
             for h, w, obj in variant_scores],
        ))
    longevity_pair_is_stable = len({
        next((h, w) for h, w, _obj, is_best in row_pairs if is_best)
        for _label, _delta, row_pairs in longevity_rows
        if any(is_best for _h, _w, _obj, is_best in row_pairs)
    }) <= 1

    r = 3
    write_hdr(ws, r, 1, 'Recommended spouse-pair claim ages from a coarse-then-refine projection sweep', NAVY, WHITE, span=12); r += 1
    _s1 = str(c.get('h_nick') or c.get('h_name') or 'Member 1')
    _s2 = str(c.get('w_nick') or c.get('w_name') or 'Member 2')
    summary = [
        (f'Recommended {_s1} Claim Age', best['h_age'], f'Highest score (LCV -- PV of lifetime spending plus PV of after-tax terminal transfer -- plus survivor-period SS income) among claim-age pairs meeting the essential-funding feasibility gate, from a {len(scenarios)}-pair coarse-then-refine sweep of the {h_floor}–70 × {w_floor}–70 grid (each spouse’s own current age through 70 -- ages already passed are never considered).'),
        (f'Recommended {_s2} Claim Age', best['w_age'], 'Projection uses the same tax, IRMAA, withdrawal, ACA, survivor, and estate machinery as the base plan.'),
        ('Current Configured Claim Ages', f"{_s1} {h_current} / {_s2} {w_current}", 'Current row shown below for comparison.'),
        ('Best vs Current LCV', (best['lcv'] - (current or best)['lcv']) if current else 0.0, 'Positive means the sweep’s selected pair improves Expected After-Tax Lifetime Consumption-and-Transfer Value versus current config.'),
        ('Best vs Current NPV of Future Taxes', (best['npv_future_taxes'] - (current or best)['npv_future_taxes']) if current else 0.0, 'Negative means a lower present-value tax burden versus current config.'),
    ]
    _exact = _sweep.exact_recheck
    if _exact.get('ran'):
        _exact_rate = best.get('exact_mc_success_rate')
        summary.append((
            'Exact-Engine Check',
            'Met' if _exact.get('gate_met') else 'Not met',
            (f"The sweep scored pairs on the fast Monte Carlo engine, then re-ran the top {_exact['checked']} "
             'feasible pair(s) on the exact engine. '
             + (f'The recommended pair funds the plan as asked in {_exact_rate:.0%} of exact-engine scenarios. '
                if isinstance(_exact_rate, (int, float)) else '')
             + ('' if _exact.get('gate_met') else
                'No re-checked pair reached the essential-spending feasibility floor on the exact engine; '
                'the fast-engine pick is shown.')),
        ))
    if _all_scenarios_infeasible:
        summary.append((
            'Feasibility Gate', 'Not met by any pair',
            'No claim-age pair in this sweep reached the essential-spending funding probability floor -- the recommendation above is the best-scoring pair anyway (feasibility could not gate the choice).',
        ))
    for label, value, note in summary:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, value, fmt=FMT_DOLLAR if isinstance(value, (int, float)) and 'Age' not in label else None)
        write_cell(ws, r, 3, note)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=12)
        r += 1

    r += 2
    write_hdr(ws, r, 1, 'Longevity sensitivity of the top-ranked pairs', NAVY, WHITE, span=12); r += 1
    write_cell(
        ws, r, 1,
        f'The recommendation above is scored against one fixed lifespan assumption ({_s1} to {_h_mort_base}, {_s2} to {_w_mort_base}) -- '
        'this re-scores only the top 3 ranked pairs (not the whole grid) at a shorter and a longer lifespan, '
        f'{LONGEVITY_SENSITIVITY_YEARS} years each direction, to show whether the recommendation still wins if the household lives a '
        'meaningfully shorter or longer life than assumed. This is informational and does not change the recommendation above.',
        align='left',
    )
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=12)
    ws.row_dimensions[r].height = 30
    r += 1
    write_cell(
        ws, r, 1,
        ('The same pair scores best under all three lifespan assumptions -- the recommendation is robust to longevity uncertainty.'
         if longevity_pair_is_stable else
         'A DIFFERENT pair scores best under at least one alternate lifespan assumption -- see the table below before treating the '
         'recommendation as robust to how long the household actually lives.'),
        bold=True, bg=('E2EFDA' if longevity_pair_is_stable else 'FFF3CD'),
    )
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=12)
    r += 1
    hdrs = ['Lifespan assumption'] + [f'{_s1} {p["h_age"]} / {_s2} {p["w_age"]}' for p in _top_pairs]
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    for variant_label, delta, row_pairs in longevity_rows:
        write_cell(ws, r, 1, f'{variant_label} ({_h_mort_base + delta}/{_w_mort_base + delta})' if delta else f'{variant_label} ({_h_mort_base}/{_w_mort_base})')
        for i, (_h, _w, obj, is_best) in enumerate(row_pairs, 2):
            write_cell(ws, r, i, obj, fmt=FMT_DOLLAR, bold=is_best, bg='E2EFDA' if is_best else None)
        r += 1

    r += 1
    write_hdr(ws, r, 1, 'Top 10 claiming pairs — coarse-then-refine projection ranking', NAVY, WHITE, span=14); r += 1
    write_cell(ws, r, 1, f'Score (0-100) ranks these {len(scenarios)} claim-age pairs relative to each other (100 = best in this set). This is a coarse-then-refine sweep of the {h_floor}-70 x {w_floor}-70 grid (each spouse\'s own current age through 70 -- an already-passed claim age is never swept), not every one of its up to 81 pairs -- an every-other-age coarse pass locates the strongest region, then every individual age around that region is scored. Objective Value is a present-value scoring unit (PV of lifetime spending plus PV of after-tax terminal transfer, plus survivor-period SS income) the ranking is computed from -- deliberately a different convention than the displayed LCV column (nominal lifetime spending plus Post-Tax Inheritance, the plan\'s headline figure), so Objective Value is not directly comparable to LCV dollar-for-dollar. The Recommended row above is chosen only from pairs whose modeled essential-spending funding probability clears a feasibility floor; other pairs still appear here, ranked, for comparison. Lifetime SS is a raw, undiscounted total across the whole plan horizon: it can be HIGHER for an earlier claim age even though delaying grows the monthly check, because delaying trades away entire years of checks for a larger one later (a breakeven-age effect, not a return comparison) -- Score already accounts for this by weighting survivor-period SS income instead of raw lifetime SS.', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
    ws.row_dimensions[r].height = 40
    r += 1
    hdrs = ['Rank', f'{_s1} Claim', f'{_s2} Claim', 'Score (0-100)', 'Objective Value', 'After-Tax Terminal NW', 'Survivor-Period SS Income', 'Lifetime Consumption-and-Transfer Value (LCV)', 'Δ Lifetime Value (LCV)', 'Lifetime SS', 'NPV of Future Taxes', 'IRMAA', 'Survivor Years', 'Worst-Case Ending Wealth (5th %ile)']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    for rank, sc in enumerate(scenarios[:10], 1):
        vals = [rank, sc['h_age'], sc['w_age'], sc['rank_score'], sc['objective_value'], sc['after_tax_terminal_nw'], sc['survivor_period_ss_income'], sc['lcv'], sc['delta_lcv'], sc['lifetime_ss'], sc['npv_future_taxes'], sc['irmaa'], sc['survivor_years'], sc.get('mc_p5_terminal_nw')]
        bg = 'E2EFDA' if rank == 1 else ('F4F5F7' if sc is current else None)
        for i, val in enumerate(vals, 1):
            fmt = FMT_DOLLAR if i >= 5 and i != 13 else None
            write_cell(ws, r, i, val, fmt=fmt, bg=bg)
        r += 1

    # Item 3.7 (F11, Option 2): a cumulative breakeven presentation.
    # Deliberately NOT derived from the projection sweep above -- each
    # SSA-quoted monthly benefit (h_ss_benefit_table/w_ss_benefit_table,
    # already parsed from Plan Data's Social Security ss_benefit_age_62..70
    # rows) is a real government figure that needs no engine run to compare,
    # so this is genuinely free rather than "nearly free". It is nominal
    # (no COLA, tax, or investment-return adjustment) -- the standard,
    # simplified breakeven framing advisors and clients already expect, and
    # explicitly NOT what the recommendation above is based on (that
    # recommendation weighs after-tax terminal wealth, survivor-period
    # income, and feasibility -- see this sheet's own closing note).
    breakeven_rows = []
    for label, table in ((_s1, c.get('h_ss_benefit_table') or {}), (_s2, c.get('w_ss_benefit_table') or {})):
        row = ss_breakeven_row(f'{label}: claim at 62 vs. delay to 70', table, 62, 70)
        if row:
            breakeven_rows.append(row)
    # Direction-neutral labels: the recommended age can be earlier OR later
    # than the currently configured age (e.g. the sweep may recommend
    # claiming sooner), so "current vs. recommended" must not be phrased as
    # if recommended were always a delay -- state both ages plainly and let
    # the Earlier/Later age columns (already reordered by ss_breakeven_row)
    # carry the actual direction.
    if h_current != best['h_age']:
        row = ss_breakeven_row(f'{_s1}: current configured age {h_current} vs. recommended age {best["h_age"]}', c.get('h_ss_benefit_table') or {}, min(h_current, best['h_age']), max(h_current, best['h_age']))
        if row:
            breakeven_rows.append(row)
    if w_current != best['w_age']:
        row = ss_breakeven_row(f'{_s2}: current configured age {w_current} vs. recommended age {best["w_age"]}', c.get('w_ss_benefit_table') or {}, min(w_current, best['w_age']), max(w_current, best['w_age']))
        if row:
            breakeven_rows.append(row)

    if breakeven_rows:
        r += 2
        write_hdr(ws, r, 1, 'Cumulative claiming breakeven (nominal, SSA-quoted benefit amounts)', NAVY, WHITE, span=14); r += 1
        write_cell(
            ws, r, 1,
            'The age at which delaying claiming has paid for itself in raw cumulative dollars -- claiming earlier gets more, smaller checks; '
            'claiming later gets fewer, larger checks, so the later choice starts behind and eventually catches up. Uses each person\'s own '
            'SSA-quoted monthly benefit at each age exactly as entered, with no COLA, tax, or investment-return adjustment -- a simplified, '
            'standard reference figure, not the basis for the recommendation above.',
            align='left',
        )
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
        ws.row_dimensions[r].height = 30
        r += 1
        hdrs = ['Comparison', 'Earlier age', 'Monthly at earlier age', 'Later age', 'Monthly at later age', 'Breakeven age']
        for i, h in enumerate(hdrs, 1):
            write_hdr(ws, r, i, h, DGRAY, WHITE)
        r += 1
        for label, age_early, m_early, age_late, m_late, breakeven in breakeven_rows:
            write_cell(ws, r, 1, label)
            write_cell(ws, r, 2, age_early)
            write_cell(ws, r, 3, m_early, fmt=FMT_DOLLAR)
            write_cell(ws, r, 4, age_late)
            write_cell(ws, r, 5, m_late, fmt=FMT_DOLLAR)
            write_cell(ws, r, 6, breakeven)
            r += 1

    r += 2
    write_hdr(ws, r, 1, f'Coarse-then-refine {h_floor}–70 × {w_floor}–70 spouse-pair sweep ({len(scenarios)} pairs scored)', NAVY, WHITE, span=13); r += 1
    hdrs = [f'{_s1} Claim', f'{_s2} Claim', 'Score (0-100)', 'Objective Value', 'After-Tax Terminal NW', 'Survivor-Period SS Income', 'Lifetime Consumption-and-Transfer Value (LCV)', 'Δ Lifetime Value (LCV)', 'Lifetime SS', 'NPV of Future Taxes', 'IRMAA', 'Survivor Years', 'Worst-Case Ending Wealth (5th %ile)']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    for sc in sorted(scenarios, key=lambda d: (d['h_age'], d['w_age'])):
        vals = [sc['h_age'], sc['w_age'], sc['rank_score'], sc['objective_value'], sc['after_tax_terminal_nw'], sc['survivor_period_ss_income'], sc['lcv'], sc['delta_lcv'], sc['lifetime_ss'], sc['npv_future_taxes'], sc['irmaa'], sc['survivor_years'], sc.get('mc_p5_terminal_nw')]
        bg = 'E2EFDA' if sc is best else ('F4F5F7' if sc is current else None)
        for i, val in enumerate(vals, 1):
            fmt = FMT_DOLLAR if i >= 4 and i != 12 else None
            write_cell(ws, r, i, val, fmt=fmt, bg=bg)
        r += 1

    r += 1
    note = (f'This sheet runs {_s1}/{_s2} claiming-age pairs from each spouse\'s own current age (never below 62) through 70 through the '
            'projection engine using a coarse-then-refine sweep (an every-other-age pass locates the strongest region, then every individual '
            'age around that region is scored) rather than every one of the up to 81 possible pairs. A claim age the person has already passed '
            'is never considered, since it could not actually be claimed. '
            'It does not use a static break-even table or a hard-coded age-70 answer. The score ranks each pair on after-tax terminal net worth '
            'plus survivor-period SS income (the SS dollars received in the fixed years when only one spouse is alive, weighted 1:1 with wealth by default via ss_survivor_weight) -- '
            'not gross terminal net worth with lifetime SS added back and lifetime tax/IRMAA subtracted again, which double-counted both in the same direction. '
            'Results remain sensitive to the selected Roth policy, mortality assumptions, ACA/IRMAA interactions, and survivor-benefit settings. '
            f'Worst-Case Ending Wealth (5th %ile) is an informational Monte Carlo metric ({SWEEP_MC_SIMS} paths per pair, one fixed seed reused across all pairs for apples-to-apples comparison, minimal sensitivity grid) — '
            'it does not affect the score or recommendation above; a full-precision Monte Carlo run for the recommended pair is on Sheet 15.')
    write_cell(ws, r, 1, note, bg='F4F5F7', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=13)

    for col in range(1, 15):
        ws.column_dimensions[get_column_letter(col)].width = 16
    qc('10. Social Security', 'Claim ages swept per spouse from their current age (floor 62) through 70 against a coarse-then-refine projection', True, '')

    return {
        'best': best, 'current': current, 'scenarios': scenarios,
        'longevity_rows': longevity_rows, 'longevity_pair_is_stable': longevity_pair_is_stable,
        # #329 P6 (W10c): the configured pair and the two display names, so
        # summary_figures.social_security_timing_payload() can report what the
        # plan holds today beside what the sweep recommends without recomputing
        # either from `c` -- a second definition of "the configured claim age"
        # is exactly the drift summary_figures.py's own docstring exists to
        # prevent. `current` above is None whenever the coarse-then-refine
        # pass never scored the configured pair, so it cannot serve this.
        'h_current': h_current, 'w_current': w_current,
        'h_label': _s1, 'w_label': _s2,
        'all_infeasible': _all_scenarios_infeasible,
    }

_HSA_SECTION_SPAN = 15
_HSA_SECTION_TITLE = 'PROPOSED HSA DRAWDOWN SCHEDULE — And What This Number Cannot Tell You'


def build_hsa_schedule_section(ws, c, rows, r):
    """Render the optimizer's proposed HSA drawdown schedule and its limits.

    Returns the next free row; renders NOTHING and returns `r` unchanged unless
    `hsa_withdrawal_mode` is `'optimize'`. Called by `build_sheet_hsa_drawdown`
    (this sheet's own tab, '11C. HSA Drawdown') rather than by Sheet 11 itself
    -- see that function's docstring for why the schedule moved off the Roth
    Conversion sheet.

    **Why the gate.** The other withdrawal modes (`spend_as_needed`,
    `annual_pct`, `smooth_window`) produce no schedule to report on. An empty or
    placeholder section for them would be worse than no section: it would put
    four modeling caveats in front of a reader as if they qualified a
    recommendation this build never made.
    """
    if str(c.get('hsa_withdrawal_mode') or '').strip().lower() != 'optimize':
        return r

    from ..hsa_schedule import (build_schedule, executed_schedule, resolve_consume_by_year,
                                second_death_year)

    # Report the schedule the projection actually ran (overrides, locks, the
    # search's installed answer, and what the engine could really withdraw).
    # `build_schedule` re-plans the starting balance from scratch and ignores
    # all of that, so it is only the fallback when nothing is installed.
    schedule = executed_schedule(c, rows) or build_schedule(c, rows)
    planned = schedule.get('planned')
    balances = schedule.get('balance') or {}
    by_year = schedule.get('by_year') or {}
    feasibility = str(schedule.get('feasibility', 'infeasible'))
    residual = float(schedule.get('residual', 0.0) or 0.0)
    # The recursion in `build_schedule` lands on the floor to floating-point
    # precision, not exactly -- a feasible plan can report a residual of 8e-11.
    # Anything under a dollar is arithmetic noise, and reading the "you are
    # exposed" paragraph to a household over $0.00000000008 would discredit the
    # disclosure that matters.
    exposed = residual >= 1.0
    deadline = resolve_consume_by_year(c, rows)

    write_hdr(ws, r, 1, _HSA_SECTION_TITLE, NAVY, WHITE, span=_HSA_SECTION_SPAN); r += 1

    # ── Overall result: stated once, not repeated down the table ─────────────
    _state_label = feasibility.replace('_', ' ')
    write_cell(ws, r, 1, 'Consume-By Deadline', bold=True, bg=LGRAY)
    write_cell(ws, r, 2, deadline, fmt=FMT_YEAR, bold=True)
    write_cell(ws, r, 4, 'Feasibility', bold=True, bg=LGRAY)
    write_cell(ws, r, 5, _state_label, bold=True,
               bg='FCE4D6' if feasibility == 'infeasible' else 'E2EFDA')
    write_cell(ws, r, 7, 'Residual at Deadline', bold=True, bg=LGRAY)
    write_cell(ws, r, 8, round(residual, 2) if exposed else 0.0, fmt=FMT_DOLLAR, bold=True)
    r += 2

    # ── The schedule itself ──────────────────────────────────────────────────
    write_hdr(ws, r, 1, 'Year-by-Year Proposed HSA Withdrawal', DGRAY, WHITE, span=_HSA_SECTION_SPAN); r += 1
    write_hdr(ws, r, 1, 'Year', DGRAY, WHITE, size=8)
    write_hdr(ws, r, 2, 'HSA Draw' if planned else 'Proposed HSA Draw', DGRAY, WHITE, size=8)
    if planned:
        write_hdr(ws, r, 3, 'Scheduled', DGRAY, WHITE, size=8)
        write_hdr(ws, r, 4, 'Source', DGRAY, WHITE, size=8)
        write_hdr(ws, r, 5, 'Year-End Balance', DGRAY, WHITE, size=8)
    r += 1
    total = 0.0
    for year in sorted(by_year):
        amount = float(by_year[year] or 0.0)
        total += amount
        write_cell(ws, r, 1, int(year), fmt=FMT_YEAR, align='center')
        write_cell(ws, r, 2, amount, fmt=FMT_DOLLAR, bg=LGRAY if amount > 0 else None,
                   bold=amount > 0)
        if planned:
            scheduled, source = planned.get(year, (0.0, 'mode'))
            if source == 'mode':
                # No schedule-layer answer: the withdrawal-mode path decided it.
                write_cell(ws, r, 3, '-', align='center')
                write_cell(ws, r, 4, 'policy', align='center')
            else:
                write_cell(ws, r, 3, float(scheduled), fmt=FMT_DOLLAR)
                write_cell(ws, r, 4, source, align='center')
            write_cell(ws, r, 5, float(balances.get(year, 0.0)), fmt=FMT_DOLLAR)
        r += 1
    write_cell(ws, r, 1, 'Total', bold=True, bg=LGRAY)
    write_cell(ws, r, 2, total, fmt=FMT_DOLLAR, bold=True, bg=LGRAY)
    r += 1
    _second_death = second_death_year(c)
    if by_year and _second_death is not None and max(by_year) < deadline:
        write_cell(ws, r, 1,
                   f'Draws end in {max(by_year)}, the last year the projection can take one: the '
                   f'second death falls in {_second_death}, and the account passes to the estate '
                   'at the start of that year, before any draw.',
                   align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=_HSA_SECTION_SPAN)
        ws.row_dimensions[r].height = 30
        r += 1
    if planned:
        write_cell(ws, r, 1,
                   'HSA Draw is what the projection actually withdrew. Scheduled is the plan '
                   'entry for that year (your override, a locked value, or the optimizer); '
                   'it can exceed the draw once the account runs out.',
                   align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=_HSA_SECTION_SPAN)
        ws.row_dimensions[r].height = 30
        r += 1
    r += 1

    # ── The four limits that must ship with the number ───────────────────────
    write_hdr(ws, r, 1, 'What This Schedule Cannot Tell You — Read Before Acting',
              ORANGE, WHITE, span=_HSA_SECTION_SPAN); r += 1

    _residual_txt = (
        f'If you outlive {deadline}, roughly ${residual:,.0f} is still sitting in the HSA on that '
        'date. Those dollars are not lost — but they are outside everything this schedule assumed '
        'about them. Whatever remains at the second death passes to your beneficiary, and a '
        'non-spouse beneficiary must take it as ordinary income, taxed at their rate in that year, '
        'with none of the tax-free medical treatment you get while alive. That is the exposure the '
        'deadline is buying down, and it does not disappear because the date was chosen well.'
        if exposed else
        f'If you outlive {deadline}, this schedule has already drawn the account to zero by that '
        f'date (residual ${residual:,.0f}), so there is no remaining balance to be taxed as ordinary '
        'income to a non-spouse beneficiary. That is the outcome the deadline exists to produce — '
        'but it is produced by the schedule being FOLLOWED. Draw less than this in the early years, '
        'or start later, and the residual comes back.'
    )

    limits = [
        ('Deterministic Path Only',
         'This schedule is optimized on the deterministic path — the single no-volatility reference '
         'projection — and is NOT re-optimized per Monte Carlo path. Every simulated path draws the '
         'same dollars in the same years. Read it as the answer to the reference projection, not as '
         'a policy that adapts to how markets actually turn out.'),
        ('Monte Carlo Sees Balances, Not Volatility',
         'Inside the vectorized Monte Carlo the HSA is modeled at the bucket level: every account in '
         'the HSA bucket takes the same annual market shock and differs only by a constant return '
         'offset (the same limit disclosed on the Market-Luck Stress Test sheet). Changing this '
         'schedule can therefore move the success rate only through balances — how many dollars sit '
         'in which bucket, and when — never through any volatility channel. Do not read a success-rate '
         'difference between two schedules as evidence about risk.'),
        ('The Deadline Is a Choice, Not a Forecast',
         f'The {deadline} consume-by deadline rests on a longevity percentile, not on a known date. '
         'It is a planning choice, not a prediction: the household can and may outlive it. '
         + _residual_txt),
        ('Shared Objective With Roth Conversion',
         'This schedule shares its objective with the Roth Conversion sheet (11. Roth Conversion): one '
         'joint scorer divides the same year-by-year bracket and IRMAA headroom between HSA withdrawals '
         'and Roth conversions. Changing either retunes both. Adjust the Roth policy and expect these '
         'HSA amounts to move; adjust the HSA schedule and expect the conversion plan to move. These are '
         'not two independent recommendations and neither should be adopted on its own -- read both '
         'sheets together.'),
    ]
    for label, text in limits:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY, align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=3)
        write_cell(ws, r, 4, text, align='left')
        ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=_HSA_SECTION_SPAN)
        ws.row_dimensions[r].height = 58
        r += 1

    return r + 1


_HSA_MODE_LABELS = {
    'spend_as_needed': 'Spend as needed',
    'annual_pct': 'Annual percentage',
    'smooth_window': 'Smooth window',
    'optimize': 'Optimizer',
}


def build_sheet_hsa_drawdown(ws, c, rows):
    """HSA Drawdown -- its own tab.

    This schedule used to be appended below Sheet 11's content, where a
    household with any other `hsa_withdrawal_mode` would never scroll far
    enough to see it, and a household in `optimize` mode had to hunt for it
    under an unrelated sheet name. Splitting it out makes both cases legible:
    nothing is buried, and the tab strip itself tells a reader whether a
    schedule exists to read.

    Still gated the same way `build_hsa_schedule_section` always was: this
    sheet only has a schedule to show when `hsa_withdrawal_mode` is
    `'optimize'`. For every other mode it renders a short explanation instead
    of either an empty tab or four modeling caveats that would not apply to
    whatever mode is actually configured.
    """
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'HSA DRAWDOWN — Optimizer-Proposed Withdrawal Schedule', 14)
    r = 3

    mode = str(c.get('hsa_withdrawal_mode') or '').strip().lower()
    if mode != 'optimize':
        mode_label = _HSA_MODE_LABELS.get(mode, mode or 'Spend as needed')
        write_cell(
            ws, r, 1,
            "This sheet reports the optimizer's proposed HSA drawdown schedule. It is blank because "
            f"HSA Policy → Withdrawals → HSA Withdrawal Mode is currently set to '{mode_label}', "
            "not 'Optimizer'. Switch that setting to see a year-by-year schedule here.",
            align='left',
        )
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=_HSA_SECTION_SPAN)
        ws.row_dimensions[r].height = 40
        qc('11C. HSA Drawdown', 'Optimizer-proposed HSA schedule and its modeling limits rendered when hsa_withdrawal_mode is optimize', True, f'Not applicable — mode is {mode_label}')
        return

    r = build_hsa_schedule_section(ws, c, rows, r)
    qc('11C. HSA Drawdown', 'Optimizer-proposed HSA schedule and its modeling limits rendered', True, '')


def _over_target_bracket(row, top_target, tolerance=1000.0):
    """True when the year's final ordinary taxable income passed the target bracket top.

    Ordinary taxable income is read the way the Lifetime Tax sheet's
    "Marginal Rate (bracket)" column reads it: taxable income less qualified
    dividends, which stack above ordinary income.
    """
    try:
        top = float(top_target or 0.0)
        taxable = max(0.0, float(row.get('taxable_inc') or 0.0))
    except (TypeError, ValueError):
        return False
    if top <= 0:
        return False
    qualified = min(max(0.0, float(row.get('portfolio_qualified_dividends') or 0.0)), taxable)
    return taxable - qualified > top + tolerance


def build_sheet_roth_conversion(ws, c, rows):
    """Roth Conversion Plan — canonical strategy contract and diagnostics."""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'ROTH CONVERSION PLAN — Canonical Strategy Result', 14)

    r = 3
    contract = c.get('roth_strategy_result') or (c.get('plan_result') or {}).get('roth_strategy_result') or {}
    ropt = c.get('roth_optimization', {}) or {}
    selected_label = contract.get('selected_strategy_name') or ropt.get('selected_label', c.get('roth_policy',''))
    target_rate = float(contract.get('target_bracket', ropt.get('target_bracket', c.get('roth_target_rate', 0.22))) or 0.22)

    auto_optimized = bool(contract.get('auto_optimized', ropt.get('auto_optimized', True)))
    write_hdr(ws, r, 1, 'AUTO-OPTIMIZED ROTH CONVERSION STRATEGY — WHY THIS STRATEGY WAS SELECTED', NAVY, WHITE, span=14); r += 1
    write_cell(ws, r, 1, 'Selected Strategy', bold=True, bg=LGRAY)
    write_cell(ws, r, 2, selected_label, bold=True)
    write_cell(ws, r, 4, 'Objective Mode', bold=True, bg=LGRAY)
    write_cell(ws, r, 5, contract.get('objective_mode', ropt.get('objective_mode','BALANCED_RETIREMENT')))
    write_cell(ws, r, 7, 'Target Bracket', bold=True, bg=LGRAY)
    write_cell(ws, r, 8, target_rate, fmt=FMT_PCT)
    r += 1
    write_cell(ws, r, 1, 'Explanation', bold=True, bg=LGRAY)
    default_why = ('The optimizer selected the top total objective score from the candidate strategy table below.' if auto_optimized
                   else 'This strategy was explicitly selected by the user rather than chosen by the optimizer. The table below shows how it compares to the optimizer-scored alternatives.')
    why = contract.get('why_selected') or default_why
    write_cell(ws, r, 2, why, align='left')
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=14)
    ws.row_dimensions[r].height = 42
    r += 1
    write_cell(ws, r, 1, 'Conversion Totals', bold=True, bg=LGRAY)
    explanation = contract.get('explanation') or (
        f"Forced/user-directed conversions are shown separately from optimizer-selected voluntary conversions. "
        f"The strategy uses {float(c.get('roth_headroom_usage_pct',0.95)):.0%} tax-bracket headroom and "
        f"{float(c.get('roth_irmaa_headroom_usage_pct',0.95)):.0%} IRMAA headroom."
    )
    write_cell(ws, r, 2, explanation, align='left')
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=14)
    ws.row_dimensions[r].height = 38
    r += 2

    # Candidate table with transparent score components.
    # The cap and the 0-100 normalization live in summary_figures because the
    # UI's Roth result panel (#329 §4.5 path 1) prints the same two columns off
    # the KPI summary (build_results) -- a second copy of this scale here would let the same
    # candidate carry a different "Score" on the screen than in the workbook.
    candidates = summary_figures.roth_strategy_candidates(c)
    top_candidates = candidates[:summary_figures.ROTH_CANDIDATE_DISPLAY_LIMIT]
    raw_scores = summary_figures.roth_candidate_objective_values(top_candidates)
    normalized_scores = summary_figures.roth_candidate_relative_scores(raw_scores)

    write_hdr(ws, r, 1, 'Candidate Strategy Comparison — Score Components and Rejection Reasons', NAVY, WHITE, span=15); r += 1
    write_cell(ws, r, 1, 'Score (0-100) ranks these candidates relative to each other (100 = best in this set). Objective Value is the underlying dollar-weighted objective the ranking is computed from; it is a scoring unit, not a projected dollar outcome.', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=15)
    r += 1
    cand_hdrs = [
        'Rank', 'Candidate', 'Policy', 'Score (0-100)', 'Objective Value',
        'Terminal Wealth Score', 'Tax Efficiency Score',
        'Roth Legacy Score', 'Estate-Tax Score', 'Survivor-Risk Score', 'Liquidity Score',
        'Conversions', 'Lifetime Tax', 'After-Tax Terminal NW', 'Why selected / rejected'
    ]
    for i, h in enumerate(cand_hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE, size=8)
    r += 1
    for idx, cand in enumerate(top_candidates, 1):
        # Candidate may be a dataclass-asdict contract row or the older raw optimizer row.
        rank = cand.get('rank', idx)
        label = cand.get('label') or cand.get('selected_strategy_name') or cand.get('Candidate')
        why_text = cand.get('why_selected_or_rejected') or ('Selected candidate.' if idx == 1 else 'Not selected: lower total objective score.')
        raw_score = raw_scores[idx - 1]
        normalized_score = normalized_scores[idx - 1]
        vals = [
            rank,
            label,
            cand.get('policy',''),
            normalized_score,
            raw_score,
            cand.get('terminal_wealth_score', cand.get('terminal_component', 0.0)),
            cand.get('tax_efficiency_score', cand.get('tax_component', 0.0)),
            cand.get('roth_legacy_score', cand.get('legacy_adjustment', 0.0)),
            cand.get('estate_tax_score', -float(cand.get('estate_tax_penalty', 0.0) or 0.0)),
            cand.get('survivor_risk_score', -float(cand.get('survivor_tax_risk_penalty', 0.0) or 0.0)),
            cand.get('liquidity_score', 0.0),
            cand.get('total_conversions', cand.get('total_conversion')),
            cand.get('lifetime_tax'),
            cand.get('after_tax_terminal_net_worth', cand.get('after_tax_terminal_nw')),
            why_text,
        ]
        fmts = [None, None, None, FMT_SCORE, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, None]
        for i, (val, fmt) in enumerate(zip(vals, fmts), 1):
            write_cell(ws, r, i, val, fmt=fmt, bg='E2EFDA' if idx == 1 else None, bold=(idx == 1), align='left' if i in (2,15) else 'right' if fmt else 'center')
        ws.row_dimensions[r].height = 45 if len(str(why_text)) > 70 else 24
        r += 1
    r += 2

    # Main schedule table with primary and secondary constraints.
    _n1 = str(c.get('h_nick') or c.get('h_name') or 'Member 1')
    _n2 = str(c.get('w_nick') or c.get('w_name') or 'Member 2')
    hdrs = [
        'Year', 'Type', 'Source Account',
        'Pre-Conv AGI', 'Target Bracket Top', 'Brkt Headroom',
        f'{_n1} IRA Avail', f'{_n2} IRA Avail', 'Non-Roth Surplus',
        'Conversion', 'Primary Binding Limit', 'Secondary Binding Limit',
        'Post-Conv AGI', 'IRMAA Thr', 'Status',
    ]
    write_hdr(ws, r, 1, 'Year-by-Year Conversion Schedule with Binding Constraints', NAVY, WHITE, span=len(hdrs)); r += 1
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, NAVY if i in (10, 13, 15) else DGRAY, WHITE, size=8)
    r += 1

    total_conv = total_forced = total_volun = 0.0
    for row in rows:
        yr = row['year']
        if yr > c.get('plan_start', yr) + 15 and yr > c.get('h_dob_yr', yr) + 75:
            break
        forced = c.get('forced_roth', {}).get(yr, 0.0)
        tot = float(row.get('roth_conv', 0.0) or 0.0)
        volun = max(0.0, tot - forced)
        src_lbl = _display_accounts_in_text(row.get('roth_conv_src', '—'), c)
        binding = row.get('conv_binding_limit', '—')
        secondary = row.get('conv_secondary_binding_limit', '—')
        pre_agi = row.get('conv_pre_agi', 0)
        top_target = row.get('conv_top_24', 0)
        room = row.get('conv_bracket_room', 0)
        surplus = row.get('conv_non_roth_surp', 0)
        h_avail = row.get('conv_h_ira_avail', 0)
        w_avail = row.get('conv_w_ira_avail', 0)
        # #334: same indexed/rounded target-tier threshold the conversion
        # engine sized against (single tax_kernel implementation).
        irmaa_t = _roth_irmaa_target_threshold(c, row.get('filing', c.get('filing_status', 'MFJ')), yr)
        post_agi = row.get('agi', 0)
        if forced > 0 and volun == 0:
            conv_type, status, row_bg = 'Forced', '★ FORCED', 'FFF2CC'
        elif tot > 0 and _over_target_bracket(row, top_target):
            # The year's final ordinary taxable income (after the cascade's
            # pre-tax draws) ended above the target bracket the conversion
            # was sized to fill.
            conv_type, status, row_bg = 'Voluntary', '⚠ Over target bracket', 'FCE4D6'
        elif tot > 0:
            conv_type, status, row_bg = 'Voluntary', '✓ OK' if post_agi <= irmaa_t * 1.05 else '⚠ Near IRMAA', 'E2EFDA'
        elif yr > c['h_dob_yr'] + int(c.get('h_rmd_start_age', c.get('rmd_start_age', 75))) - 1:
            conv_type, status, row_bg = '—', 'RMDs started — no conversion selected', 'F2F2F2'
        elif room <= 0:
            conv_type, status, row_bg = '—', 'AGI > target bracket', 'FCE4D6'
        elif surplus <= 0:
            conv_type, status, row_bg = '—', 'No non-Roth surplus', 'FCE4D6'
        elif h_avail + w_avail < 1000:
            conv_type, status, row_bg = '—', 'IRA exhausted', 'F4F5F7'
        else:
            conv_type, status, row_bg = '—', '—', None
        vals = [yr, conv_type, src_lbl or '—', pre_agi, top_target, room, h_avail, w_avail, surplus, tot, binding or '—', secondary or '—', post_agi, irmaa_t, status]
        fmts = [FMT_YEAR, None, None, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, FMT_DOLLAR, None, None, FMT_DOLLAR, FMT_DOLLAR, None]
        for i, (val, fmt) in enumerate(zip(vals, fmts), 1):
            bg = row_bg if i == 15 else (LGRAY if i == 10 and tot > 0 else None)
            write_cell(ws, r, i, val, fmt=fmt, bg=bg, bold=(i == 10 and tot > 0), align='left' if i in (3,11,12,15) else 'right' if fmt else 'center')
        total_conv += tot; total_forced += forced; total_volun += volun
        r += 1

    r += 1
    write_cell(ws, r, 1, f'Total Conversions in Displayed Window: ${total_conv:,.0f}', bold=True, bg=LGRAY)
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
    write_cell(ws, r, 9, 'Forced', bold=True, bg=LGRAY); write_cell(ws, r, 10, total_forced, fmt=FMT_DOLLAR, bold=True, bg=LGRAY)
    write_cell(ws, r, 11, 'Voluntary', bold=True, bg=LGRAY); write_cell(ws, r, 12, total_volun, fmt=FMT_DOLLAR, bold=True, bg=LGRAY)
    write_cell(ws, r, 13, 'Grand Total', bold=True, bg=LGRAY); write_cell(ws, r, 14, total_conv, fmt=FMT_DOLLAR, bold=True, bg=LGRAY)

    # ── Terminal-tax-rate assumptions the recommendation is sensitive to ──────
    r += 2
    _heir_rate = float(c.get('roth_heir_ordinary_tax_rate_assumption', 0.24) or 0.24)
    _term_rate = float(c.get('roth_optimize_terminal_tax_rate', c.get('roth_target_rate', 0.24)) or 0.24)
    write_hdr(ws, r, 1, 'Terminal Tax-Rate Assumptions — Conversion Recommendation Is SENSITIVE To These', ORANGE, WHITE, span=len(hdrs)); r += 1
    write_cell(ws, r, 1, "Heir Ordinary-Income Tax Rate (roth_heir_ordinary_tax_rate_assumption)", bold=True, bg=LGRAY)
    write_cell(ws, r, 2, _heir_rate, fmt=FMT_PCT, bold=True)
    write_cell(ws, r, 4, "Terminal Pre-Tax Haircut Rate (roth_optimize_terminal_tax_rate)", bold=True, bg=LGRAY)
    write_cell(ws, r, 5, _term_rate, fmt=FMT_PCT, bold=True); r += 1
    write_cell(ws, r, 1, ('These two rates are held flat (currently '
                          f'{_heir_rate:.0%} heir / {_term_rate:.0%} terminal) pending a future refinement item. '
                          'The selected conversion amount is sensitive to both: a higher assumed heir or terminal '
                          'ordinary rate raises the modeled benefit of converting pre-tax balances now, and a lower '
                          'rate reduces it. Read the recommendation as conditional on these assumptions.'), align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(hdrs))
    ws.row_dimensions[r].height = 44; r += 2

    write_hdr(ws, r, 1, 'Conversion Strategy — Key Rules', BLUE, WHITE, span=len(hdrs)); r += 1
    _heir_filing = str(c.get('roth_heir_filing_status', 'Single') or 'Single')
    _heir_eff_rate = c.get('roth_heir_ordinary_tax_rate_effective') or c.get('roth_heir_ordinary_tax_rate_assumption', 0.0)
    notes = [
        'The workbook renders Roth narrative, strategy labels, candidate ranking, and schedule totals from the canonical RothStrategyResult contract.',
        'The selected strategy can differ from the lowest-tax or highest-terminal-wealth candidate because Balanced Retirement also scores estate-tax exposure, survivor tax risk, Roth legacy value, liquidity, and guardrail compliance.',
        f'Inherited pre-tax (IRA/401k) balances are scored at a DERIVED effective ordinary rate — currently {float(_heir_eff_rate):.1%} for an assumed {_heir_filing}-filing heir — not a flat 24% constant. The terminal pre-tax balance is spread level over 10 years (SECURE Act 10-year rule) and each slice taxed at the assumed heir filing status, so a larger inherited balance is scored at a higher rate. An explicit heir-rate override, if set, is honored instead of the derived rate.',
        'Caps are not prioritized in a fixed order: every active cap is converted to a dollar amount each year and the smallest wins (Primary Binding Limit), with the next smallest shown as Secondary. The LTCG rate tier and NIIT threshold caps (settings roth_ltcg_guardrail / roth_niit_guardrail) can therefore bind well below your chosen bracket; switch them off in the Roth Conversion settings to let the bracket bind.',
        'Primary and secondary constraint columns show the binding cap and next-nearest cap for each year, such as target bracket, IRMAA tier, IRA balance, annual IRA percentage cap, fixed dollar amount, or forced action.',
        f'Current configurable headroom defaults: tax bracket {float(c.get("roth_headroom_usage_pct",0.95)):.0%}, IRMAA {float(c.get("roth_irmaa_headroom_usage_pct",0.95)):.0%}, annual IRA percentage cap {float(c.get("roth_max_annual_conversion_pct_of_traditional_ira",0.20)):.0%}.',
        f'Current explicit conversion-window cap: {int(c.get("roth_max_conversion_years",10))} year(s), also bounded by the RMD-age window.',
    ]
    # Ticket 289: disclose two levers the Roth Conversion Modeling Guide names
    # but this engine does not implement. Gated on the ABSENCE of a plan-data
    # key that would exist once either feature ships, so building the lever
    # removes its own disclosure automatically -- a stale "not modeled" note
    # claiming a shipped feature doesn't exist is worse than none.
    if not c.get('roth_conversion_tax_source'):
        notes.append(
            'This model computes the conversion tax cost and applies it, but does not choose HOW '
            'the tax is paid -- there is no "pay from taxable cash" vs. "withhold from the IRA" '
            'lever. The engine applies the same tax mechanics regardless of source; whichever '
            'account the household actually draws from to cover the tax is a decision made outside '
            'this model.'
        )
    if not c.get('roth_conversion_asset_location_aware'):
        notes.append(
            'Conversions are sized in dollars, not by which holdings inside the IRA get converted -- '
            "there is no asset-location-aware selection that would prefer converting the highest-"
            'expected-growth sleeve first. Separately, this workbook\'s Monte Carlo models account '
            'LOCATION (which tax bucket a dollar sits in), not in-account sleeve variance, so even a '
            'sleeve-aware conversion would not be expected to move the success rate shown elsewhere '
            'in this workbook.'
        )
    for note in notes:
        write_cell(ws, r, 1, '• ' + note, align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(hdrs))
        ws.row_dimensions[r].height = 32
        r += 1

    # The HSA drawdown schedule shares this sheet's objective (same joint
    # scorer, same year-by-year headroom) but now has its own tab -- '11C. HSA
    # Drawdown' -- rather than being appended below this sheet's content.
    # Point the reader there instead of re-rendering it here. Mode-gated: only
    # relevant when the HSA schedule optimizer is the configured withdrawal
    # mode; otherwise that sheet has nothing to show either.
    #
    # W8b also toggle-gates it. `hsa_drawdown` became optional, so the mode can
    # be 'optimize' while the sheet this sentence names is not in the workbook
    # at all -- a cross-reference to a tab that does not exist, which is worse
    # than saying nothing. The pointer is the only thing that goes; Sheet 11's
    # own content is unaffected either way, which is why this is a
    # `degrades_without` on roth_conversion_plan rather than a prerequisite.
    if (str(c.get('hsa_withdrawal_mode') or '').strip().lower() == 'optimize'
            and module_enabled(c, 'hsa_drawdown')):
        r += 1
        write_cell(
            ws, r, 1,
            'The HSA drawdown schedule that shares this objective is on the '
            "'11C. HSA Drawdown' sheet, not below -- read both together.",
            align='left',
        )
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=len(hdrs))
        r += 1

    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 28
    ws.column_dimensions['K'].width = 20
    ws.column_dimensions['L'].width = 22
    ws.column_dimensions['N'].width = 18
    ws.column_dimensions['O'].width = 20

    qc('11. Roth Conversion', 'Canonical result contract, candidate scores, rejection reasons, and binding constraints rendered', True, f'Total: ${total_conv:,.0f}  Forced: ${total_forced:,.0f}  Voluntary: ${total_volun:,.0f}')


def _member_qcd_facts(c):
    """Per-member QCD facts from the engine's own functions (no literal years or limits).

    Returns (members, limit, rmd_era_start) where members is a list of
    (label, first QCD year from qcd_eligible_from_year, RMD start year from
    that member's own h_/w_rmd_start_age), limit is qcd_annual_limit for the
    plan start year and rmd_era_start is the earliest RMD year of the household.
    """
    from ..core import qcd_annual_limit, qcd_eligible_from_year
    members = []
    specs = [('h', 'Member 1')]
    if c.get('w_name'):
        specs.append(('w', 'Member 2'))
    for pre, dflt in specs:
        label = str(c.get(f'{pre}_nick') or c.get(f'{pre}_name') or dflt)
        try:
            dob_yr = int(c[f'{pre}_dob_yr'])
        except (KeyError, TypeError, ValueError):
            continue   # a sparse config without a birth year: no per-member facts
        qcd_from = qcd_eligible_from_year(dob_yr, c.get(f'{pre}_dob_month'))
        rmd_age = int(c.get(f'{pre}_rmd_start_age') or c.get('rmd_start_age') or 75)
        members.append((label, qcd_from, dob_yr + rmd_age))
    try:
        limit = float(qcd_annual_limit(int(c.get('plan_start')), c['brk_inf']))
    except (TypeError, ValueError, KeyError):
        limit = None
    return members, limit, (min(m[2] for m in members) if members else None)


def _qcd_vehicle_row_text(c):
    """(Best Used When, Recommended?) text for the QCD row of the Charitable Giving sheet."""
    members, limit, _ = _member_qcd_facts(c)
    parts = '; '.join(
        f'{lbl} from {qf}' if qf is not None else f'{lbl} (no QCD year available)'
        for lbl, qf, _r in members) or 'birth year not set'
    lim = f'up to ${limit:,.0f}/person/yr' if limit else 'up to the annual IRS limit per person'
    firsts = [qf for _l, qf, _r in members if qf is not None]
    rec = f'★ PRIMARY — {min(firsts)}+' if firsts else '★ PRIMARY — once QCD-eligible'
    return (f'From age 70½ (QCDs do not wait for the RMD start age): {parts}; {lim}', rec)


def build_sheet_charitable_giving(ws, c, rows):
    """Charitable Giving"""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'CHARITABLE GIVING — Cash vs DAF vs QCD', 8)

    r = 3
    write_hdr(ws, r, 1, 'Giving Vehicle Comparison', NAVY, WHITE, span=6); r+=1
    hdrs = ['Vehicle','Best Used When','Tax Savings','Net Cost to Donor',
            'Gross Value to Charity','Recommended?']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1

    _qcd_text = _qcd_vehicle_row_text(c)
    vehicles = [
        ('Cash / Check', 'Always available; simple',
         'Itemizers deduct gifts above 0.5% of AGI (SALT cap constrains); from 2026 non-itemizers also deduct a capped cash amount',
         'Dollar-for-dollar', 'Full gift', 'Secondary — use when already itemizing'),
        ('Donor Advised Fund (DAF)',
         'High-income years; bunch 3-5 years of gifts into one year',
         'Full deduction in contribution year; invest tax-free; distribute over time',
         'Reduced by tax savings', 'Full gift (potentially grown)', '★ PRIMARY — High-income years'),
        ('QCD (from IRA)',
         _qcd_text[0],
         'Excluded from AGI entirely — bypasses SALT calculus; counts toward RMD',
         'Reduced by avoided tax', 'Full gift direct to charity', _qcd_text[1]),
    ]
    for v in vehicles:
        for i, val in enumerate(v, 1):
            bg = 'E2EFDA' if '★' in v[-1] and i==6 else None
            write_cell(ws, r, i, val, bg=bg)
        r += 1

    r += 1
    note = ('QCDs and an actually-configured DAF contribution/grant schedule (Cashflow / Charitable '
            'Giving and DAF / Settings) ARE modeled by the projection engine: they reduce AGI, and a '
            'DAF contribution enters the itemized deduction subject to the 60%/30% AGI limitation and '
            '5-year carryforward, exactly as the engine year in the projection below reflects. The '
            'vehicle-comparison table above, the SALT-cap phase narrative, and the "DAF Optimization" '
            'recommended-amount calculator further below are still a separate, illustrative what-if '
            'planning aid — a suggested amount to consider, not a description of your current plan '
            'data — and are NOT themselves run through the projection. Treat those specifically as a '
            'starting point for discussion with your tax advisor, not as an outcome this plan has '
            'modeled; anything you configure under Cashflow / Charitable Giving or DAF / Settings, by '
            'contrast, is real projection input.')
    write_cell(ws, r, 1, note, bg='FFF4E5', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)

    r += 2
    write_hdr(ws, r, 1, 'SALT-Cap Strategy by Phase (illustrative — not modeled)', BLUE, WHITE, span=6); r+=1
    _qm, _ql, _rmd_era_start = _member_qcd_facts(c)
    _qcd_limit_txt = f'${_ql:,.0f}' if _ql else 'the annual IRS limit'
    phases = [
        ('Highest-income year',
         'Bundle 3 years of charitable giving into a DAF contribution. SALT cap is $40,400; '
         'likely itemizing. Deduction maximized.'),
        ('Subsequent high-income years',
         'SALT cap $40,804–$41,624. Test itemize vs. standard each year. '
         'Continue DAF distributions as desired.'),
        ('Pre-statutory-change year',
         'Consider a second large DAF contribution to capture high SALT cap before it reverts.'),
        ('Post-statutory-change years',
         'Itemizing becomes less common. Standard deduction likely wins. '
         'Shift giving to QCDs when eligible.'),
        (f'{_rmd_era_start or "RMD start"}+ (RMD Era)',
         f'QCDs from age 70½, up to {_qcd_limit_txt} per person per year. Count toward RMD, excluded from AGI. '
         'Optimal — no SALT impact at all.'),
    ]
    for phase, detail in phases:
        write_cell(ws, r, 1, phase, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, detail)
        ws.merge_cells(start_row=r,start_column=2,end_row=r,end_column=6)
        r += 1

    # ── DAF Optimization ─────────────────────────────────────────────────────
    r += 2
    write_hdr(ws, r, 1, 'DAF OPTIMIZATION — Recommended Contribution Amount & Year (illustrative — not modeled)', NAVY, WHITE, span=6); r+=1

    note = ('The "Est. Tax Savings" and contribution figures below are a separate what-if estimate for a '
            'single high-income year, not the projection itself. If you act on this by setting an actual '
            'DAF contribution (DAF / Settings), the engine now does apply a real deduction — subject to '
            'the 60%/30% AGI limitation and 5-year carryforward — so the projected results will move, '
            'but not necessarily by the exact figures shown here (this estimate does not model the '
            'carryforward or interaction with other itemized deductions across years).')
    write_cell(ws, r, 1, note, bg='FFF4E5', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
    r += 2

    # Compute optimal DAF in the selected contribution year (highest income year before earn_end)
    # Strategy: contribute enough to DAF to fully itemize past standard deduction
    # in the high-income year. DAF deduction is limited to 60% of AGI.
    opt_year = TAX_BASE_YEAR   # highest income year
    opt_row  = next((row for row in rows if row.get('year') == opt_year), None)
    brk_inf  = c.get('brk_inf', 0.02)

    # Pull the client's real itemization picture for that year from the projection
    # (real SALT after the cap, real mortgage interest, real filing/ages) instead
    # of guessing constants. Fall back to rough estimates only if the year isn't
    # in the projected range yet.
    if opt_row:
        est_agi_base     = opt_row.get('agi', 0.0) or (c.get('earned', 290000) * 0.9)
        filing_base      = opt_row.get('filing', 'MFJ')
        n65_base         = (1 if opt_row.get('h_age', 0) >= 65 else 0) + (1 if opt_row.get('w_age', 0) >= 65 else 0)
        salt_gross_base  = opt_row.get('salt_gross', 0.0)
        mort_int_base    = opt_row.get('mortgage_interest_deduction', 0.0)
        senior_bonus_base = opt_row.get('senior_bonus_deduction', 0.0)
    else:
        est_agi_base     = c.get('earned', 290000) * 0.9   # rough net of SE deductions
        filing_base      = 'MFJ'
        n65_base         = 0
        # c['state'] is guaranteed set and supported by require_residence_state_for_build()
        # (item 291) by the time a real build reaches here; no Illinois fallback needed.
        _state_rules     = STATE_TAX_RULES.get(c.get('state'), {})
        salt_gross_base  = est_agi_base * _state_rules.get('rate', 0.0495)
        mort_int_base    = 0.0
        senior_bonus_base = 0.0

    salt_base    = min(salt_gross_base, salt_cap(opt_year, est_agi_base, filing_base))
    std_ded_base = standard_deduction(opt_year, filing_base, brk_inf, n65_base) + senior_bonus_base
    # DAF deduction limit = 60% of AGI
    max_daf_deductible = est_agi_base * 0.60
    marg_base    = marginal_rate(max(0.0, est_agi_base - std_ded_base), opt_year, filing_base, brk_inf)

    # To itemize: need itemized > standard_deduction
    # Itemized = salt + mortgage interest + char_base + daf = salt_base + mort_int_base + char_low + daf_contrib
    # Solve: daf_contrib = std_ded_base - salt_base - mort_int_base - char_low + 1 (to exceed std)
    base_itemized = salt_base + mort_int_base + c.get('char_low', 3000)
    min_daf_to_itemize = max(0, std_ded_base - base_itemized + 1)
    # Bundling several years of giving into one contribution is worthwhile even when
    # SALT/mortgage alone already clear the standard deduction — it locks in today's
    # marginal rate and pre-funds years where that may not hold (SALT-cap reversion,
    # mortgage payoff). Default to bundling 5 years of the client's actual intended
    # giving, capped at the 60%-of-AGI deduction limit, and only go higher than that
    # if clearing the real itemization threshold actually requires it.
    avg_annual_giving = (c.get('char_low', 3000) + c.get('char_high', 5000)) / 2
    rec_daf_years      = 5
    rec_daf_amount     = min(avg_annual_giving * rec_daf_years, max_daf_deductible)
    rec_daf_amount     = max(rec_daf_amount, min_daf_to_itemize)
    rec_daf_tax_saving = min(rec_daf_amount, max_daf_deductible) * marg_base

    # Current CSV settings
    daf_on     = c.get('daf_enabled', False)
    daf_amount = c.get('daf_amount', 0)
    daf_year   = c.get('daf_year', c.get('plan_start', TAX_BASE_YEAR))
    daf_use    = c.get('daf_use_amount', 0)
    daf_start  = c.get('daf_use_start', 2027)
    daf_end    = c.get('daf_use_end', 2035)

    write_hdr(ws, r, 1, 'Parameter', DGRAY, WHITE, span=2)
    write_hdr(ws, r, 3, 'Recommended', DGRAY, WHITE)
    write_hdr(ws, r, 4, 'CSV Current', DGRAY, WHITE)
    write_hdr(ws, r, 5, 'Notes', DGRAY, WHITE, span=2); r+=1

    daf_table = [
        ('Toggle',             'TRUE',                str(daf_on),    'Set enabled:TRUE in [DAF][Settings] of CSV'),
        ('Contribution Year',  str(c.get('daf_year', c.get('plan_start', TAX_BASE_YEAR))),                str(daf_year),  'Highest income year; max SALT headroom'),
        ('Contribution Amount', f'${rec_daf_amount:,.0f}', f'${daf_amount:,.0f}',
         f'{rec_daf_years} yrs × ${avg_annual_giving:,.0f}/yr avg; ≤ 60% AGI limit ${max_daf_deductible:,.0f}'),
        ('Est. Tax Savings',   f'${rec_daf_tax_saving:,.0f}', 'N/A',
         f'At {marg_base:.0%} marginal rate; actual depends on final AGI'),
        ('Annual Grant Amount', f'${avg_annual_giving:,.0f}/yr', f'${daf_use:,.0f}/yr',
         'Replace ongoing charitable cash spending from DAF'),
        ('Grant Start Year',   str(opt_year + 1),     str(daf_start), 'Begin distributing year after contribution'),
        ('Grant End Year',     str(opt_year + rec_daf_years), str(daf_end),
         f'Spread over {rec_daf_years} years'),
    ]

    for label, rec_val, csv_val, note in daf_table:
        bg = 'E2EFDA' if rec_val != csv_val and not daf_on else None
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=2)
        write_cell(ws, r, 3, rec_val,  bg='C6EFCE')
        write_cell(ws, r, 4, csv_val,  bg=bg or 'F4F5F7')
        write_cell(ws, r, 5, note, align='left')
        ws.merge_cells(start_row=r, start_column=5, end_row=r, end_column=6)
        r += 1

    if not daf_on:
        r += 1
        write_cell(ws, r, 1,
                   f'ACTION: To activate DAF, add these rows to client_assets.csv under section=DAF, subsection=Settings: '
                   f'enabled=TRUE, contribution_amount={rec_daf_amount:,.0f}, contribution_year=<selected_year>, '
                   f'annual_grant_amount={avg_annual_giving:,.0f}, grant_start_year={opt_year+1}, grant_end_year={opt_year+rec_daf_years}',
                   bg='FFEB9C', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1


    qc('12. Charitable Giving', 'Three vehicles documented; SALT phases shown', True, '')


def build_sheet_tlh(ws, c, rows):
    """Tax-Loss Harvesting — current opportunities and lifetime value/cost."""
    from .. import tlh as _tlh
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'TAX-LOSS HARVESTING', 8)

    policy = str(c.get('tlh_policy', 'off') or 'off')
    r = 3
    write_hdr(ws, r, 1, 'POLICY', NAVY, WHITE, span=6); r += 1
    policy_rows = [
        ('Policy', policy.replace('_', ' ').title()),
        ('Minimum Loss ($)', f"${c.get('tlh_min_loss_dollars', 500):,.0f}"),
        ('Minimum Loss (% of basis)', f"{c.get('tlh_min_loss_pct', 0.05):.1%}"),
        ('Annual Ceiling', 'Unlimited' if not c.get('tlh_annual_ceiling') else f"${c.get('tlh_annual_ceiling', 0):,.0f}"),
        ('Transaction Cost', f"{c.get('tlh_transaction_cost_bps', 2):.0f} bps"),
        ('Fraction Sold Before Step-Up', f"{c.get('tlh_fraction_sold_before_death', 0.5):.0%}"),
    ]
    for label, val in policy_rows:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, val)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
        r += 1
    if policy == 'off':
        r += 1
        write_cell(ws, r, 1,
                   'Harvesting is OFF — the opportunities below are for reference only and do not change '
                   'the projection. Set Withdrawal Policy / Tax-Loss Harvesting / tlh_policy to analyze_only '
                   'or apply to activate.', bg='FFEB9C')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1

    plan_start = int(c.get('plan_start', rows[0]['year'] if rows else 2026))
    first_row = rows[0] if rows else {}
    scan = _tlh.scan_harvest_opportunities(
        c, plan_start,
        ordinary_income=float(first_row.get('taxable_inc', 0) or 0),
        existing_lt_gain=float(first_row.get('ltcg_gain', 0) or 0),
        carryforward_in=0.0,
        annual_return=float(c.get('ret', 0.06) or 0.06),
        years_to_step_up=max(1, int(c.get('h_death_yr', plan_start + 20)) - plan_start),
        fraction_sold_before_death=float(c.get('tlh_fraction_sold_before_death', 0.5) or 0.5),
        ordinary_offset_rate=0.24,
        transaction_cost_bps=float(c.get('tlh_transaction_cost_bps', 2.0) or 0.0),
        min_loss_dollars=float(c.get('tlh_min_loss_dollars', 500.0) or 0.0),
        min_loss_pct=float(c.get('tlh_min_loss_pct', 0.05) or 0.0),
        annual_ceiling=float(c.get('tlh_annual_ceiling', 0.0) or 0.0),
    )

    r += 1
    write_hdr(ws, r, 1, f'CURRENT OPPORTUNITIES ({plan_start})', BLUE, WHITE, span=9); r += 1
    hdrs = ['Account', 'Symbol', 'Term', 'Basis', 'Market Value', 'Loss',
            'Gross Benefit', 'Future Give-Back', 'Net Value', 'Suggested Replacement']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    opps = scan['opportunities']
    if not opps:
        write_cell(ws, r, 1, 'No loss lots currently meet the minimum-loss threshold.', bg=None)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
        r += 1
    else:
        for o in opps:
            write_cell(ws, r, 1, _display_accounts_in_text(o['account'], c))
            write_cell(ws, r, 2, o['symbol'], bold=True)
            write_cell(ws, r, 3, 'LT' if o['long_term'] else 'ST', align='center')
            write_cell(ws, r, 4, o['basis'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 5, o['market_value'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 6, o['loss'], fmt=FMT_DOLLAR, align='right', fg=RED)
            write_cell(ws, r, 7, o['gross_benefit'], fmt=FMT_DOLLAR, align='right', fg=GREEN)
            write_cell(ws, r, 8, o['future_give_back'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 9, o['net_value'], fmt=FMT_DOLLAR, align='right', bold=True)
            write_cell(ws, r, 10, o['replacement'] or '—')
            r += 1
        write_cell(ws, r, 1, 'TOTAL', bold=True, bg=LGRAY)
        for col, key in ((6, 'loss'), (7, 'gross_benefit'), (8, 'future_give_back'), (9, 'net_value')):
            write_cell(ws, r, col, scan['totals'][key], fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        r += 1

    r += 1
    write_cell(ws, r, 1,
               f"Marginal LTCG+NIIT rate applied: {scan['marginal_ltcg_rate']:.1%}. "
               f"Values are lifetime-net-of-cost: Gross Benefit is this year's tax saved (offsetting gains, "
               f"then up to $3,000 of ordinary income, then carryforward). Short-term losses offset short-term "
               f"gains first and long-term losses long-term gains first; the $3,000 uses short-term losses "
               f"first and the carryforward keeps its type (the table below shows the total). This scan sizes a "
               f"loss against long-term gain only. Future Give-Back is the "
               f"present-value tax cost of the replacement's lower basis, reduced for the share of the "
               f"position expected to receive a basis step-up at death instead of being sold.")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=10)
    r += 2

    # ── Lifetime value realized (apply mode only — driven by actual harvests) ──
    write_hdr(ws, r, 1, 'LIFETIME VALUE REALIZED (Apply Mode)', BLUE, WHITE, span=6); r += 1
    hdrs2 = ['Year', 'Harvested Loss', 'Loss Used', 'Carryforward', 'Tax Value', 'Transaction Cost']
    for i, h in enumerate(hdrs2, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    total_tax_value = total_txn_cost = total_harvested = 0.0
    shown_years = 0
    for row in rows:
        harvested = float(row.get('tlh_harvested_loss', 0) or 0)
        if harvested <= 0 and float(row.get('cap_loss_carryforward', 0) or 0) <= 0:
            continue
        write_cell(ws, r, 1, row['year'], align='center')
        write_cell(ws, r, 2, harvested, fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 3, row.get('cap_loss_used', 0), fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 4, row.get('cap_loss_carryforward', 0), fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 5, row.get('tlh_tax_value', 0), fmt=FMT_DOLLAR, align='right', fg=GREEN)
        write_cell(ws, r, 6, row.get('tlh_transaction_cost', 0), fmt=FMT_DOLLAR, align='right')
        total_tax_value += float(row.get('tlh_tax_value', 0) or 0)
        total_txn_cost += float(row.get('tlh_transaction_cost', 0) or 0)
        total_harvested += harvested
        shown_years += 1
        r += 1
    if not shown_years:
        write_cell(ws, r, 1, 'No harvesting activity in the projection (policy is off or no qualifying losses arose).')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1
    else:
        write_cell(ws, r, 1, 'LIFETIME TOTAL', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, total_harvested, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 3, '', bg=LGRAY)
        write_cell(ws, r, 4, '', bg=LGRAY)
        write_cell(ws, r, 5, total_tax_value, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 6, total_txn_cost, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        r += 1
        write_cell(ws, r, 1, f'Net lifetime value: ${total_tax_value - total_txn_cost:,.0f} (Tax Value less Transaction Cost)', bold=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1

    ws.column_dimensions['A'].width = 22
    for col in range(2, 11):
        ws.column_dimensions[get_column_letter(col)].width = 16

    # #209/#210/#212/#228: stable (legacy) name -- _replace_text_refs rewrites
    # this to the live final label once letters are computed for this build.
    qc('12B. Tax-Loss Harvesting', 'Opportunities scanned and lifetime ledger rendered', True,
       f'policy={policy}; opportunities={len(opps)}; years_with_activity={shown_years}')


def build_sheet_gain_harvest(ws, c, rows):
    """0%-Bracket Gain Harvesting — current opportunities and lifetime value."""
    from .. import gain_harvest as _gh
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, '0%-BRACKET GAIN HARVESTING', 8)

    policy = str(c.get('gain_harvest_policy', 'off') or 'off')
    r = 3
    write_hdr(ws, r, 1, 'POLICY', NAVY, WHITE, span=6); r += 1
    policy_rows = [
        ('Policy', policy.replace('_', ' ').title()),
        ('Minimum Gain ($)', f"${c.get('gain_harvest_min_gain_dollars', 500):,.0f}"),
        ('Minimum Gain (% of basis)', f"{c.get('gain_harvest_min_gain_pct', 0.0):.1%}"),
        ('Transaction Cost', f"{c.get('gain_harvest_transaction_cost_bps', 2):.0f} bps"),
    ]
    for label, val in policy_rows:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, val)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=6)
        r += 1
    if policy == 'off':
        r += 1
        write_cell(ws, r, 1,
                   'Harvesting is OFF — the opportunities below are for reference only and do not change '
                   'the projection. Set Withdrawal Policy / Gain Harvesting / gain_harvest_policy to '
                   'analyze_only or apply to activate.', bg='FFEB9C')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1

    plan_start = int(c.get('plan_start', rows[0]['year'] if rows else 2026))
    first_row = rows[0] if rows else {}
    scan = _gh.scan_gain_harvest_opportunities(
        c, plan_start,
        ordinary_income=float(first_row.get('taxable_inc', 0) or 0),
        transaction_cost_bps=float(c.get('gain_harvest_transaction_cost_bps', 2.0) or 0.0),
        min_gain_dollars=float(c.get('gain_harvest_min_gain_dollars', 500.0) or 0.0),
        min_gain_pct=float(c.get('gain_harvest_min_gain_pct', 0.0) or 0.0),
    )

    r += 1
    write_hdr(ws, r, 1, f'CURRENT OPPORTUNITIES ({plan_start})', BLUE, WHITE, span=8); r += 1
    hdrs = ['Account', 'Symbol', 'Term', 'Basis', 'Market Value', 'Gain', 'Transaction Cost', 'Net Value']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    opps = scan['opportunities']
    if not opps:
        write_cell(ws, r, 1, 'No appreciated lots currently fit within the 0%-LTCG-bracket headroom.', bg=None)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
        r += 1
    else:
        for o in opps:
            write_cell(ws, r, 1, _display_accounts_in_text(o['account'], c))
            write_cell(ws, r, 2, o['symbol'], bold=True)
            write_cell(ws, r, 3, 'LT' if o['long_term'] else 'ST', align='center')
            write_cell(ws, r, 4, o['basis'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 5, o['market_value'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 6, o['gain'], fmt=FMT_DOLLAR, align='right', fg=GREEN)
            write_cell(ws, r, 7, o['transaction_cost'], fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 8, o['gain'] - o['transaction_cost'], fmt=FMT_DOLLAR, align='right', bold=True)
            r += 1
        write_cell(ws, r, 1, 'TOTAL', bold=True, bg=LGRAY)
        write_cell(ws, r, 6, scan['totals']['gain'], fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 7, scan['totals']['transaction_cost'], fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 8, scan['totals']['gain'] - scan['totals']['transaction_cost'],
                   fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        r += 1

    r += 1
    write_cell(ws, r, 1,
                f"Headroom this year: ${scan['headroom']:,.0f} (0%-LTCG bracket ceiling of "
                f"${scan['ltcg_0_top_this_year']:,.0f} less ${scan['ordinary_income']:,.0f} of ordinary income). "
                f"Selected lots are smallest-gain-first so the limited headroom fits as much basis step-up as "
                f"possible. Unlike loss harvesting, no replacement security or waiting period is needed — a "
                f"harvested gain can be repurchased in the same security immediately with no wash-sale concern.")
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=8)
    r += 2

    # ── Lifetime value realized (apply mode only — driven by actual harvests) ──
    write_hdr(ws, r, 1, 'LIFETIME VALUE REALIZED (Apply Mode)', BLUE, WHITE, span=4); r += 1
    hdrs2 = ['Year', 'Gain Realized', 'Transaction Cost', 'Net Basis Step-Up']
    for i, h in enumerate(hdrs2, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    total_realized = total_txn_cost = 0.0
    shown_years = 0
    for row in rows:
        realized = float(row.get('gain_harvest_realized', 0) or 0)
        if realized <= 0:
            continue
        cost = float(row.get('gain_harvest_transaction_cost', 0) or 0)
        write_cell(ws, r, 1, row['year'], align='center')
        write_cell(ws, r, 2, realized, fmt=FMT_DOLLAR, align='right', fg=GREEN)
        write_cell(ws, r, 3, cost, fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 4, realized - cost, fmt=FMT_DOLLAR, align='right', bold=True)
        total_realized += realized
        total_txn_cost += cost
        shown_years += 1
        r += 1
    if not shown_years:
        write_cell(ws, r, 1, 'No harvesting activity in the projection (policy is off or no qualifying gains arose).')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        r += 1
    else:
        write_cell(ws, r, 1, 'LIFETIME TOTAL', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, total_realized, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 3, total_txn_cost, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        write_cell(ws, r, 4, total_realized - total_txn_cost, fmt=FMT_DOLLAR, align='right', bold=True, bg=LGRAY)
        r += 1

    ws.column_dimensions['A'].width = 22
    for col in range(2, 9):
        ws.column_dimensions[get_column_letter(col)].width = 16

    # #209/#210/#212/#228: stable (legacy) name -- _replace_text_refs rewrites
    # this to the live final label once letters are computed for this build.
    qc('12C. Gain Harvesting', 'Opportunities scanned and lifetime ledger rendered', True,
       f'policy={policy}; opportunities={len(opps)}; years_with_activity={shown_years}')


def build_sheet_state_residency(ws, c, rows):
    """State Residency Analysis — retirement-income-aware comparison."""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'STATE RESIDENCY ANALYSIS', 10)

    r = 3
    # ── Unmodeled-state caveat ────────────────────────────────────────────────
    # A normal build now fails preflight (core.state_income_tax) rather than
    # reach this sheet with an unmodeled residence_state. This guard is
    # defense-in-depth for any caller that builds this sheet directly (e.g.
    # a test, or a future softer fallback path) — it stops the comparison
    # below from silently presenting Illinois numbers as if they were the
    # client's own state, which is the defect item 1.11 exists to close.
    current_state = c.get('state')
    if current_state and current_state not in STATE_TAX_RULES:
        note = (f"'{current_state}' has no modeled state-tax rules — state tax is only "
                f"modeled for: {', '.join(supported_states())}. The comparison and cost-of-"
                f"living estimate below use Illinois as a stand-in baseline; they do NOT "
                f"reflect {current_state}'s actual rates, retirement-income exemptions, or "
                f"estate tax. Ask for a state-tax rule to be added to model "
                f"{current_state} directly before relying on this sheet.")
        write_cell(ws, r, 1, note, bg='FFF4E5', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
        r += 2

    # ── Aggregate income components over plan horizon ────────────────────────
    total_earned = sum(row.get('state_earned_net', 0) for row in rows)
    total_retirement = sum(row.get('state_retirement', 0) for row in rows)
    total_nonqual = sum(row.get('state_nonqual_ann', 0) for row in rows)
    total_ss = sum(row.get('state_ss_taxable', 0) for row in rows)
    total_invest = sum(row.get('state_investment', 0) for row in rows)
    total_roth_conv = sum(row.get('state_roth_conv', 0) for row in rows)
    total_agi = sum(row.get('agi', 0) for row in rows)
    yrs = max(1, c['plan_end'] - c['plan_start'])

    # ── Section A: Income component breakdown ────────────────────────────────
    write_hdr(ws, r, 1, 'Lifetime Income Components (State Tax Basis)', NAVY, WHITE, span=3); r += 1
    components = [
        ('Earned Income (W-2/S-Corp)', total_earned, 'Taxable in all states with income tax'),
        ('Qualified Retirement Distributions', total_retirement, 'IRA/401k/pension/qualified annuity — exempt in IL'),
        ('Non-Qualified Annuity Income', total_nonqual, 'Personal market annuities — taxable in IL'),
        ('Social Security (fed taxable)', total_ss, 'Exempt in most states'),
        ('Investment Income', total_invest, 'Note interest, capital gains'),
        ('Roth Conversions', total_roth_conv, 'Exempt in IL (retirement distribution)'),
        ('Total AGI', total_agi, ''),
    ]
    for lbl, val, note in components:
        write_cell(ws, r, 1, lbl, bold=(lbl=='Total AGI'))
        write_cell(ws, r, 2, val, fmt=FMT_DOLLAR, bold=(lbl=='Total AGI'))
        if note:
            write_cell(ws, r, 3, note, fg='888888')
        r += 1
    r += 1

    # ── Section B: State comparison (Tax and Expenses) ───────────────────────
    # #255: this table used to show only tax figures, with a separate
    # "Geographic Cost-of-Living Delta" table below it comparing exactly one
    # target state. Merged here into a single Tax and Expenses table so every
    # state gets both its tax burden AND its estimated auto/home-insurance/
    # utilities/maintenance delta in one place.
    #
    # Item 291 (Class 3): the DELTA shown to the reader is computed relative
    # to the household's own state (tgt_col[key] / cur_col[key] below) --
    # that part was already correct before this pass, regardless of which
    # state the raw STATE_COL_FACTORS table happens to use as its internal
    # basis. What was wrong was the DISCLOSURE text, which said "indexed to
    # Illinois = 1.00" unconditionally -- true of the underlying table, but
    # confusing/alienating framing for a non-Illinois household reading a
    # number that IS already relative to their own state. The prose below
    # states the comparison directly (vs. the household's own state) AND
    # discloses that the underlying factor table is Illinois-derived --
    # dropping the disclosure would relabel an Illinois-derived index as
    # neutral, which is the same defect this ticket removes elsewhere.
    # Follow-up recommended (out of scope here per the brief -- sourcing a
    # properly independent regional cost index is its own project, not a
    # line item inside a de-hardcoding pass): once STATE_COL_FACTORS is
    # replaced with real, non-Illinois-anchored data, this disclosure
    # sentence can be dropped.
    current_state = c.get('state', '')
    _abbr = {
        'IL': 'Illinois', 'IN': 'Indiana', 'FL': 'Florida', 'TX': 'Texas',
        'TN': 'Tennessee', 'NC': 'North Carolina', 'AZ': 'Arizona',
        'CO': 'Colorado', 'NV': 'Nevada', 'CA': 'California', 'NY': 'New York',
    }
    def _resolve_state(name):
        if not name:
            return None
        for key in STATE_TAX_RULES:
            if name.lower() == key.lower() or key.lower() in name.lower():
                return key
        return _abbr.get(name.strip().upper())
    cur_key = _resolve_state(current_state)
    cur_col = col_factors(cur_key, STATE_TAX_RULES.get(cur_key)) if cur_key else {
        'auto': 1.0, 'home_ins': 1.0, 'utilities': 1.0, 'maintenance': 1.0,
    }
    expense_baselines = {
        'auto': c.get('current_auto_insurance_annual', 0),
        'home_ins': c.get('current_homeowners_insurance_annual', 0),
        'utilities': c.get('current_home_utilities_annual', 0),
        'maintenance': c.get('current_home_maintenance_annual', 0),
    }

    write_hdr(ws, r, 1, 'Lifetime Tax and Expenses by State', NAVY, WHITE, span=14); r += 1
    _cur_label = cur_key or (current_state or 'your current state')
    write_cell(ws, r, 1,
        f'Tax columns are lifetime totals over the {yrs}-year plan horizon. Expense delta '
        f'columns estimate the ANNUAL change in auto/homeowners insurance, utilities, and '
        f'home maintenance vs. {_cur_label} -- the household\'s own current budgeted amounts, '
        f'e.g. "about 15% less than {_cur_label}" rather than a comparison to any fixed '
        f'baseline. ESTIMATE ONLY — replace with real quotes when available. The underlying '
        f'cost-of-living factor table (STATE_COL_FACTORS) is itself Illinois-derived data; the '
        f'comparison above is computed as a ratio against it, not read from it directly, but the '
        f'source data has not yet been replaced with an independently sourced regional cost '
        f'index. The factors (auto, home insurance, utilities, maintenance) are part of the '
        f'state tax reference data.', fg='888888')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14); r += 1

    hdrs = ['State', 'Income Rate', 'Income Tax', 'Property Tax', 'Sales Tax', 'Estate Tax',
            'Total Tax', 'Tax Delta vs Current', 'Auto Ins. Delta', 'Home Ins. Delta',
            'Utilities Delta', 'Maintenance Delta', 'Total Delta (Tax + Expenses)',
            'Retirement Income Taxed']
    for i, h in enumerate(hdrs, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1

    home_val_avg = c['home_val'] * (1 + c['home_appr']) ** (yrs // 2)
    taxable_spend = sum(row.get('spend_base_yr', 0) for row in rows) * 0.4

    # WI-305 / FIN-006: per-person NY/CO retirement exclusions -- count each
    # row's qualifying living members instead of one household-wide flag.
    def _n_qualifying(row):
        return state_retirement_exclusion_count(
            row.get('h_age', 0), row.get('w_age', 0),
            row.get('h_alive', True), row.get('w_alive', True))
    state_rows = []  # collect all rows, then sort
    for state_name, rules in STATE_TAX_RULES.items():
        # Compute state income tax year-by-year using actual components
        inc_tax = 0
        retirement_taxed = 0
        for row in rows:
            yr_tax = state_income_tax(
                state_name,
                row.get('state_earned_net', 0),
                row.get('state_retirement', 0),
                row.get('state_ss_taxable', 0),
                row.get('state_investment', 0),
                row.get('state_nonqual_ann', 0),
                row.get('state_roth_conv', 0),
                row['year'], _n_qualifying(row), brk_inf=c.get('brk_inf', 0.02))
            inc_tax += yr_tax
            # Track how much retirement income is taxed in this state
            if not rules.get('exempt_retirement'):
                ret_this_yr = row.get('state_retirement', 0) + row.get('state_roth_conv', 0)
                ret_this_yr = max(0, ret_this_yr - rules.get('retirement_exempt_over_65', 0) * _n_qualifying(row))
                retirement_taxed += ret_this_yr

        prop_tax = home_val_avg * rules.get('prop_rate', 0) * yrs
        sales_tax = taxable_spend * rules.get('sales_rate', 0)
        is_current = c.get('state', '') == state_name
        est_tax = 0
        est_tax_not_modeled = False
        # For current state, use the CST-adjusted exemption from the plan
        _estate_exempt = c['il_exempt'] if is_current else rules.get('estate_exempt', 0)
        # Item 291: this quick cross-state comparison's flat 8%-of-excess
        # heuristic was only ever validated against the il_credit_table
        # mechanism (Illinois), so it stays gated to that one state.
        #
        # System review 2026-09-07 (PR #92 follow-up): every OTHER state
        # with a real, non-heuristic calc (currently just New York's
        # 'ny_graduated_cliff', item 3.6) used to fall through to the
        # not-modeled flag below -- a stale gate that predated that
        # mechanism and made this table contradict Sheet 14's own detailed
        # section for the same state (which correctly shows a computed
        # figure). Route those through the shared state_estate_tax()
        # dispatcher instead, same as Sheet 9's key-risks row and Sheet
        # 14's own section above.
        if rules.get('estate_calc') == 'il_credit_table' and rows[-1]['total_nw'] > _estate_exempt:
            excess = rows[-1]['total_nw'] - _estate_exempt
            est_tax = excess * 0.08
        elif rules.get('estate_calc') not in (None, 'none', 'il_credit_table'):
            _gift_addback = max(0.0, float(rows[-1].get('gift_total_last_3yr', 0.0) or 0.0))
            est_tax, _est_status = state_estate_tax(
                state_name, rows[-1]['total_nw'], _estate_exempt, gift_addback=_gift_addback)
            est_tax_not_modeled = (_est_status == 'not_modeled')
        elif rules.get('estate') and rows[-1]['total_nw'] > _estate_exempt:
            est_tax_not_modeled = True
        total = inc_tax + prop_tax + sales_tax + est_tax

        # Geographic cost-of-living expense delta for this state vs. the
        # household's current budgeted amounts (Illinois-indexed factors).
        tgt_col = col_factors(state_name, rules)
        expense_deltas = {}
        annual_expense_delta = 0.0
        for key, baseline in expense_baselines.items():
            factor = (tgt_col[key] / cur_col[key]) if cur_col[key] else 1.0
            annual_delta = baseline * factor - baseline
            expense_deltas[key] = annual_delta * yrs  # lifetime, to match the tax columns' scale
            annual_expense_delta += annual_delta
        lifetime_expense_delta = annual_expense_delta * yrs

        state_rows.append({
            'state_name': state_name, 'rules': rules, 'is_current': is_current,
            'inc_tax': inc_tax, 'prop_tax': prop_tax, 'sales_tax': sales_tax,
            'est_tax': est_tax, 'est_tax_not_modeled': est_tax_not_modeled, 'total': total,
            'retirement_taxed': retirement_taxed,
            'expense_deltas': expense_deltas, 'lifetime_expense_delta': lifetime_expense_delta,
        })

    # Anchor the tax-only baseline to the client's actual current/base state,
    # not to whichever state happens to iterate first in STATE_TAX_RULES.
    base_total = next((r['total'] for r in state_rows if r['is_current']), state_rows[0]['total'])
    for sr in state_rows:
        sr['tax_delta'] = sr['total'] - base_total
        sr['combined_delta'] = sr['tax_delta'] + sr['lifetime_expense_delta']

    # Sort by combined delta descending (biggest overall savings first, current state at top)
    state_rows.sort(key=lambda x: (0 if x['is_current'] else 1, -x['combined_delta']))

    for sr in state_rows:
        rules = sr['rules']
        is_current = sr['is_current']
        bg = 'E2EFDA' if sr['combined_delta'] < -50000 else ('FCE4D6' if sr['combined_delta'] > 50000 else None)
        ed = sr['expense_deltas']

        _state_label = sr['state_name'] + (' *' if sr['est_tax_not_modeled'] else '') + (' (Current)' if is_current else '')
        vals = [
            (_state_label, None),
            (f'{rules["rate"]*100:.1f}%' if rules['rate'] > 0 else 'None', None),
            (sr['inc_tax'], FMT_DOLLAR), (sr['prop_tax'], FMT_DOLLAR), (sr['sales_tax'], FMT_DOLLAR),
            ('Not modeled *' if sr['est_tax_not_modeled'] else sr['est_tax'], None if sr['est_tax_not_modeled'] else FMT_DOLLAR), (sr['total'], FMT_DOLLAR),
            (sr['tax_delta'] if not is_current else 'Baseline', FMT_DOLLAR if not is_current else None),
            (ed['auto'], FMT_DOLLAR), (ed['home_ins'], FMT_DOLLAR),
            (ed['utilities'], FMT_DOLLAR), (ed['maintenance'], FMT_DOLLAR),
            (sr['combined_delta'] if not is_current else 'Baseline', FMT_DOLLAR if not is_current else None),
            (sr['retirement_taxed'] if sr['retirement_taxed'] > 0 else 'Exempt', FMT_DOLLAR if sr['retirement_taxed'] else None),
        ]
        for i, (val, fmt) in enumerate(vals, 1):
            write_cell(ws, r, i, val, fmt=fmt, bg=bg if i in (7, 8, 13) else None,
                       bold=is_current,
                       fg='C00000' if i==14 and isinstance(val,(int,float)) and val>0 else '000000')
        r += 1

    if any(sr['est_tax_not_modeled'] for sr in state_rows):
        write_cell(ws, r, 1,
            '* This state levies a state estate tax that this engine does not yet model (its '
            'mechanism differs from the Illinois credit-table/federal-limit interrelated calculation this '
            'workbook computes). Its estate tax is NOT included in Total Tax or either delta '
            'column above -- both are understated for that row.', fg='C00000')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14); r += 1

    r += 2
    # ── Key insight callout ──────────────────────────────────────────────────
    # Item 291: this must describe the household's ACTUAL resident state, not
    # assume Illinois -- the claim "exempts retirement income" is simply
    # false as written for a state that doesn't (most states in this table
    # tax it; Illinois, Florida, Texas, Tennessee, Nevada, South Dakota, and
    # Wyoming are the exemptors here).
    ret_pct = total_retirement / total_agi * 100 if total_agi > 0 else 0
    _cur_rules = STATE_TAX_RULES.get(cur_key, {}) if cur_key else {}
    _cur_label2 = cur_key or (current_state or 'Your current state')
    if _cur_rules.get('exempt_retirement'):
        write_cell(ws, r, 1,
            f'{_cur_label2} exempts ${total_retirement:,.0f} of retirement income '
            f'({ret_pct:.0f}% of AGI) from state tax. '
            f'Moving to a state that taxes retirement income (e.g. North Carolina) '
            f'would add ~${total_retirement * 0.045:,.0f} in lifetime state income tax.',
            bold=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
        r += 1
        write_cell(ws, r, 1,
            f'Qualified retirement income includes IRA/401k RMDs, pension, qualified annuity '
            f'distributions, and Roth conversions. Non-qualified (Personal market) annuity income '
            f'is taxable even in {_cur_label2}.', fg='888888')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)
    else:
        write_cell(ws, r, 1,
            f'{_cur_label2} taxes qualified retirement income (IRA/401k RMDs, pension, qualified '
            f'annuity distributions, and Roth conversions) -- ${total_retirement:,.0f} '
            f'({ret_pct:.0f}% of AGI) of it is subject to state tax over the plan horizon. '
            f'Moving to a state that exempts retirement income (e.g. Illinois) would avoid '
            f'that state income tax on this income entirely.',
            bold=True)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=14)

    qc('13. State Residency', f'{len(STATE_TAX_RULES)} states compared with retirement-income and expense treatment', True,
       f'retirement={ret_pct:.0f}% of AGI')


def build_sheet_estate_plan(ws, c, rows):
    """Estate & Legacy Plan"""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'ESTATE & LEGACY PLAN', 8)

    yr_first  = next((row for row in rows if row['year']==c['first_death_yr']), rows[-1])
    yr_second = rows[-1]

    r = 3
    write_hdr(ws, r, 1, 'Projected Gross Estate', NAVY, WHITE, span=4); r+=1
    items = [
        (f'At First Death ({c["first_death_yr"]})', yr_first['total_nw']),
        (f'At Second Death ({c["plan_end"]})',       yr_second['total_nw']),
    ]
    for label, val in items:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, val, fmt=FMT_DOLLAR, bold=True)
        r += 1

    # ── Terminal embedded tax & §1014 basis step-up ───────────────────────────
    # Discloses which of the three step-up cases the terminal cap-gain estimate
    # rests on, and the resulting assumed basis, so the after-tax legacy figure
    # and the Roth optimizer's terminal metric are auditable rather than opaque.
    r += 1
    from ..after_tax import estimate_after_tax_terminal_net_worth as _est_after_tax
    _atk = _est_after_tax(c, yr_second)
    _case_labels = {
        'second_death': 'Terminal year IS the second death — full §1014 step-up on the whole estate',
        'first_death': "One member survives the terminal year — decedent's share steps up; survivor's share retains its deferred gain",
        'both_alive': 'Horizon ends with both members alive — no step-up; deferred gain retained in full',
    }
    _case = str(_atk.get('terminal_step_up_case', '') or '')
    write_hdr(ws, r, 1, 'Terminal Embedded Tax & §1014 Basis Step-Up', BLUE, WHITE, span=4); r += 1
    write_cell(ws, r, 1, 'Applicable Step-Up Case', bold=True, bg=LGRAY)
    write_cell(ws, r, 2, _case_labels.get(_case, _case or 'n/a'))
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4); r += 1
    _stepup_rows = [
        ('Gross Embedded Taxable Gain', _atk.get('terminal_taxable_gross_unrealized_gain_est', 0.0), FMT_DOLLAR),
        ('Gain Stepped Up at Death (§1014)', _atk.get('terminal_taxable_stepped_up_gain_est', 0.0), FMT_DOLLAR),
        ('Retained Taxable Gain (after step-up)', _atk.get('terminal_taxable_unrealized_gain_est', 0.0), FMT_DOLLAR),
        ('Assumed Basis at Death (cost + stepped-up gain)', _atk.get('terminal_taxable_basis_est', 0.0), FMT_DOLLAR),
        ('Est. Deferred Cap-Gain Tax on Retained Gain', _atk.get('terminal_deferred_taxable_cap_gain_tax', 0.0), FMT_DOLLAR),
        ('After-Tax Terminal Net Worth', _atk.get('after_tax_terminal_nw', 0.0), FMT_DOLLAR),
        ('Post-Tax Inheritance (after estate tax)', _atk.get('post_tax_inheritance', 0.0), FMT_DOLLAR),
    ]
    for label, val, fmt in _stepup_rows:
        write_cell(ws, r, 1, label)
        write_cell(ws, r, 2, val, fmt=fmt, bold=('After-Tax' in label or 'Post-Tax' in label))
        r += 1
    write_cell(ws, r, 1, 'Note')
    write_cell(ws, r, 2, str(_atk.get('terminal_step_up_note', '') or ''))
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4); r += 2

    # Federal estate tax
    r += 1
    write_hdr(ws, r, 1, 'Federal Estate Tax', BLUE, WHITE, span=4); r+=1
    # Item 4.8 (P11): using lifetime exemption via taxable gifts (amounts
    # above the per-donee annual exclusion) reduces what's left at death —
    # the "unified credit" being unified. lifetime_exemption_used_cumulative
    # is 0 for any plan without a gifting_schedule, so fed_exempt is
    # unchanged from pre-4.8 behavior by default.
    lifetime_exemption_used = float(yr_second.get('lifetime_exemption_used_cumulative', 0.0) or 0.0)
    _second_death_year = int(yr_second.get('year', c.get('plan_end', c.get('plan_start', 0))) or 0)
    fed_exempt_gross = indexed_federal_estate_exemption(
        c['fed_exempt'], c.get('plan_start', _second_death_year), _second_death_year, c.get('brk_inf', 0.02),
        **estate_exemption_dsue_kwargs(c),
    )
    fed_exempt = max(0.0, fed_exempt_gross - lifetime_exemption_used)
    est2 = yr_second['total_nw']
    # W4-09: with portability off the funded CST stays outside the survivor's federal estate.
    _fed_cst_excluded = federal_cst_exclusion(c, yr_second.get('cst_excluded_from_survivor_estate', 0.0))
    fed_estate_tax = max(0, est2 - _fed_cst_excluded - fed_exempt) * 0.40
    write_cell(ws, r, 1, 'Federal Exemption (MFJ, OBBBA)')
    write_cell(ws, r, 2, fed_exempt_gross, fmt=FMT_DOLLAR); r+=1
    write_cell(ws, r, 1, 'Portability')
    write_cell(ws, r, 2, PORTABILITY_ASSUMED_NOTICE)
    ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4); r+=1
    if lifetime_exemption_used > 0:
        write_cell(ws, r, 1, 'Less: Lifetime Exemption Used by Gifting')
        write_cell(ws, r, 2, -lifetime_exemption_used, fmt=FMT_DOLLAR); r+=1
        write_cell(ws, r, 1, 'Federal Exemption Remaining at Second Death', bold=True)
        write_cell(ws, r, 2, fed_exempt, fmt=FMT_DOLLAR, bold=True); r+=1
    write_cell(ws, r, 1, 'Projected Estate at Second Death')
    write_cell(ws, r, 2, est2, fmt=FMT_DOLLAR); r+=1
    if _fed_cst_excluded > 0:
        write_cell(ws, r, 1, 'Less: Credit-Shelter Trust (portability off)')
        write_cell(ws, r, 2, -_fed_cst_excluded, fmt=FMT_DOLLAR); r+=1
    write_cell(ws, r, 1, 'Est. Federal Estate Tax', bold=True)
    write_cell(ws, r, 2, fed_estate_tax, fmt=FMT_DOLLAR, bold=True,
               bg='FCE4D6' if fed_estate_tax > 0 else 'E2EFDA'); r+=1
    if fed_estate_tax > 0:
        write_cell(ws, r, 1, '⚠ ACTION REQUIRED', bold=True, bg='FCE4D6', fg=RED)
        write_cell(ws, r, 2,
                   f'Estate exceeds the ${fed_exempt/1e6:.1f}M federal exemption by '
                   f'${(est2 - _fed_cst_excluded - fed_exempt)/1e6:.1f}M, generating est. ${fed_estate_tax/1e6:.2f}M in federal '
                   'estate tax. Consider: annual gifting, ILIT, charitable bequest, or credit-shelter/QTIP trust.'); r+=1
        ws.merge_cells(start_row=r-1, start_column=2, end_row=r-1, end_column=4)
    else:
        write_cell(ws, r, 1, 'Note')
        write_cell(ws, r, 2, f'Estate below ${fed_exempt/1e6:.1f}M exemption — no federal tax likely'); r+=1
    r += 1

    # State estate tax -- dispatched by the resident state's estate_calc
    # mechanism (item 291), not hardcoded to Illinois. Three cases, and the
    # section always prints SOMETHING rather than silently vanishing for a
    # non-IL household (item 3.1's original defect: it showed Illinois's
    # numbers regardless of residence; the fix must not overcorrect into
    # showing nothing at all for other states).
    _resident_state = str(c.get('state', '') or '')
    # Always defined (0.0 default) regardless of which branch below runs --
    # the qc() audit line near this sheet's end reports it unconditionally,
    # and previously relied on the IL-only code path always having set it,
    # which was itself latent-broken for any non-IL resident (NameError,
    # simply never exercised by a test that reached this line with one).
    il_tax = 0.0
    # A funded Credit Shelter Trust bypasses
    # the survivor's estate for state-tax purposes (see the CST section
    # below), so the same reduction the projection's own objective function
    # applies (deterministic_engine._estate_tax_for_row: state_taxable =
    # row_total - row_cst) must be applied here too. Without it, this
    # headline number showed the state cliff/interrelated tax on the FULL
    # second-death estate even when hundreds of thousands (or millions) of
    # dollars were already excluded from that estate by a funded trust --
    # disagreeing with the CST section's own "Projected IL Tax Saved" figure
    # a few rows down, which already accounts for the shelter.
    _cst_shelter_at_second_death = max(0.0, float(yr_second.get('cst_excluded_from_survivor_estate', 0.0) or 0.0))
    _state_taxable_estate = max(0.0, est2 - _cst_shelter_at_second_death)
    if c['model_state_est']:
        # Item 3.6 (F5): resolved_state_estate_exemption corrects the shipped
        # $4M (Illinois's own exemption) default for a non-Illinois resident
        # state to that state's real statutory exemption instead -- without
        # it, a New York household that never touched state_estate_exemption
        # would show Illinois's $4M as their "NY Exemption" here.
        _state_exempt_configured = resolved_state_estate_exemption(_resident_state, float(c.get('il_exempt', 0.0) or 0.0))
        # Item 3.6 (F5): New York's 3-year gift add-back (harmless for any
        # other state's calc branch, which ignores gift_addback). Taxable
        # base is _state_taxable_estate (est2 net of the CST shelter, see
        # the CST-reduction fix documented above this if-block) -- the gift
        # add-back is a separate, additive adjustment state_estate_tax's own
        # NY branch applies on top of that base, not a replacement for it.
        _gift_addback = max(0.0, float(yr_second.get('gift_total_last_3yr', 0.0) or 0.0))
        _tax, _status = state_estate_tax(_resident_state, _state_taxable_estate, _state_exempt_configured, gift_addback=_gift_addback)
        il_tax = _tax
        if _status == 'computed':
            write_hdr(ws, r, 1, f'{_resident_state} Estate Tax (At Second Death)', ORANGE, WHITE, span=4); r+=1
            il_exempt = _state_exempt_configured
            il_excess = max(0, _state_taxable_estate - il_exempt)
            _mechanism_note = (
                'Calculation uses the IL cliff/interrelated structure, not a tax-on-excess shortcut.'
                if _resident_state == 'Illinois' else
                'Calculation uses the graduated NY estate rate table with the 105%-of-exemption cliff '
                '(no exclusion at all once the estate reaches 105% of the exemption) and adds back gifts '
                'made within 3 years of death, not a tax-on-excess shortcut.'
                if _resident_state == 'New York' else
                'Calculation uses the modeled cliff/interrelated structure for this state, not a tax-on-excess shortcut.'
            )
            write_cell(ws, r, 1, f'{_resident_state} Exemption'); write_cell(ws, r, 2, il_exempt, fmt=FMT_DOLLAR); r+=1
            if _cst_shelter_at_second_death > 0:
                write_cell(ws, r, 1, 'Projected Estate at Second Death'); write_cell(ws, r, 2, est2, fmt=FMT_DOLLAR); r+=1
                write_cell(ws, r, 1, 'Less: Sheltered by Funded Credit Shelter Trust')
                write_cell(ws, r, 2, -_cst_shelter_at_second_death, fmt=FMT_DOLLAR); r+=1
                write_cell(ws, r, 1, f'{_resident_state}-Taxable Estate (after CST)', bold=True)
                write_cell(ws, r, 2, _state_taxable_estate, fmt=FMT_DOLLAR, bold=True); r+=1
            if _resident_state == 'New York' and _gift_addback > 0:
                write_cell(ws, r, 1, 'Gifts Added Back (3-Year Look-Back)'); write_cell(ws, r, 2, _gift_addback, fmt=FMT_DOLLAR); r+=1
            write_cell(ws, r, 1, f'Estate over {_resident_state} Exemption'); write_cell(ws, r, 2, il_excess, fmt=FMT_DOLLAR); r+=1
            write_cell(ws, r, 1, f'Est. {_resident_state} Estate Tax (cliff/interrelated calc)', bold=True)
            write_cell(ws, r, 2, _tax, fmt=FMT_DOLLAR, bold=True,
                       bg='FCE4D6' if _tax>0 else 'E2EFDA'); r+=1
            if _tax > 0:
                write_cell(ws, r, 1, '⚠ ACTION REQUIRED', bold=True, bg='FCE4D6', fg=RED)
                write_cell(ws, r, 2,
                           f'Estate may exceed ${il_exempt/1e6:.2f}M {_resident_state} exemption. Consider: annual gifting, ILIT, '
                           f'charitable bequest, or credit-shelter/QTIP trust. {_mechanism_note}',
                           bg='FCE4D6'); r+=2
        elif _status == 'none':
            write_hdr(ws, r, 1, 'State Estate Tax (At Second Death)', ORANGE, WHITE, span=4); r+=1
            write_cell(ws, r, 1, 'Note')
            write_cell(ws, r, 2, f'{_resident_state or "This state"} does not levy a state estate tax.'); r+=2
        else:
            # 'not_modeled' (a real tax this engine cannot yet compute) or
            # 'unrecognized' (state not in STATE_TAX_RULES at all) -- both
            # must say so explicitly rather than silently showing $0 as if
            # it were a computed figure.
            write_hdr(ws, r, 1, 'State Estate Tax (At Second Death)', ORANGE, WHITE, span=4); r+=1
            write_cell(ws, r, 1, '⚠ NOT MODELED', bold=True, bg='FFF4E5', fg=RED)
            write_cell(ws, r, 2,
                       f'{_resident_state or "This state"} is not modeled by this engine for state estate tax. '
                       'If this state levies one, it is NOT included in any figure on this workbook -- consult a '
                       'local estate attorney for an accurate estimate.',
                       bg='FFF4E5'); r+=2

    # Gifting
    write_hdr(ws, r, 1, 'Gifting Strategy', NAVY, WHITE, span=4); r+=1
    gift_items = [
        ('Annual Exclusion per Donee', f'${c["gift_excl"]:,} per recipient (tax reference year, indexed)'),
        ('Trust Type', c['trust_type'].title()),
        ('Step-Up in Basis', 'Non-retirement assets (Trust, home, autos) receive step-up at death; '
                             'IRAs/401k do NOT — heirs pay ordinary income'),
        ('Recommended Actions', 'Max annual gifts; consider Roth conversions to reduce taxable IRA '
                                'inherited by heirs; review beneficiary designations annually'),
    ]
    for label, detail in gift_items:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, detail); ws.merge_cells(start_row=r,start_column=2,end_row=r,end_column=4)
        r += 1

    # ── Item 4.8 (P11): real gifting schedule, if one is configured ──────────
    gifting_schedule = c.get('gifting_schedule') or []
    if gifting_schedule:
        r += 1
        write_hdr(ws, r, 1, 'Configured Gifting Schedule (Modeled — Reduces Funding Account + Estate Base)', GREEN, WHITE, span=4); r += 1
        write_hdr(ws, r, 1, 'Gift', DGRAY, WHITE)
        write_hdr(ws, r, 2, 'Funding Account', DGRAY, WHITE)
        write_hdr(ws, r, 3, 'Annual $/Donee × Donees', DGRAY, WHITE)
        write_hdr(ws, r, 4, 'Active Years', DGRAY, WHITE)
        r += 1
        for g in gifting_schedule:
            write_cell(ws, r, 1, g.get('name', ''), bold=True, bg=LGRAY)
            write_cell(ws, r, 2, g.get('funding_account', ''))
            write_cell(ws, r, 3, f"${g.get('annual_amount_per_donee', 0):,.0f} × {g.get('donee_count', 1)}"
                                 + (' (appreciated asset — carries over basis, no step-up)' if g.get('is_appreciated_asset') else ''))
            _end = g.get('end_year', 0)
            write_cell(ws, r, 4, f"{g.get('start_year', 0)}–{_end if _end else 'plan end'}")
            r += 1
        lifetime_total_gifted = sum(float(row.get('gift_total_yr', 0.0) or 0.0) for row in rows)
        write_cell(ws, r, 1, 'Lifetime Total Gifted (Modeled)', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, lifetime_total_gifted, fmt=FMT_DOLLAR, bold=True)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=2); r += 1
        write_cell(ws, r, 1, 'Lifetime Exemption Used (Modeled)', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, lifetime_exemption_used, fmt=FMT_DOLLAR, bold=True); r += 1
        write_cell(ws, r, 1,
                   'Gifted dollars leave the funding account directly (reducing the projected estate base) as '
                   'soon as they are gifted — they are not routed through spending. Amounts above the annual '
                   'exclusion per donee consume federal lifetime exemption, reducing what remains available at '
                   'the second death (reflected in the Federal Estate Tax section above). Gifted appreciated-'
                   'asset amounts carry over the donor\'s original cost basis rather than stepping up — this '
                   'workbook does not model the recipient\'s own eventual capital-gain tax.', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        ws.row_dimensions[r].height = 44
        r += 1

    # ── QTIP Trust ────────────────────────────────────────────────────────────
    r += 1
    qtip_on = c.get('qtip_enabled', False)
    qtip_bg = 'E2EFDA' if qtip_on else 'F4F5F7'
    write_hdr(ws, r, 1, f'QTIP Trust  [{"ENABLED" if qtip_on else "DISABLED — add enabled:TRUE to CSV"}]',
              bg='2D6A4F' if qtip_on else DGRAY, span=4); r += 1
    qtip_rows = [
        ('Status',         'ENABLED — QTIP trust in place' if qtip_on else 'DISABLED — consider enabling'),
        ('Funding Amount', f'${c.get("qtip_amount",0):,.0f}' if c.get("qtip_amount",0) else 'All remaining marital assets'),
        ('Purpose',        'Qualifies for unlimited marital deduction; surviving spouse receives all income; '
                           'executor controls remainder beneficiaries'),
        ('Manages Annuity','YES — annuity income flows to QTIP trustee after first death'
                           if c.get("qtip_manages_annuity", True) else 'NO'),
        ('Tax Effect',     "Defers estate tax on marital share to second death; QTIP assets included in survivor's gross estate"),
        ('Key Requirement','Executor must file QTIP election on Form 706 by estate tax return due date'),
        ('Cost',           '$3,000–$5,000 drafting; $1,000–$2,000/yr admin'),
    ]
    for label, detail in qtip_rows:
        write_cell(ws, r, 1, label, bold=True, bg=qtip_bg)
        write_cell(ws, r, 2, detail, bg=qtip_bg)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        r += 1

    # ── Credit Shelter Trust ──────────────────────────────────────────────────
    r += 1
    cs_on  = c.get('cs_enabled', True)
    cs_bg  = 'E2EFDA' if cs_on else 'F4F5F7'
    # Shared with the Executive Summary's recommendation row via summary_figures,
    # so the flagship page and this sheet cannot report different numbers.
    il_exempt = c['il_exempt']
    # require_enabled=False so the block still quantifies the trust when it is
    # configured off -- that is exactly the case a reader needs the number for.
    _cst_figures = summary_figures.credit_shelter_trust_savings(c, rows, require_enabled=False)
    if _cst_figures:
        cst_cap = _cst_figures['shelter_cap']
        cs_amt = _cst_figures['funding_amount']
        cs_tax_saved = _cst_figures['tax_saved']
    else:
        cst_cap = c.get('il_cst_shelter_cap', il_exempt)
        cs_amt = c.get('cs_amount', cst_cap)
        # No fabricated fallback rate here any more (finding F2): when the
        # shared figure declines to produce a number, this sheet says so.
        cs_tax_saved = None
    if cs_tax_saved is not None:
        _saved_detail = (f'~${cs_tax_saved:,.0f} — the difference between the projected state estate tax on the '
                         f'${_cst_figures["projected_estate"]:,.0f} second-death estate with and without the trust '
                         f'(${_cst_figures["estate_tax_without_cst"]:,.0f} vs ${_cst_figures["estate_tax_with_cst"]:,.0f}); '
                         f'{_cst_figures["avg_rate"]:.1%} effective rate on the ${cs_amt:,.0f} bypass amount')
        _rec_detail = f'STRONGLY RECOMMENDED — potential ${cs_tax_saved:,.0f} IL estate tax savings'
    elif _cst_figures:
        _saved_detail = (f'$0 at current projections — the ${_cst_figures["projected_estate"]:,.0f} second-death '
                         f'estate does not clear the ${il_exempt:,.0f} state exemption. The trust still preserves '
                         f'the first decedent\'s exemption, which Illinois does not make portable.')
        _rec_detail = ('Worth having — the estate is close enough to the exemption that ordinary growth crosses it, '
                       'but no tax is sheltered at the currently projected estate value.')
    else:
        _saved_detail = ('Not quantified for this household — the projected second-death estate is well below the '
                         'state exemption, or this state\'s estate tax is not modeled by this engine.')
        _rec_detail = 'Reviewed — not material at the projected estate value.'
    write_hdr(ws, r, 1, f'Credit Shelter Trust (Bypass Trust)  [{"ENABLED" if cs_on else "DISABLED"}]',
              bg='375623' if cs_on else DGRAY, span=4); r += 1
    cs_rows = [
        ('Status',                  'ENABLED — Credit Shelter Trust in place' if cs_on else 'DISABLED'),
        ('Funding Amount',          f'${cs_amt:,.0f} (up to the ${cst_cap:,.0f} CST shelter cap)'),
        ('Purpose',                 f'Assets bypass survivor estate for IL purposes, on top of (not instead of) the survivor\'s own separate ${il_exempt:,.0f} IL exemption applied later.'),
        ('Projected IL Tax Saved',  _saved_detail),
        ('Mechanism',               'First-to-die funds trust up to IL exemption; survivor has limited access (income, HEMS); '
                                    'remainder passes to heirs free of IL estate tax'),
        ('Federal Effect',          'No federal benefit (OBBBA $30M exemption covers this estate); pure IL tax play'),
        ('Portability',             'Illinois has NO portability — unused exemption at first death is LOST without this trust'),
        ('Cost',                    '$3,000–$5,000 drafting; trustee fees ~0.5%/yr on trust assets'),
        ('Recommendation',          _rec_detail),
    ]
    for label, detail in cs_rows:
        is_rec = 'STRONGLY' in detail
        bg = 'C6EFCE' if is_rec else cs_bg
        write_cell(ws, r, 1, label, bold=True, bg=bg)
        write_cell(ws, r, 2, detail, bg=bg, bold=is_rec)
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        r += 1

    # ── Beneficiary & Titling Audit (item 4.7 / P8) ──────────────────────────
    r += 1
    from ..planning_engines import beneficiary_titling_audit as _bt_audit
    findings = _bt_audit(c)
    write_hdr(ws, r, 1, 'Beneficiary & Titling Audit', ORANGE, WHITE, span=4); r += 1
    write_cell(ws, r, 1,
               'Review prompts drawn from account_titling data on file (Account Titling section, '
               'client_assets.csv) — questions to raise with the client, not verdicts. An account with '
               'no titling/beneficiary data on file produces no prompt here; it simply has not been '
               'reviewed yet.', bg='F4F5F7', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    ws.row_dimensions[r].height = 30
    r += 2
    if not findings:
        write_cell(ws, r, 1, 'No account_titling data on file, or no review prompts triggered for the data on file.', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        r += 1
    else:
        write_hdr(ws, r, 1, 'Account', DGRAY, WHITE)
        write_hdr(ws, r, 2, 'Flag', DGRAY, WHITE)
        write_hdr(ws, r, 3, 'Review Prompt', DGRAY, WHITE, span=2)
        r += 1
        for _aid, _label, _flag, _prompt in findings:
            write_cell(ws, r, 1, _label, bold=True, bg=LGRAY)
            write_cell(ws, r, 2, _flag.replace('_', ' ').title())
            write_cell(ws, r, 3, _prompt, align='left')
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=4)
            ws.row_dimensions[r].height = 30
            r += 1
    r += 1

    # ── Per-Beneficiary 10-Year Drawdown (item 4.9 / P5 phase 2) ─────────────
    from ..after_tax import per_beneficiary_ten_year_drawdown as _pb_drawdown
    drawdown = _pb_drawdown(c, rows)
    write_hdr(ws, r, 1, 'Per-Beneficiary 10-Year Drawdown (SCENARIO SENSITIVITY — NOT A PREDICTION)', ORANGE, WHITE, span=4); r += 1
    write_cell(ws, r, 1,
               'Projects how each named beneficiary\'s inherited account would be drawn down over the SECURE '
               f'Act 10-year window, assuming the {drawdown.get("heir_filing_status", "Single")} filing status '
               'configured for heir scoring above and a simplified no-growth (or, where the decedent had '
               'already reached their Required Beginning Date, an approximated declining-divisor RMD) '
               'schedule — not the real IRS Single Life Expectancy Table. This is a sensitivity illustration '
               'for discussion, not a forecast of what any beneficiary will actually owe.', bg='FFF4E5', align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
    ws.row_dimensions[r].height = 44
    r += 2
    if not drawdown.get('available'):
        write_cell(ws, r, 1,
                   f"Not available — {drawdown.get('reason', 'insufficient data on file')}. Requires both a "
                   "configured second death (Household ages/mortality) and account_titling primary-beneficiary "
                   "data (item 4.7, Account Titling section).", align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        r += 1
    else:
        write_cell(ws, r, 1, 'Second Death Year', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, drawdown['second_death_year']); r += 1
        write_cell(ws, r, 1, 'Decedent Had Reached RMD Age', bold=True, bg=LGRAY)
        write_cell(ws, r, 2, 'Yes' if drawdown['decedent_reached_rbd'] else 'No'); r += 1
        r += 1
        write_hdr(ws, r, 1, 'Beneficiary', DGRAY, WHITE)
        write_hdr(ws, r, 2, 'Inherited Accounts', DGRAY, WHITE)
        write_hdr(ws, r, 3, 'Gross Terminal Balance', DGRAY, WHITE)
        write_hdr(ws, r, 4, 'Est. After-Tax Total', DGRAY, WHITE)
        r += 1
        # Item 3.3 (F4): an account whose stretch schedule is no longer the
        # 10-year rule (an eligible-designated-beneficiary class, explicit or
        # inferred from qss_dependent) is a CORRECTION to a previously
        # legally-wrong assumption, not a change to suppress -- the review's
        # own acceptance criterion for this item. Surface it per account
        # rather than silently changing the after-tax total with no note.
        _edb_notes = []
        for entry in drawdown['beneficiaries']:
            for acct in entry['accounts']:
                if acct['beneficiary_class'] != 'DESIGNATED':
                    _origin = 'inferred from survivor_has_dependent' if acct.get('class_was_inferred') else 'entered in Account Titling'
                    _edb_notes.append(
                        f"{acct['label']} ({entry['beneficiary']}): {acct['beneficiary_class'].replace('_', ' ').title()} "
                        f"({_origin}) -- own life-expectancy stretch, not the 10-year rule."
                    )
        if _edb_notes:
            write_cell(ws, r, 1,
                       'CORRECTION, not a suppressed change: ' + ' | '.join(_edb_notes),
                       bg='FFF3CD', align='left')
            ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
            ws.row_dimensions[r].height = 16 * max(1, len(_edb_notes))
            r += 1
        for entry in drawdown['beneficiaries']:
            write_cell(ws, r, 1, entry['beneficiary'], bold=True, bg=LGRAY)
            write_cell(ws, r, 2, ', '.join(a['label'] for a in entry['accounts']))
            write_cell(ws, r, 3, entry['gross_total'], fmt=FMT_DOLLAR)
            write_cell(ws, r, 4, entry['after_tax_total'], fmt=FMT_DOLLAR, bold=True)
            r += 1
    r += 1

    _cs_saved_note = f"~${cs_tax_saved:,.0f}" if cs_tax_saved is not None else "not material at current projections"
    qc('14. Estate Plan', 'Federal/IL tax, QTIP, Credit Shelter documented', True,
       f"State est. tax: ${il_tax:,.0f}, CS saves {_cs_saved_note}, "
       f"{len(findings)} beneficiary/titling review prompt(s), "
       f"per-beneficiary drawdown {'available' if drawdown.get('available') else 'not available'}")




_HOUSING_AXIS_LABELS = {
    'sale_year': 'Current-home sale year',
    'step1': 'Housing Step 1 (type / year)',
    'step2': 'Housing Step 2 (type / year)',
}


def build_sheet_housing_comparison(ws, c, rows):
    """Housing Comparison (Slice 4, H11) -- the full three-axis
    coordinate-descent sweep of §4 of the 2026-09-09 housing-estimate design:
    a recommended-trajectory block, the refine pass's real-Monte-Carlo
    candidates ranked, and one deterministic sensitivity mini-table per axis.

    Replaces Slice 3's 2-row "configured vs. opposite type" table in place --
    same sheet, same registry entry, same signature (see
    ``housing_comparison.py``'s module docstring for the search itself)."""
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'HOUSING TRAJECTORY COMPARISON', 13)

    from ..housing_comparison import (
        AXES as _AXES,
        describe_sale_year,
        describe_trajectory_step,
        sweep_housing_trajectories,
    )

    r = 3
    sweep = sweep_housing_trajectories(c, rows)
    if sweep is None:
        write_cell(ws, r, 1,
                   'No Step 1 housing change (Housing > next_step_1) is configured -- nothing to compare.',
                   bg='FFF4E5', align='left')
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=13)
        qc('38. Housing Comparison', 'No Step 1 housing change configured', True, 'nothing to compare')
        return None

    def _traj_cells(traj):
        return (describe_sale_year(traj.sale_year),
                describe_trajectory_step(traj.step1),
                describe_trajectory_step(traj.step2))

    configured = sweep['configured']
    best = sweep['recommended']
    best_traj = best['trajectory']
    winning_order = sweep['winning_order']
    order_label = ' -> '.join(_HOUSING_AXIS_LABELS[a].split(' (')[0] for a in winning_order['order'])

    write_hdr(ws, r, 1, 'Recommended housing trajectory from a two-ordering coordinate-descent sweep', NAVY, WHITE, span=13); r += 1
    _cfg_sale, _cfg_s1, _cfg_s2 = _traj_cells(configured)
    _best_sale, _best_s1, _best_s2 = _traj_cells(best_traj)
    summary = [
        ('Recommended Current-Home Sale Year', _best_sale,
         f'Highest-scoring trajectory (LCV -- PV of lifetime spending plus PV of after-tax terminal transfer) among the '
         f'{len(sweep["refine_candidates"])} refine-pass candidates meeting the essential-funding feasibility gate.'),
        ('Recommended Housing Step 1', _best_s1,
         f'Coarse pass: {sweep["deterministic_calls"]} deterministic projections across the three axes, run from two '
         f'axis orderings; the better trajectory ({order_label}) was kept and refined.'),
        ('Recommended Housing Step 2', _best_s2,
         'Axis (c) collapses to a single "no second move" candidate when no Housing Step 2 is configured.'
         if not sweep['step2_configured'] else
         'Step 2 is swept over the same type x year shape as Step 1.'),
        ('Currently Configured Trajectory', f'{_cfg_sale} / {_cfg_s1} / {_cfg_s2}',
         'Sale year / Step 1 / Step 2 exactly as entered -- the one grid point priced with the real entered dollars.'),
        ('Best vs Configured LCV', best.get('delta_lcv', 0.0),
         'Positive means the recommended trajectory improves Lifetime Consumption-and-Transfer Value versus the configured plan.'),
        ('Equity at Plan End', best.get('equity_at_plan_end', 0.0),
         'Current-home plus next-housing equity in the final projection year -- the housing-specific figure that most '
         'directly explains why one trajectory beats another despite a higher monthly cost.'),
    ]
    if sweep['all_infeasible']:
        summary.append((
            'Feasibility Gate', 'Not met by any candidate',
            'No refine-pass trajectory reached the essential-spending funding probability floor -- the recommendation '
            'above is the best-scoring trajectory anyway (feasibility could not gate the choice).',
        ))
    for label, value, note in summary:
        write_cell(ws, r, 1, label, bold=True, bg=LGRAY)
        write_cell(ws, r, 2, value, fmt=FMT_DOLLAR if isinstance(value, (int, float)) else None)
        write_cell(ws, r, 3, note)
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=13)
        r += 1

    r += 2
    write_hdr(ws, r, 1, 'Refine pass -- Monte Carlo ranking of the winning trajectory and its neighbourhood', NAVY, WHITE, span=13); r += 1
    write_cell(
        ws, r, 1,
        f'Score (0-100) ranks these {len(sweep["refine_candidates"])} trajectories relative to each other (100 = best in this set). '
        'Objective Value is a present-value scoring unit (PV of lifetime spending plus PV of after-tax terminal transfer) -- the same '
        'convention "10. Social Security" ranks its claim-age pairs by, so the two sheets\' Objective Values are on the same scale. It is '
        'deliberately a different convention than the displayed LCV column (nominal lifetime spending plus Post-Tax Inheritance), so the two '
        'are not comparable dollar-for-dollar. The Recommended row above is chosen only from trajectories whose modeled essential-spending '
        'funding probability clears a feasibility floor; other trajectories still appear here, ranked, for comparison.',
        align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=13)
    ws.row_dimensions[r].height = 40
    r += 1

    headers = ['Rank', 'Sale Year', 'Step 1 (Type / Year)', 'Step 2 (Type / Year)', 'Score (0-100)',
               'Objective Value', 'After-Tax Terminal NW', 'Lifetime Consumption-and-Transfer Value (LCV)', 'Δ Lifetime Value (LCV)', 'NPV of Future Taxes',
               'Equity at Plan End', 'Feasibility Gate Met', 'Worst-Case Ending Wealth (5th %ile)']
    for i, h in enumerate(headers, 1):
        write_hdr(ws, r, i, h, DGRAY, WHITE)
    r += 1
    for rank, cand in enumerate(sweep['refine_candidates'], 1):
        sale, s1, s2 = _traj_cells(cand['trajectory'])
        vals = [rank, sale, s1, s2, cand['rank_score'], cand['objective_value'],
                cand['after_tax_terminal_nw'], cand['lcv'], cand['delta_lcv'],
                cand['npv_future_taxes'], cand['equity_at_plan_end'],
                'Yes' if cand['feasibility_gate_met'] else 'No', cand.get('mc_p5_terminal_nw')]
        bg = 'E2EFDA' if rank == 1 else ('F4F5F7' if cand['trajectory'] == configured else None)
        for i, v in enumerate(vals, 1):
            write_cell(ws, r, i, v, fmt=FMT_DOLLAR if isinstance(v, float) else None, bg=bg)
        r += 1

    r += 2
    write_hdr(ws, r, 1, 'Per-axis sensitivity of the coarse pass (deterministic, no Monte Carlo)', NAVY, WHITE, span=13); r += 1
    write_cell(
        ws, r, 1,
        'One table per axis, showing every point the winning axis ordering actually visited on that axis and the deterministic '
        'Objective Value it scored. These are the coarse pass\'s own already-computed numbers -- nothing extra was run for them -- '
        'so the other two axes are held at the values they had at THAT stage of the descent, which for the last axis swept is the '
        'winning trajectory itself and for earlier axes is the descent\'s running best at that point. Read them as "here is the full '
        'range considered on each axis," not as a joint ranking.',
        align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=13)
    ws.row_dimensions[r].height = 40
    r += 1
    for axis in _AXES:
        candidates = winning_order['axis_candidates'].get(axis) or []
        write_cell(ws, r, 1, _HOUSING_AXIS_LABELS[axis], bold=True, bg=LGRAY)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        r += 1
        write_hdr(ws, r, 1, 'Axis point', DGRAY, WHITE)
        write_hdr(ws, r, 2, 'Objective Value (deterministic)', DGRAY, WHITE)
        r += 1
        # Displayed in axis order (not score order) so the reader sees the
        # shape of the axis; run_sweep returns them best-first.
        by_value = {x['value']: x for x in candidates}
        best_axis_value = candidates[0]['value'] if candidates else None
        for value in sweep['axes'][axis]:
            entry = by_value.get(value)
            if entry is None:
                continue
            label = describe_sale_year(value) if axis == 'sale_year' else describe_trajectory_step(value)
            is_best = value == best_axis_value
            write_cell(ws, r, 1, label, bold=is_best, bg='E2EFDA' if is_best else None)
            write_cell(ws, r, 2, entry['objective_value'], fmt=FMT_DOLLAR, bold=is_best,
                       bg='E2EFDA' if is_best else None)
            r += 1
        r += 1

    write_hdr(ws, r, 1, 'How this sheet was computed', NAVY, WHITE, span=13); r += 1
    write_cell(
        ws, r, 1,
        'Methodology: this is a COORDINATE-DESCENT search, not an exhaustive joint one. The full cross-product of the three axes '
        '(current-home sale year, Housing Step 1 type x year, Housing Step 2 type x year) is on the order of 1,568 trajectories, far too '
        'many to project. Instead one axis at a time was swept with the other two held at the running best, deterministically and with no '
        f'Monte Carlo ({sweep["deterministic_calls"]} projections). That whole coarse pass was run TWICE, from two different axis orderings '
        f'(sale year first, and Step 1 first), and the better-scoring of the two resulting trajectories was kept -- here, the '
        f'"{order_label}" ordering. Only that survivor and its immediate neighbourhood (one step on each axis) were then re-scored with real '
        f'Monte Carlo ({sweep["mc_calls"]} runs). Two orderings reduce, but do not eliminate, the risk that a joint optimum no single-axis '
        'move would reach was missed.\n'
        'Real vs. modeled dollars, per grid point: ONLY the point matching the household\'s exact configured (sale year, Step 1, Step 2) '
        'combination uses their real entered purchase price / rent and operating costs end-to-end. Every other point on this sheet -- '
        'including the points the coarse pass visited and discarded -- has its price, rent, taxes, insurance, utilities and maintenance '
        'SYNTHESIZED from state/city/population averages translated into that candidate year\'s dollars, because a saved step\'s parsed '
        'price is a flat figure for its own configured year and would be stale at any other year. Location and dwelling characteristics '
        'are held at whatever was entered for each step; they are not swept in this version.',
        align='left')
    ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=13)
    ws.row_dimensions[r].height = 120
    r += 1

    qc('38. Housing Comparison', 'Three-axis coordinate-descent housing sweep scored', True,
       f'{sweep["deterministic_calls"]} deterministic + {sweep["mc_calls"]} Monte Carlo trajectories, '
       f'winning ordering {order_label}')
    # Returned for the same reason build_sheet_social_security returns its own sweep result:
    # tests read the scored candidates directly rather than parsing cells.
    return sweep


__all__ = ['build_sheet_retirement_strategy', 'build_sheet_social_security', 'build_sheet_roth_conversion', 'build_sheet_charitable_giving', 'build_sheet_state_residency', 'build_sheet_estate_plan',
           'build_sheet_housing_comparison']
