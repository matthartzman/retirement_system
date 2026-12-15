from .workbook_common import (
    Alignment,
    DGRAY,
    FINAL_SHEET_RENAMES,
    FMT_DOLLAR,
    FMT_INT,
    FMT_PCT,
    Font,
    LGRAY,
    NAVY,
    OPTIONAL_MODULE_SHEETS,
    ORANGE,
    PRICE_CACHE,
    PatternFill,
    QC_CHECKS,
    RED,
    SECTION_COLOR,
    V5_LAYOUT,
    WHITE,
    WORKBOOK_SECTION_LAYOUT,
    Workbook,
    _rename_final_sheets,
    _replace_text_refs,
    apply_numeric_centering,
    apply_template_layout,
    body_font,
    copy,
    datetime,
    get_column_letter,
    input_style,
    load_active_config,
    minimize_row_heights,
    module_enabled,
    optimize_workbook_layout,
    prepare_config_from_sectioned_data,
    pricing_diagnostics,
    qc,
    refresh_final_sheet_renames,
    run_projection_artifacts,
    sanitize_id,
    section_title,
    sheet_topic,
    thin_border,
    widen_overflowing_number_columns,
    workspace_input_dir,
    workspace_output_dir,
    write_cell,
    write_formula,
    write_hdr,
    report_pricing_diagnostics,
)
from .sheets_summary_builder import build_sheet_executive_summary, build_sheet_assumptions
from .sheets_tax_reporter import build_sheet_balance_sheet
from .sheets_allocation_helpers import build_sheet_asset_allocation
from .sheets_projection_facade import build_sheet_net_worth_projection, build_sheet_cash_flow_projection, build_sheet_lifetime_tax, build_sheet_charts_dashboard
from .projection_tables import read_projection_tables, write_or_clear_projection_tables
from datetime import UTC as _UTC, datetime as _dt
from .sheets_strategy import build_sheet_retirement_strategy, build_sheet_social_security, build_sheet_roth_conversion, build_sheet_hsa_drawdown, build_sheet_charitable_giving, build_sheet_tlh, build_sheet_gain_harvest, build_sheet_state_residency, build_sheet_estate_plan, build_sheet_housing_comparison
from .sheets_tax_capacity import build_sheet_tax_capacity
from .sheets_stress import (build_sheet_market_luck_stress, build_sheet_scenario_analysis, build_sheet_ltc_stress, build_sheet_survivor_stress,
                             build_sheet_life_insurance, build_sheet_rmd_audit, build_sheet_divorce_qdro_stress)
from .sheets_protection import build_existing_life, build_disability, build_pc_umbrella
from .sheets_wealth import build_education_funding, build_equity_comp, build_special_needs, build_business_succession
from .sheets_qc_reference import validate_all, build_sheet_quality_control, build_sheet_glossary, build_sheet_methodology, build_sheet_asset_location, account_reconciliation_rows, build_sheet_account_reconciliation
from .sheets_current_vs_proposed import build_sheet_current_vs_proposed
from .sheets_rental import build_sheet_rental
from .sheets_draw_forecast import build_sheet_draw_forecast
from .dashboard import post_save_patch, build_html_dashboard
from ..governance import advisor_readiness, source_citations, tax_law_dashboard, stress_narratives, workbook_consistency_warnings
from ..after_tax import estimate_after_tax_terminal_net_worth
from ..planning_engines import compute_baseline_lcv_and_eltr, compute_future_lcv_and_eftr
from ..build_snapshot import make_build_snapshot, checkpoint_sqlite_database
from ..calc_code_fingerprint import calc_code_fingerprint
from ..report_package import build_report_package
from ..results_model import build_result_explorer_model
from ..local_store import save_kpi_snapshot
from ..active_plan import write_build_results


def _system_settings_record(app_db):
    """The build snapshot's record of the runtime settings it ran with (app.db, WP8.1)."""
    from ..system_config import load_system_config as _load_system_config
    return _load_system_config(app_db)


def _build_plan_input_fingerprint(base_dir, config_meta):
    """Return a stable fingerprint of the exact plan data seen by this build: the plan rows'
    revision hash (``PlanStore.revision()``), the plan file's flat dataset tables, and the
    system configuration. Read inside the build's read transaction (``active_plan.build_read``),
    so it describes the state the build computed from."""
    import hashlib as _hashlib
    from pathlib import Path as _Path

    root = _Path(base_dir)
    plan_dir = root / "input"
    files = []
    h = _hashlib.sha256()
    plan_db = (config_meta or {}).get("plan_db")
    if plan_db and _Path(str(plan_db)).is_file():
        from ..active_plan import plan_file_fingerprint as _plan_file_fingerprint
        revision, row_count = _plan_file_fingerprint(plan_db)
        files.append({"file": "plan_rows", "sha256": revision, "bytes": row_count})
        h.update(b"plan_rows\0"); h.update(revision.encode("ascii")); h.update(b"\0")
        from ..active_plan import rental_fingerprint as _rental_fingerprint
        rental = _rental_fingerprint(plan_db)
        if rental:  # WP12.7: the rental tables are part of what the build read
            files.append({"file": "rental_properties", "sha256": rental})
            h.update(b"rental_properties\0"); h.update(rental.encode("ascii")); h.update(b"\0")
        from ..plan_datasets import dataset_fingerprint as _dataset_fingerprint
        for dname, digest in _dataset_fingerprint(plan_db).items():
            files.append({"file": f"plan_datasets/{dname}", "sha256": digest})
            h.update(dname.encode("utf-8")); h.update(b"\0"); h.update(digest.encode("ascii")); h.update(b"\0")
    app_db = (config_meta or {}).get("app_db")
    if app_db:
        from ..system_config import settings_fingerprint as _settings_fingerprint
        digest = _settings_fingerprint(app_db)
        files.append({"file": "app_settings", "sha256": digest})
        h.update(b"app_settings\0"); h.update(digest.encode("ascii")); h.update(b"\0")
    state = ""
    if plan_db and _Path(str(plan_db)).is_file():
        from ..active_plan import plan_state as _plan_state
        state = _plan_state(plan_db)
    return {"sha256": h.hexdigest(), "plan_dir": str(plan_dir), "files": files, "plan_state": state}


def _build_spending_heard(c):
    return {
        "annual_spending_base_year": c.get("spend_base"),
        "core_spending_growth_mode": c.get("core_spending_growth_mode"),
        "core_spending_manual_growth_rate": c.get("core_spending_manual_growth_rate"),
        "core_spending_effective_growth_rate": c.get("spend_inf"),
        "inflation_general": c.get("inf"),
        "spending_freeze_year": c.get("spending_freeze_yr"),
    }


def _build_roth_heard(c):
    return {
        "roth_policy": c.get("roth_policy"),
        "roth_policy_requested": c.get("roth_policy_requested"),
        "roth_policy_lock": c.get("roth_policy_lock"),
        "roth_bracket_strategy": c.get("roth_bracket_strategy"),
        "roth_target_rate": c.get("roth_target_rate"),
        "roth_irmaa_cap": c.get("roth_irmaa_cap"),
        "irmaa_guardrail_mode": c.get("irmaa_guardrail_mode"),
        "roth_irmaa_target_tier": c.get("roth_irmaa_target_tier"),
        "roth_headroom_usage_pct": c.get("roth_headroom_usage_pct"),
        "roth_irmaa_headroom_usage_pct": c.get("roth_irmaa_headroom_usage_pct"),
        "roth_fixed_amount": c.get("roth_fixed_amount"),
        "roth_max_conversion_years": c.get("roth_max_conversion_years"),
        "selected_roth_strategy": (c.get("roth_optimization") or {}).get("selected_label"),
    }


def build_sheet_spending_summary(ws, c):
    """Taxonomy-aware Spending Summary — 4-level collapsible outline.

    Hierarchy (outline levels):
      Level 0  — Tracking Type header row  (always visible, bold, dark BG)
      Level 1  — Group header row          (expand level 1 to show groups)
      Level 2  — Category detail row       (expand level 2 to show categories)

    Uses spending_tracker.spending_summary_taxonomy() which resolves category
    IDs via keyword mapping rules, then falls back to the legacy flat map.
    """
    import datetime
    from ..spending_tracker import spending_summary_taxonomy

    ws.sheet_view.showGridLines = False
    ws.sheet_properties.outlinePr.summaryBelow = False
    ws.freeze_panes = 'B5'

    from .. import platform_runtime as _platform_runtime
    current_year = _platform_runtime.today().year

    try:
        data = spending_summary_taxonomy(year=current_year)
    except Exception as exc:
        data = {
            'success': False, 'tracking_types': [],
            'grand_actual': 0, 'grand_annualized': 0, 'grand_budget': 0,
            'days_elapsed': 0,
        }

    tracking_types = data.get('tracking_types', [])
    days_elapsed   = data.get('days_elapsed', 0)
    grand_actual   = data.get('grand_actual', 0)
    grand_ann      = data.get('grand_annualized', 0)
    grand_budget   = data.get('grand_budget', 0)
    unmapped       = data.get('unmapped_categories', [])
    ann_factor     = data.get('annualization_factor', 1.0)

    # ── Title ─────────────────────────────────────────────────────────────────
    section_title(
        ws, 1,
        f'SPENDING SUMMARY — {current_year} YTD  ({days_elapsed} days elapsed)',
        6, bg=RED,
    )

    # #221: merged from the former Core Spending sheet -- this was the one
    # number that sheet had and this one didn't (everything else here was
    # already a strict superset, since Core Expenses is one of the tracking
    # types below). Sourced from the engine config, not the transaction
    # taxonomy, so it's computed once here rather than per tracking type.
    core_tt = next((t for t in tracking_types if t.get('tracking_type') == 'Core Expenses'), None)
    core_assumption = float(c.get('spend_base', 0) or 0)
    core_ann = float((core_tt or {}).get('annualized', 0) or 0)

    # ── Summary metrics ───────────────────────────────────────────────────────
    r = 2
    summary_metrics = [
        (f'YTD total spending — actual ({days_elapsed} days)', grand_actual, FMT_DOLLAR),
        ('Annualized at current pace',                          grand_ann,   FMT_DOLLAR),
        ('Total annual budget (categories with budgets set)',   grand_budget, FMT_DOLLAR),
    ]
    if core_assumption > 0:
        variance = core_ann - core_assumption
        pct_of_model = (core_ann / core_assumption) if core_ann else 0
        summary_metrics.append((
            'Model core spending assumption (annual, Core Expenses only)',
            core_assumption, FMT_DOLLAR,
        ))
        summary_metrics.append((
            f'Core Expenses annualized vs model ({pct_of_model:.0%}  {"OVER" if variance > 0 else "under"} budget)',
            variance, FMT_DOLLAR,
        ))
    for lbl, val, fmt in summary_metrics:
        write_cell(ws, r, 1, lbl, bold=True, bg='EAF2F8', border=False)
        write_cell(ws, r, 2, val, fmt=fmt, bold=True, bg='EAF2F8', align='right', border=False,
                   fg=('C00000' if lbl.startswith('Core Expenses annualized vs') and val > 0 else '000000'))
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=1)
        r += 1

    r += 1  # blank

    # ── Column headers ────────────────────────────────────────────────────────
    HDR_BG = DGRAY
    write_hdr(ws, r, 1, 'Tracking Type / Group / Category', HDR_BG, WHITE, span=1)
    write_hdr(ws, r, 2, 'YTD Actual',   HDR_BG, WHITE)
    write_hdr(ws, r, 3, 'Annualized',   HDR_BG, WHITE)
    write_hdr(ws, r, 4, 'Budget',       HDR_BG, WHITE)
    write_hdr(ws, r, 5, 'vs Budget',    HDR_BG, WHITE)
    write_hdr(ws, r, 6, '% of Total',   HDR_BG, WHITE)
    r += 1

    # ── Colour palette ────────────────────────────────────────────────────────
    TYPE_BG = 'D6E4F0'   # tracking-type row  (level 0 — always visible)
    GRP_BG  = 'EAF2F8'   # group row           (level 1)
    CAT_BG  = None       # category row        (level 2)

    # ── Tracking type loop ────────────────────────────────────────────────────
    for tt_data in tracking_types:
        tt_name    = tt_data['tracking_type']
        tt_actual  = tt_data['actual']
        tt_ann     = tt_data['annualized']
        tt_budget  = tt_data['budget']
        groups     = tt_data.get('groups', [])

        if not groups and tt_actual == 0:
            continue  # skip empty types

        # Tracking Type header (outline level 0 — always visible)
        pct_of_total = (tt_actual / grand_actual) if grand_actual > 0 else 0
        variance     = (tt_ann - tt_budget) if tt_budget else 0

        write_cell(ws, r, 1, tt_name,    bold=True, bg=TYPE_BG)
        write_cell(ws, r, 2, tt_actual,  bold=True, bg=TYPE_BG, fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 3, tt_ann,     bold=True, bg=TYPE_BG, fmt=FMT_DOLLAR, align='right')
        write_cell(ws, r, 4, tt_budget if tt_budget else '',
                   bold=True, bg=TYPE_BG,
                   fmt=FMT_DOLLAR if tt_budget else None, align='right')
        write_cell(ws, r, 5, variance if tt_budget else '',
                   bold=True, bg=TYPE_BG,
                   fmt=FMT_DOLLAR if tt_budget else None, align='right',
                   fg=('C00000' if tt_budget and variance > 0 else '000000'))
        write_cell(ws, r, 6, pct_of_total, bold=True, bg=TYPE_BG, fmt=FMT_PCT, align='right')
        r += 1

        # Groups (outline level 1 — hidden by default, expand tracking type to reveal)
        for grp_data in groups:
            grp_name   = grp_data['group']
            grp_actual = grp_data['actual']
            grp_ann    = grp_data['annualized']
            grp_budget = grp_data['budget']
            cats       = grp_data.get('categories', [])

            grp_pct      = (grp_actual / grand_actual) if grand_actual > 0 else 0
            grp_variance = (grp_ann - grp_budget) if grp_budget else 0

            write_cell(ws, r, 1, f'  {grp_name}', bold=True, bg=GRP_BG)
            write_cell(ws, r, 2, grp_actual,  bold=True, bg=GRP_BG, fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 3, grp_ann,     bold=True, bg=GRP_BG, fmt=FMT_DOLLAR, align='right')
            write_cell(ws, r, 4, grp_budget if grp_budget else '',
                       bold=True, bg=GRP_BG,
                       fmt=FMT_DOLLAR if grp_budget else None, align='right')
            write_cell(ws, r, 5, grp_variance if grp_budget else '',
                       bold=True, bg=GRP_BG,
                       fmt=FMT_DOLLAR if grp_budget else None, align='right',
                       fg=('C00000' if grp_budget and grp_variance > 0 else '000000'))
            write_cell(ws, r, 6, grp_pct, bold=True, bg=GRP_BG, fmt=FMT_PCT, align='right')
            ws.row_dimensions[r].outlineLevel = 1
            ws.row_dimensions[r].hidden = True
            r += 1

            # Categories (outline level 2 — hidden by default)
            for cat in cats:
                cat_label  = cat.get('label') or cat.get('id', '')
                cat_actual = cat['actual']
                cat_ann    = cat['annualized']
                cat_budget = cat.get('budget', 0)
                cat_pct    = (cat_actual / grand_actual) if grand_actual > 0 else 0
                cat_var    = (cat_ann - cat_budget) if cat_budget else 0

                write_cell(ws, r, 1, f'    {cat_label}', bg=CAT_BG)
                write_cell(ws, r, 2, cat_actual,  fmt=FMT_DOLLAR, align='right', bg=CAT_BG)
                write_cell(ws, r, 3, cat_ann,     fmt=FMT_DOLLAR, align='right', bg=CAT_BG)
                write_cell(ws, r, 4, cat_budget if cat_budget else '',
                           fmt=FMT_DOLLAR if cat_budget else None, align='right', bg=CAT_BG)
                write_cell(ws, r, 5, cat_var if cat_budget else '',
                           fmt=FMT_DOLLAR if cat_budget else None, align='right', bg=CAT_BG,
                           fg=('C00000' if cat_budget and cat_var > 0 else '000000'))
                write_cell(ws, r, 6, cat_pct, fmt=FMT_PCT, align='right', bg=CAT_BG)
                ws.row_dimensions[r].outlineLevel = 2
                ws.row_dimensions[r].hidden = True
                r += 1

    # ── Grand total row ───────────────────────────────────────────────────────
    r += 1
    write_cell(ws, r, 1, 'TOTAL SPENDING', bold=True, bg=LGRAY)
    write_cell(ws, r, 2, grand_actual,  bold=True, bg=LGRAY, fmt=FMT_DOLLAR, align='right')
    write_cell(ws, r, 3, grand_ann,     bold=True, bg=LGRAY, fmt=FMT_DOLLAR, align='right')
    write_cell(ws, r, 4, grand_budget if grand_budget else '',
               bold=True, bg=LGRAY,
               fmt=FMT_DOLLAR if grand_budget else None, align='right')
    overall_var = (grand_ann - grand_budget) if grand_budget else 0
    write_cell(ws, r, 5, overall_var if grand_budget else '',
               bold=True, bg=LGRAY,
               fmt=FMT_DOLLAR if grand_budget else None, align='right',
               fg=('C00000' if grand_budget and overall_var > 0 else '000000'))
    write_cell(ws, r, 6, 1.0 if grand_actual > 0 else 0,
               bold=True, bg=LGRAY, fmt=FMT_PCT, align='right')
    r += 2

    # ── Unmapped categories note ──────────────────────────────────────────────
    if unmapped:
        section_title(ws, r, 'UNMAPPED TRANSACTION CATEGORIES (defaulted to Core Expenses / Other)', 6, bg=ORANGE)
        r += 1
        write_cell(ws, r, 1,
                   'These bank category names were not matched by any keyword rule and have no '
                   'canonical Spending Category assignment. Add an Advanced Auto-Mapping Rule on the Spending Categories page.',
                   fg='595959', border=False)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)
        r += 1
        for cat_name in sorted(unmapped):
            write_cell(ws, r, 1, f'  {cat_name}', bg=CAT_BG)
            for col in range(2, 7):
                write_cell(ws, r, col, '', bg=CAT_BG)
            r += 1

    # ── No data fallback ──────────────────────────────────────────────────────
    if not tracking_types or grand_actual == 0:
        write_cell(ws, r, 1,
                   'No transaction data found. Upload a transaction CSV on the '
                   'Income & Expense Transactions tab, then rebuild the workbook.',
                   fg='595959', border=False)
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=6)

    # ── Column widths ─────────────────────────────────────────────────────────
    ws.column_dimensions['A'].width = 44
    ws.column_dimensions['B'].width = 14
    ws.column_dimensions['C'].width = 14
    ws.column_dimensions['D'].width = 14
    ws.column_dimensions['E'].width = 14
    ws.column_dimensions['F'].width = 10

    qc('Spending Summary',
       f'Taxonomy-aware spending summary, {len(tracking_types)} tracking types', True,
       f'${grand_actual:,.0f} actual  |  ${grand_ann:,.0f} annualized  |  {len(unmapped)} unmapped')


def build_sheet_workbook_warnings(ws, c, rows):
    ws.sheet_view.showGridLines = False
    section_title(ws, 1, 'WORKBOOK WARNINGS — Consistency, Staleness, and Advisor Review', 8, bg=ORANGE)
    warnings = workbook_consistency_warnings(c, rows)
    r = 3
    write_hdr(ws, r, 1, 'Severity', DGRAY, WHITE)
    write_hdr(ws, r, 2, 'Code', DGRAY, WHITE)
    write_hdr(ws, r, 3, 'Message', DGRAY, WHITE, span=3)
    write_hdr(ws, r, 6, 'Recommended Action', DGRAY, WHITE, span=3)
    r += 1
    if not warnings:
        write_cell(ws, r, 1, 'OK', bold=True, bg='E2EFDA')
        write_cell(ws, r, 2, 'NO_CONSISTENCY_WARNINGS')
        write_cell(ws, r, 3, 'No workbook consistency warnings were detected from the canonical result contract.')
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
        write_cell(ws, r, 6, 'Review tax freshness, pricing, and assumption signoff separately.')
        ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=8)
    else:
        for w in warnings:
            sev = str(w.get('severity','WARN'))
            write_cell(ws, r, 1, sev, bold=True, bg={'WARN': 'FFF2CC', 'INFO': 'DDEBF7'}.get(sev, 'FCE4D6'))
            write_cell(ws, r, 2, w.get('code',''))
            write_cell(ws, r, 3, w.get('message',''))
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=5)
            write_cell(ws, r, 6, w.get('action',''))
            ws.merge_cells(start_row=r, start_column=6, end_row=r, end_column=8)
            r += 1
    from ..limitation_notices import display_lines
    notice_lines = display_lines(c.get('limitation_notices') or [])
    if notice_lines:
        r += 1
        section_title(ws, r, 'LIMITATION NOTICES — known model limits for this plan (no calculation is changed)', 8, bg=ORANGE)
        r += 1
        write_hdr(ws, r, 1, 'Severity', DGRAY, WHITE)
        write_hdr(ws, r, 2, 'Notice', DGRAY, WHITE)
        write_hdr(ws, r, 3, 'Text', DGRAY, WHITE, span=6)
        r += 1
        for nid, sev, text in notice_lines:
            write_cell(ws, r, 1, sev.upper(), bold=True, bg='FFF2CC' if sev == 'warning' else 'DDEBF7')
            write_cell(ws, r, 2, nid)
            write_cell(ws, r, 3, text)
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=8)
            ws.row_dimensions[r].height = 45 if len(text) > 110 else 18
            r += 1
    for col, width in {'A':12,'B':30,'C':36,'D':12,'E':12,'F':42,'G':12,'H':12}.items():
        ws.column_dimensions[col].width = width



def build_sheet_planning_levers(ws, c, rows, mc_data):
    """Interactive planning levers / sensitivity dashboard.

    This is a screening worksheet, not a replacement for rebuilding the model.
    Input cells let the user test practical levers and formulas estimate
    directional impact on terminal net worth and Monte Carlo success.
    """
    ws.sheet_view.showGridLines = False
    ws.freeze_panes = 'A11'
    ws.sheet_properties.tabColor = SECTION_COLOR.get('2')
    # #209/#210/#212/#228: no hardcoded "2H." prefix -- the letter is computed
    # fresh at final-rename time and already shown on the sheet's own tab.
    section_title(ws, 1, 'PLANNING LEVERS / SENSITIVITY DASHBOARD', 9, bg=SECTION_COLOR.get('2'))
    write_cell(ws, 3, 1, 'Use this worksheet to screen changes before changing actual Plan Data and rebuilding. Yellow cells are editable test assumptions; results are directional estimates only.', fg='666666')
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=10)

    terminal = float((rows[-1].get('total_nw') if rows else 0.0) or 0.0)
    mc_success = float((mc_data or {}).get('success_rate', 0.0) or 0.0)
    spend = float(c.get('spend_base', c.get('annual_spending_base_year', 200000)) or 200000)
    earned = float(c.get('earned', c.get('annual_earned_income', 0.0)) or 0.0)
    years = max(1, int(float(c.get('plan_end', 2056) or 2056)) - int(float(c.get('plan_start', 2026) or 2026)) + 1)

    # The Monte Carlo success anchor is only meaningful when the market-luck
    # module ran; with it off mc_data is {} and a numeric 0% would mislead.  The
    # row is kept (the lever formulas below reference fixed anchor cells B6/B8/
    # B9/B10, so its position must not shift) but shows "Not run" instead.  The
    # heuristic "Estimated Δ Success" columns are lever estimators, not MC
    # output, so they remain.
    _mc_on = module_enabled(c, 'market_luck_stress_test')
    write_hdr(ws, 5, 1, 'Current model anchor', DGRAY, WHITE, span=2)
    anchors = [
        ('Terminal net worth', terminal, FMT_DOLLAR),
        ('Monte Carlo success', mc_success if _mc_on else 'Not run (module off)', FMT_PCT if _mc_on else None),
        ('Core annual spending', spend, FMT_DOLLAR),
        ('Earned income assumption', earned, FMT_DOLLAR),
        ('Remaining plan years', years, FMT_INT),
    ]
    r = 6
    for label, value, fmt in anchors:
        write_cell(ws, r, 1, label, bold=True, bg='EDE7F6')
        write_cell(ws, r, 2, value, fmt=fmt)
        r += 1

    header_row = 12
    headers = ['Focus', 'Lever', 'Source Section', 'Test Amount', 'Unit', 'Estimated Δ TNW', 'Estimated Δ Success', 'TNW Rank', 'Success Rank', 'Guidance']
    for idx, header in enumerate(headers, start=1):
        write_hdr(ws, header_row, idx, header, DGRAY, WHITE)
    specs = [
        ('TNW', 'Reduce recurring/core spending', 'Spending Categories', 10000, '$/year', '=D{r}*$B$10*0.55', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.25))', 'Improves both TNW and success by lowering annual withdrawals.'),
        ('TNW', 'Work longer / retire later', 'Retirement Timing', 1, 'years', '=D{r}*($B$9*0.45+$B$8*0.25)', '=MIN(0.30,MAX(-0.30,D{r}*0.08))', 'Usually the strongest lever because it adds income and delays withdrawals.'),
        ('TNW', 'Cut or delay large discretionary spending', 'Large Discretionary', 25000, '$ one-time', '=D{r}', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.04))', 'Directly preserves liquidity and compounding capital.'),
        ('TNW', 'Preserve annual S-Corp tax advantage', 'Entity & Charitable', 29000, '$/year', '=D{r}*MIN(5,$B$10)*0.9', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.03))', 'Use the S-Corp vs LLC optimizer result if the actual benefit differs.'),
        ('TNW', 'Roth/tax optimization savings', 'Roth Conversion', 50000, '$ total', '=D{r}', '=0', 'Improves after-tax legacy; confirm near-term liquidity does not fall.'),
        ('TNW', 'Improve return without raising volatility', 'Asset Allocation', 25, 'bps/year', '=$B$6*(D{r}/10000)*$B$10*0.35', '=MIN(0.30,MAX(-0.30,(D{r}/25)*0.01))', 'Only positive if volatility does not rise enough to reduce success.'),
        ('Success', 'Dedicated liquidity reserve', 'Cash Reserves', 50000, '$ reserve', '=0', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.08))', 'Reduces forced selling after poor early returns.'),
        ('Success', 'Home-equity backstop', 'Housing', 250000, '$ available', '=0', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.06))', 'Improves success only if there is a real access plan.'),
        ('Success', 'Dynamic spending guardrail', 'Spending Categories', 10, '% cut in bad markets', '=$B$8*(D{r}/100)*$B$10*0.25', '=MIN(0.30,MAX(-0.30,D{r}*0.006))', 'Flexing discretionary spending after poor markets is often high impact.'),
        ('Success', 'LTC / catastrophic-care protection', 'Insurance & LTC Policies', 250000, '$ coverage', '=-D{r}*0.05', '=MIN(0.30,MAX(-0.30,(D{r}/MAX(1,$B$8))*0.04))', 'May lower expected TNW slightly, but protects downside paths.'),
    ]
    first = header_row + 1
    last = first + len(specs) - 1
    for i, (focus, lever, source_section, default, unit, tnw_formula, success_formula, guidance) in enumerate(specs, start=first):
        write_cell(ws, i, 1, focus)
        write_cell(ws, i, 2, lever, bold=True)
        write_cell(ws, i, 3, source_section)
        ccell = write_cell(ws, i, 4, default, fmt=FMT_DOLLAR if '$' in unit else FMT_INT)
        input_style(ws, ccell)
        write_cell(ws, i, 5, unit)
        write_cell(ws, i, 6, tnw_formula.format(r=i), fmt=FMT_DOLLAR)
        write_cell(ws, i, 7, success_formula.format(r=i), fmt=FMT_PCT)
        # RANK.EQ was introduced in Excel 2010, so the OOXML file format requires the
        # raw formula token to carry the "_xlfn." future-function prefix (Excel displays
        # it without the prefix, but the stored <f> element must have it). openpyxl
        # writes formula strings verbatim, so omitting the prefix means the token Excel
        # parses on open is an *unrecognized* function name. Excel's repair/compat path
        # then silently rewrites the unknown call by inserting a leading "@" (implicit
        # intersection) around the range argument, which breaks the rank calculation.
        # Prefixing with _xlfn. keeps Excel's dynamic-array/implicit-intersection engine
        # from touching the formula at all.
        write_formula(ws, i, 8, f'=_xlfn.RANK.EQ(F{i},$F${first}:$F${last},0)', fmt=FMT_INT)   # TNW Rank
        write_formula(ws, i, 9, f'=_xlfn.RANK.EQ(G{i},$G${first}:$G${last},0)', fmt=FMT_INT)   # Success Rank
        note = write_cell(ws, i, 10, guidance)
        note.alignment = Alignment(wrap_text=True, vertical='center')
        ws.row_dimensions[i].height = 34

    r = last + 3
    section_title(ws, r, 'HOW TO USE', 10, bg=SECTION_COLOR.get('2'))
    for j, text in enumerate([
        '1. Change a yellow test amount to screen sensitivity.',
        '2. If the lever looks material, change the actual Plan Data or Optimizer input in the UI.',
        '3. Rebuild outputs and compare measured Δ TNW and Δ success in Build Impact.',
        '4. Do not accept TNW improvements that materially reduce probability of success unless that risk tradeoff is intentional.',
    ], start=r+1):
        write_cell(ws, j, 1, text, border=False)
        ws.merge_cells(start_row=j, start_column=1, end_row=j, end_column=10)

    widths = {'A':12,'B':28,'C':20,'D':12,'E':20,'F':15,'G':15,'H':10,'I':12,'J':46}
    for col, width in widths.items():
        ws.column_dimensions[col].width = width
    qc('27. Planning Levers', 'Interactive lever sensitivity dashboard created', True, f'{len(specs)} levers')



# A section's divider tab lists its sheets as one flat list -- Excel has no
# real subsection (#329 §3.2). "This year's actions" marks the action
# optimizers (Tax-Loss Harvesting, Gain Harvesting) off from the plan
# optimizers ahead of them with a labeled row instead, keyed by STABLE sheet
# name so it survives module gating shifting which sheet is first. Keyed by
# section code, not sheet name, so it only ever fires inside '2. Optimizers'.
_SUBGROUP_DIVIDERS = {
    '2': (('12B. Tax-Loss Harvesting', '12C. Gain Harvesting'), "This year’s actions"),
}


def _draw_forecast_payload(result_id):
    """The Draw Forecast result for the run saved as ``result_id``. A failure leaves the sheet saying to build
    again; it never blocks the workbook."""
    from .. import draw_forecast_payload as forecast
    if not result_id:
        print('Build warning: Draw Forecast sheet is empty because this run was not saved.')
        return forecast.not_built_payload()
    try:
        return forecast.build_payload(snapshot_id=result_id)
    except Exception as exc:  # noqa: BLE001 - one optional sheet must not cost the whole build
        print(f'Build warning: Draw Forecast sheet is empty ({exc}).')
        return forecast.not_built_payload()


def build_workbook_section_divider(ws, area):
    """Create a read-only navigation divider sheet for one of the five top-level workbook areas."""
    section_name = area.get('section', 'Section')
    color = SECTION_COLOR.get(area.get('code'), NAVY)
    ws.sheet_view.showGridLines = False
    ws.sheet_properties.tabColor = color
    section_title(ws, 1, section_name.upper(), 8, bg=color)
    write_cell(ws, 3, 1, area.get('description', ''), bold=True)
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=8)
    write_hdr(ws, 5, 1, 'Workbook area', DGRAY, WHITE, span=2)
    write_hdr(ws, 5, 3, 'Included sheets', DGRAY, WHITE, span=5)
    write_cell(ws, 6, 1, section_name, bold=True, bg='EAF2F8')
    ws.merge_cells(start_row=6, start_column=1, end_row=6, end_column=2)
    r = 6
    subgroup = _SUBGROUP_DIVIDERS.get(area.get('code'))
    trigger_finals = set()
    if subgroup:
        stable_names, _label = subgroup
        trigger_finals = {FINAL_SHEET_RENAMES[s] for s in stable_names if s in FINAL_SHEET_RENAMES}
    divider_written = False
    for sheet_name in area.get('sheets', []):
        if trigger_finals and not divider_written and sheet_name in trigger_finals:
            write_cell(ws, r, 3, subgroup[1], bold=True, bg='EAF2F8')
            ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
            r += 1
            divider_written = True
        cell = ws.cell(row=r, column=3, value=sheet_name)
        cell.font = body_font(color='0563C1')
        cell.hyperlink = f"#'{sheet_name}'!A1"
        cell.border = thin_border()
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
        r += 1
    if r == 6:
        write_cell(ws, r, 3, 'No sheets assigned.')
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=7)
        r += 1
    note_cell = write_cell(ws, r + 1, 1, 'This workbook is an output/reporting surface. Edit plan data in the app database; use CSV only for import/export utilities.', fg='666666')
    note_cell.font = Font(name='Arial', italic=True, color='666666', size=10)
    ws.merge_cells(start_row=r + 1, start_column=1, end_row=r + 1, end_column=8)
    for col, width in {'A':18,'B':18,'C':28,'D':18,'E':18,'F':18,'G':18,'H':18}.items():
        ws.column_dimensions[col].width = width
    for row_idx in range(1, r + 3):
        ws.row_dimensions[row_idx].height = 20



# ─────────────────────────────────────────────────────────────────────────────
# User-facing workbook tab refactor helpers
# ─────────────────────────────────────────────────────────────────────────────
# The rename tables (FINAL_SHEET_RENAMES, SHEET_NUM_LABEL_REPLACEMENTS,
# CSV_LABEL_REPLACEMENTS) and the pure functions that apply them
# (_disabled_final_sheets, _rename_final_sheets, _replace_text_refs) are the
# single source of truth for turning legacy build-time sheet names into the
# final numbered/lettered names users see. They live in workbook_common.py
# (imported here via the explicit `from .workbook_common import (...)` above) so every
# consumer — this module's apply_final_workbook_structure() below, and
# dashboard.py's post-build sheet lookups — shares one definition instead of
# each re-deriving or re-guessing the same rename.

def _used_row(ws):
    for row in range(ws.max_row, 0, -1):
        if any(ws.cell(row=row, column=col).value not in (None, '') for col in range(1, ws.max_column + 1)):
            return row
    return 1


def _copy_cell(src_cell, dst_cell):
    dst_cell.value = src_cell.value
    if src_cell.has_style:
        dst_cell._style = copy(src_cell._style)
    if src_cell.number_format:
        dst_cell.number_format = src_cell.number_format
    if src_cell.alignment:
        dst_cell.alignment = copy(src_cell.alignment)
    if src_cell.protection:
        dst_cell.protection = copy(src_cell.protection)
    if src_cell.hyperlink:
        dst_cell._hyperlink = copy(src_cell.hyperlink)
    if src_cell.comment:
        dst_cell.comment = copy(src_cell.comment)


def _copy_rows(src_ws, dst_ws, start_row, end_row, dst_start_row, max_col=None):
    max_col = max_col or src_ws.max_column
    for r in range(start_row, end_row + 1):
        dst_ws.row_dimensions[dst_start_row + r - start_row].height = src_ws.row_dimensions[r].height
        for ccol in range(1, max_col + 1):
            _copy_cell(src_ws.cell(row=r, column=ccol), dst_ws.cell(row=dst_start_row + r - start_row, column=ccol))
    for merged in list(src_ws.merged_cells.ranges):
        if merged.min_row >= start_row and merged.max_row <= end_row:
            dst_ws.merge_cells(
                start_row=dst_start_row + merged.min_row - start_row,
                start_column=merged.min_col,
                end_row=dst_start_row + merged.max_row - start_row,
                end_column=merged.max_col,
            )
    for col_letter, dim in src_ws.column_dimensions.items():
        dst_ws.column_dimensions[col_letter].width = dim.width


def _find_row_containing(ws, text):
    needle = str(text).lower()
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is not None and needle in str(cell.value).lower():
                return cell.row
    return None


def _delete_sheet_if_present(wb, name):
    if name in wb.sheetnames:
        wb.remove(wb[name])


def _hide_sheet_if_present(wb, name):
    if name in wb.sheetnames:
        wb[name].sheet_state = 'hidden'
        wb[name].sheet_properties.tabColor = SECTION_COLOR.get('H')


# _replace_text_refs is defined once, in workbook_common.py, and imported here
# via the explicit `from .workbook_common import (...)` at the top of this module.


def _ensure_plan_data_shell(wb):
    """#209/#210/#212/#228: create an empty stable-named 'Plan Data' sheet, if
    absent, before refresh_final_sheet_renames runs -- so the letter-count
    pass sees it and assigns it its "5A." slot, the same as every other
    sheet. _build_plan_data_sheet (below) deletes and rebuilds it with real
    content once final names are known."""
    if 'Plan Data' not in wb.sheetnames and '4A. Plan Data' not in wb.sheetnames:
        wb.create_sheet('Plan Data')


# Purpose text for the Plan Data scope table, keyed by STABLE (build-time)
# sheet name -- same stable names as WORKBOOK_SECTION_LAYOUT/SHEET_LETTER_ORDER,
# so this survives letters shifting when a module toggle changes what's built.
_PLAN_DATA_SCOPE_PURPOSES = {
    '1. Executive Summary': 'plan-level findings, recommendations, and strategy narrative',
    '5. Net Worth Projection': 'net-worth projection report',
    '6. Cash Flow Projection': 'annual cash-flow report',
    '3. Balance Sheet': 'current household balance sheet',
    '8. Charts Dashboard': 'visual report dashboard',
    '7. Lifetime Tax': 'tax projection report',
    '11. Roth Conversion': 'Roth conversion optimizer',
    '4. Asset Allocation': 'asset allocation and rebalancing optimizer',
    '13. State Residency': 'state residency optimizer',
    '10. Social Security': 'Social Security claiming optimizer',
    'S-Corp vs LLC': 'entity strategy optimizer',
    '12. Charitable Giving': 'charitable giving optimizer',
    '14. Estate Plan': 'estate and legacy optimizer',
    '27. Planning Levers': 'interactive sensitivity dashboard for TNW and probability-of-success levers',
    '15. Market-Luck Stress Test': 'probability-of-success and market stress testing',
    '18. Survivor Stress Test': 'survivor stress test',
    '17. LTC Stress Test': 'long-term-care cost stress test',
    '19. Life Insurance': 'life insurance coverage decision',
    'Plan Data': 'database-backed plan snapshot and workbook scope',
    '2. Assumptions': 'model assumptions and tax-law inputs',
    '25. Account Reconciliation': 'account-level reconciliation and data checks',
    '21. Quality Control': 'validation checks and workbook warnings',
    '20. RMD Audit': 'required minimum distribution audit',
    '23. Methodology': 'model methodology and rerun notes',
    '22. Glossary': 'terms and definitions',
}


def _build_plan_data_sheet(wb, c):
    """Create a clean System/Plan Data output sheet.

    Plan scope and system settings should not be duplicated inside Executive
    Summary. This sheet provides a read-only snapshot of the saved plan data
    used for the build and the workbook scope.

    Runs AFTER _rename_final_sheets/_replace_text_refs -- sheets (including
    Executive Summary, this sheet's own shell) are already in their final
    form by this point, and this function writes already-final text directly
    (so it must not run before _replace_text_refs, whose substring-replace
    pass would otherwise double-prefix that text).
    """
    final_self = FINAL_SHEET_RENAMES.get('Plan Data', 'Plan Data')
    src_name = FINAL_SHEET_RENAMES.get('1. Executive Summary', '1A. Executive Summary')
    _delete_sheet_if_present(wb, '4A. Plan Scope')
    _delete_sheet_if_present(wb, final_self)
    ws = wb.create_sheet(final_self)
    ws.sheet_view.showGridLines = False
    # Plan Data is REFERENCE-kind and lives in System, letter group '5' since
    # W3 renumbered System out of '4' (now Risks).
    ws.sheet_properties.tabColor = SECTION_COLOR.get('5')
    section_title(ws, 1, f'{final_self} — PLAN DATA SNAPSHOT', 6, bg=SECTION_COLOR.get('5'))
    write_cell(ws, 3, 1, 'The workbook is a generated output. Edit plan data in the database-backed app; CSV remains an import/export utility for large tables only.', fg='666666')
    ws.merge_cells(start_row=3, start_column=1, end_row=3, end_column=6)

    r = 5
    write_hdr(ws, r, 1, 'Plan data item', DGRAY, WHITE)
    write_hdr(ws, r, 2, 'Value', DGRAY, WHITE)
    write_hdr(ws, r, 3, 'Notes', DGRAY, WHITE, span=4)
    r += 1
    labels = ['Plan Prepared', 'Clients', 'Residence State', 'Plan Horizon', 'Statutory Version', 'Workbook Pricing Source']
    src = wb[src_name] if src_name in wb.sheetnames else None
    for label in labels:
        value = ''
        if src is not None:
            row = _find_row_containing(src, label)
            if row:
                value = src.cell(row=row, column=2).value
        write_cell(ws, r, 1, label)
        write_cell(ws, r, 2, value)
        write_cell(ws, r, 3, 'Source: saved plan snapshot used for this workbook build')
        ws.merge_cells(start_row=r, start_column=3, end_row=r, end_column=6)
        r += 1

    r += 1
    write_hdr(ws, r, 1, 'Section', DGRAY, WHITE)
    write_hdr(ws, r, 2, 'Sheet', DGRAY, WHITE)
    write_hdr(ws, r, 3, 'Topic', DGRAY, WHITE)
    write_hdr(ws, r, 4, 'Purpose', DGRAY, WHITE, span=3)
    r += 1
    for area in WORKBOOK_SECTION_LAYOUT:
        for stable_name in area.get('sheets', []):
            # Sheets are already renamed at this point; FINAL_SHEET_RENAMES'
            # keys are exactly the stable names that survived this build's
            # module gating (computed by refresh_final_sheet_renames from
            # presence, before the rename ran).
            if stable_name not in FINAL_SHEET_RENAMES:
                continue
            write_cell(ws, r, 1, area.get('section'))
            write_cell(ws, r, 2, FINAL_SHEET_RENAMES[stable_name])
            # #332 W-F Task F3 (design 2026-09-24 §1.3): the Topic column
            # names each sheet's catalog domain, giving the answer-type
            # workbook structure a second, Plan-Features-aligned facet.
            write_cell(ws, r, 3, sheet_topic(stable_name))
            write_cell(ws, r, 4, _PLAN_DATA_SCOPE_PURPOSES.get(stable_name, ''))
            ws.merge_cells(start_row=r, start_column=4, end_row=r, end_column=6)
            r += 1
    for col, width in {'A':18,'B':24,'C':20,'D':28,'E':10,'F':10}.items():
        ws.column_dimensions[col].width = width


def _build_feature_toggle_sheet(wb, c):
    _delete_sheet_if_present(wb, '4D. System Setting')
    return


def _extract_scorp_sheet(wb):
    if '9. Retirement Strategy' not in wb.sheetnames:
        return
    src = wb['9. Retirement Strategy']
    _delete_sheet_if_present(wb, '2F. S-Corp vs LLC')
    _delete_sheet_if_present(wb, 'S-Corp vs LLC')
    ws = wb.create_sheet('S-Corp vs LLC')
    ws.sheet_view.showGridLines = False
    # S-Corp vs LLC is COMPARISON-kind and lives in '3. Comparisons' since W3
    # (#329 O10) gave COMPARISON its own group, out of Optimizers ('2').
    ws.sheet_properties.tabColor = SECTION_COLOR.get('3')
    start = _find_row_containing(src, 'S-CORPORATION vs. LLC') or 25
    # Fix #273: a fixed start+15 window bled one row into the next section
    # ("Withdrawal-Sequencing Strategy Comparison") -- its heading got copied
    # but not its body, leaving a spurious empty heading at the bottom of this
    # extracted sheet. Stop before that next section's heading when present.
    next_section_row = _find_row_containing(src, 'Withdrawal-Sequencing Strategy Comparison')
    if next_section_row and next_section_row > start:
        end = min(_used_row(src), next_section_row - 1)
    else:
        end = min(_used_row(src), start + 15)
    _copy_rows(src, ws, start, end, 1, max_col=src.max_column)
    if ws['A1'].value:
        ws['A1'].value = 'S-CORP vs LLC — ENTITY COMPARISON'
    for col in range(1, ws.max_column + 1):
        ws.column_dimensions[get_column_letter(col)].width = src.column_dimensions[get_column_letter(col)].width or 16


def _merge_strategy_into_executive_summary(wb):
    if '1. Executive Summary' not in wb.sheetnames or '9. Retirement Strategy' not in wb.sheetnames:
        return
    dst = wb['1. Executive Summary']
    src = wb['9. Retirement Strategy']
    # Merge retirement strategy/IPS/risk narrative into Executive Summary, but
    # move the entity comparison to the dedicated S-Corp vs LLC optimizer sheet.
    src_end = (_find_row_containing(src, 'S-CORPORATION vs. LLC') or 25) - 2
    src_end = max(1, min(src_end, _used_row(src)))
    dst_start = _used_row(dst) + 3
    _copy_rows(src, dst, 1, src_end, dst_start, max_col=src.max_column)


def _merge_asset_location_into_allocation(wb):
    if '4. Asset Allocation' not in wb.sheetnames or '24. Asset Location' not in wb.sheetnames:
        return
    dst = wb['4. Asset Allocation']
    src = wb['24. Asset Location']
    dst_start = _used_row(dst) + 3
    _copy_rows(src, dst, 1, _used_row(src), dst_start, max_col=src.max_column)


# _rename_final_sheets is defined once, in workbook_common.py, and imported
# here via the explicit `from .workbook_common import (...)` at the top of this module.


def apply_final_workbook_structure(wb, c):
    """Merge, relabel, and hide legacy build sheets into the final workbook tab model.

    #209/#210/#212/#228: every sheet-creating/merging/promoting step runs
    FIRST, under stable (build-time) names, so wb.sheetnames reflects exactly
    which sheets survived this build's module gating. Only then is
    refresh_final_sheet_renames(wb) called to compute this build's letters --
    densely, with no gaps for a disabled module -- and everything downstream
    (the Plan Data scope table, the rename pass, cross-reference text) reads
    that one fresh mapping instead of a static, hand-typed one.
    """
    _ensure_plan_data_shell(wb)
    if module_enabled(c, 'scorp_vs_llc'):
        _extract_scorp_sheet(wb)
    _merge_strategy_into_executive_summary(wb)
    _merge_asset_location_into_allocation(wb)
    # W3 (#329 O10): LTC Stress Test and Life Insurance Need are no longer
    # merged -- each is now its own SHEET_REGISTRY entry under '4. Risks'
    # (4.1 stress tests / 4.2 protection decisions), gated independently, so
    # there is nothing left to merge or promote here.
    _delete_sheet_if_present(wb, '4D. System Setting')

    refresh_final_sheet_renames(wb)
    _rename_final_sheets(wb)
    _replace_text_refs(wb)
    # _build_plan_data_sheet writes already-final text (sheet names, letters)
    # directly, so it must run AFTER _replace_text_refs -- otherwise that
    # substring-replacement pass matches its own output a second time (e.g.
    # "Plan Data" inside the already-correct "5A. Plan Data" banner) and
    # double-prefixes it.
    _build_plan_data_sheet(wb, c)

    qc_final = FINAL_SHEET_RENAMES.get('21. Quality Control', '5D. Quality Control')
    if qc_final in wb.sheetnames and '26. Workbook Warnings' in wb.sheetnames:
        qc_ws = wb[qc_final]
        warn_ws = wb['26. Workbook Warnings']
        dst_start = _used_row(qc_ws) + 3
        _copy_rows(warn_ws, qc_ws, 1, _used_row(warn_ws), dst_start, max_col=warn_ws.max_column)
        qc_ws.cell(row=dst_start, column=1).value = 'WORKBOOK WARNINGS — Consistency, Staleness, and Advisor Review'
        qc_ws.cell(row=dst_start, column=1).font = body_font(bold=True, color='FFFFFF')
        # Quality Control is DIAGNOSTICS-kind and lives in Reference, group '5'.
        qc_ws.cell(row=dst_start, column=1).fill = PatternFill('solid', fgColor=SECTION_COLOR.get('5'))
        _delete_sheet_if_present(wb, '26. Workbook Warnings')
    for legacy in ['9. Retirement Strategy', '24. Asset Location']:
        _delete_sheet_if_present(wb, legacy)
    for hidden in ['16. Scenario Analysis']:
        _hide_sheet_if_present(wb, hidden)

def _active_plan_data_section_count(data):
    """Count non-system planning sections present in the active backend."""
    system_sections = {
        "Market Pricing",
        "Plan Settings",
        "Asset Class Assumptions",
        "Asset Correlations",
        "System",
        "Rebalancing",
        "Annuity Calibration",
    }
    return sum(1 for sec, subs in (data or {}).items() if sec not in system_sections and bool(subs))


def _ensure_active_plan_data_loaded(data, config_meta):
    """Fail before expensive workbook work when the active backend has no plan.

    Newer UI builds use the saved server working copy/SQLite backend, so the
    old existence check for input/client_data.csv was too narrow. A package can
    be database-backed, split-file backed, or CSV-backed; the invariant is that
    load_active_config() must produce at least one real planning section.
    """
    if _active_plan_data_section_count(data) > 0:
        return
    backend = str((config_meta or {}).get("backend") or "active backend")
    path = str((config_meta or {}).get("path") or "")
    raise FileNotFoundError(
        "No active plan was available to the build. Open or save a plan, "
        "then build again. The build checked the active " + backend +
        (f" source at {path}." if path else ".")
    )

def _ensure_hsa_default_schedule(c, workspace_id):
    """Write a default HSA schedule the first time a build runs in `optimize`
    mode with no HSA schedule rows in the plan yet -- fixes a real bug
    (2026-08-20): with no schedule to consult, `withdraw_hsa_window`'s
    `optimize` branch fell back to a per-year-recalculated level draw that is
    guaranteed to dump 100% of the remaining balance into the plan's final
    year (`years_remaining` hits exactly 1 there). See
    `hsa_schedule.generate_default_schedule`'s own docstring for why a
    schedule computed once, up front, cannot reproduce that cliff.

    Runs once per build, here (not inside the per-year engine call, which
    would mean writing a file thousands of times per Monte Carlo trial) and
    only when `hsa_withdrawal_mode == 'optimize'`. Only writes when the table
    is empty AND was never saved (a cleared or header-only schedule counts as saved) -- a build never overwrites an existing schedule, so
    a household's own manual entries (or, eventually, a real optimizer run)
    are always safe once they exist. Failure here degrades to the prior
    per-year fallback rather than failing the build -- a schedule a household
    never asked for is not worth blocking a build over.
    """
    if str(c.get('hsa_withdrawal_mode', '') or '').strip().lower() != 'optimize':
        return
    if c.get('hsa_schedule_rows'):
        return
    try:
        from ..plan_datasets import active_dataset_text, active_hsa_schedule_saved, write_active_dataset
        from ..hsa_schedule import generate_default_schedule
        if active_hsa_schedule_saved() or active_dataset_text('hsa_schedule') is not None:
            return
        rows = generate_default_schedule(c)
        if not rows:
            return
        lines = ['year,optimizer_amount,override_amount,locked,note']
        for r in rows:
            note = str(r['note']).replace('"', '""')
            lines.append(f"{r['year']},{r['optimizer_amount']},,FALSE,\"{note}\"")
        content = '\n'.join(lines) + '\n'
        write_active_dataset('hsa_schedule', content)
        c['hsa_schedule_rows'] = rows
        c['hsa_schedule_by_year'] = {r['year']: r for r in rows}
        print(f"HSA optimize mode: wrote a default level-draw schedule ({len(rows)} years) to the plan file")
    except Exception as exc:
        print(f"Warning: could not write a default HSA schedule ({exc}); optimize mode will use its per-year fallback for this build.")


def main():
    """Run the build on one read transaction of the plan file (``active_plan.build_read``):
    the plan rows and every flat dataset the build reads come from the same state of the plan."""
    from ..active_plan import build_read

    with build_read() as plan_read:
        return _main(plan_read)


def _main(plan_read):
    import os as _os
    base_dir = _os.path.dirname(_os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))

    print('Loading active configuration...')
    data, config_meta = load_active_config()
    _ensure_active_plan_data_loaded(data, config_meta)
    config_meta['plan_revision'] = plan_read.revision
    if plan_read.stale:
        print(f'Note: the plan changed after this build was requested; building its current revision '
              f'{plan_read.revision[:12]} (requested {plan_read.requested_revision[:12]}).')
    # Checkpoint the WAL now, before any output artifact is written -- see
    # checkpoint_sqlite_database()'s docstring for why this must happen here
    # and not only inside make_build_snapshot() at the end of this function.
    _checkpoint_path = config_meta.get('plan_db') or config_meta.get('path')
    plan_read.refresh(while_released=lambda: checkpoint_sqlite_database(_checkpoint_path))
    config_meta['plan_revision'] = plan_read.revision
    workspace_id = sanitize_id(config_meta.get('workspace_id', 'local'))
    client_id = sanitize_id(config_meta.get('client_id', workspace_id))
    output_path_dir = workspace_output_dir(workspace_id)
    _os.makedirs(output_path_dir, exist_ok=True)
    out_path  = _os.path.join(str(output_path_dir), 'retirement_plan.xlsx')
    html_path = _os.path.join(str(output_path_dir), 'retirement_dashboard.html')

    print(f"Using config backend: {config_meta.get('backend')} ({config_meta.get('path')})")
    print('Local plan: single-user desktop mode')
    print(f'Output directory: {output_path_dir}')
    print(f"Live market pricing enabled: {pricing_diagnostics().get('live_enabled')}")

    url_template = ''

    print('Parsing client data and normalizing engine contract...')
    c = prepare_config_from_sectioned_data(data, url_template, optimize_roth=True)
    _ensure_hsa_default_schedule(c, workspace_id)
    # Optimization refactor: with a schedule now guaranteed to exist above,
    # let the real search try to beat it. Scores the incumbent schedule and
    # the search's proposal on their own full projections and keeps the
    # better, so this can never be worse than the level-draw default. No-op
    # outside optimize mode; never raises into a build.
    try:
        from ..hsa_schedule import run_schedule_search
        _hsa_search = run_schedule_search(c)
        c['hsa_schedule_search'] = _hsa_search
        if _hsa_search.get('ran'):
            print(
                f"HSA optimize mode: schedule search {_hsa_search['chosen']} "
                f"(incumbent {_hsa_search['incumbent_score']:,.0f} vs "
                f"proposal {_hsa_search['proposal_score']:,.0f})"
            )
    except Exception as _exc:
        print(f'Warning: HSA schedule search skipped ({_exc}); incumbent schedule kept.')
    try:
        from ..ytd_projection_blend import compute_current_year_overrides
        from .. import platform_runtime as _platform_runtime
        # WI-403 (QA-003): the frozen-date seam, not the wall clock -- passing
        # the wall-clock date here overrode the blend's own seam default, so
        # a RETIREMENT_SYSTEM_FROZEN_TODAY build still prorated by the real date.
        c.update(compute_current_year_overrides(c, workspace_input_dir(workspace_id), today=_platform_runtime.today()))
        if c.get('ytd_blend_applied', {}).get('flows_blended'):
            print(f"  Current year ({c['ytd_blend_applied']['current_year']}) blends YTD actuals through {c['ytd_blend_applied'].get('ytd_end')} with projected remainder.")
    except Exception as exc:
        print(f'Warning: YTD actuals blend for the current year failed (falling back to full-year projection): {exc}')
    _ropt = c.get('roth_optimization', {}) or {}
    if _ropt:
        print(f"  Selected Roth strategy: {_ropt.get('selected_label', c.get('roth_policy'))}")
    print(f'  Config contract: {c.get("config_contract_version")} from {c.get("config_contract_source")}')
    print(f'  Plan horizon: {c["plan_start"]} – {c["plan_end"]}')
    print(f'  ETF prices: {PRICE_CACHE}')
    pricing_diag = report_pricing_diagnostics(print_report=True)

    # Monte Carlo only runs when its optional module is enabled — this is the
    # "no logic executed" half of module gating.  With it off, mc_data is {} and
    # the always-on sheets that reference it (Exec Summary, Planning Levers)
    # suppress their MC-derived blocks instead of showing empty/zero results.
    run_mc = module_enabled(c, 'market_luck_stress_test')
    if run_mc:
        print('Running projection, validation, and Monte Carlo...')
    else:
        print('Running projection and validation (Monte Carlo disabled — market_luck_stress_test off)...')
    # User-facing builds must always produce artifacts, even when the plan has
    # unfunded cash gaps.  The validation summary is preserved in the workbook
    # and the KPI summary (build_results) so the user can review/fix the issue instead of
    # being blocked by a hard release gate.  Keep hard-gate behavior available
    # through run_projection_artifacts(..., enforce_release_gate=True) for tests
    # or CI-style release checks.
    artifacts = run_projection_artifacts(c, run_mc=run_mc, enforce_release_gate=False)
    c = artifacts.config
    rows = artifacts.rows
    mc_data = artifacts.mc_data
    validation_summary = artifacts.validation
    # WI-019 / ARC-003: one stdout line per swallowed derived-result step (WI-007's
    # config_contract_warnings); build_service.build_warnings_from_stdout carries them to the UI.
    for _warn in dict.fromkeys(str(w).replace('\n', ' ') for w in (c.get('config_contract_warnings') or [])):
        print(f'Build warning: {_warn}')
    print(f'  {len(rows)} rows; validation FAIL={validation_summary.get("fail_count")} WARN={validation_summary.get("warn_count")}')

    print('Building workbook...')
    wb = Workbook()
    wb.remove(wb.active)

    # ── Create all named sheets ───────────────────────────────────────────────
    # Sheet 3b (Holdings Detail) removed — holdings are in Sheet 3 Balance Sheet inline
    # Sheets owned by a disabled optional module are neither created nor built,
    # so no logic runs for them and they never reach the final layout.  The
    # `<sheet> in sheets` guards below key every optional build off this set.
    disabled_sheets = set()
    for _mkey, _mnames in OPTIONAL_MODULE_SHEETS.items():
        if not module_enabled(c, _mkey):
            disabled_sheets.update(_mnames)
    sheets = {}
    for name, _ in V5_LAYOUT:
        if name in disabled_sheets:
            continue
        ws = wb.create_sheet(name)
        sheets[name] = ws

    # Sheet 10's SS claim-age sweep is computed first so Sheet 1's headline
    # "Recommended SS Claim Age" reflects the same optimizer result instead
    # of a separately-maintained figure that can drift out of sync.  When the
    # Social Security optimizer module is off, ss_sweep stays None and Sheet 1
    # suppresses that headline.
    ss_sweep = None
    if '10. Social Security' in sheets:
        print('  Sheet 10 — Social Security')
        ss_sweep = build_sheet_social_security(sheets['10. Social Security'], c, rows)
    print('  Sheet 1 — Executive Summary')
    build_sheet_executive_summary(sheets['1. Executive Summary'], c, rows, mc_data, ss_sweep=ss_sweep)
    print('  Sheet 2 — Assumptions')
    build_sheet_assumptions(sheets['2. Assumptions'], c, rows)
    print('  Sheet 3 — Balance Sheet')
    build_sheet_balance_sheet(sheets['3. Balance Sheet'], c, rows)
    print('  Sheet 4 — Asset Allocation')
    build_sheet_asset_allocation(sheets['4. Asset Allocation'], c, rows)
    print('  Sheet 5 — Net Worth Projection')
    nw_cols = build_sheet_net_worth_projection(sheets['5. Net Worth Projection'], c, rows)
    print('  Sheet 6 — Cash Flow Projection')
    cf_cols = build_sheet_cash_flow_projection(sheets['6. Cash Flow Projection'], c, rows)
    # Recent Projections (Financial Insight) reads these two tables back from the sheets just written.
    projection_tables = read_projection_tables(sheets['5. Net Worth Projection'], nw_cols,
                                               sheets['6. Cash Flow Projection'], cf_cols, rows)
    if '7. Lifetime Tax' in sheets:
        print('  Sheet 7 — Lifetime Tax')
        build_sheet_lifetime_tax(sheets['7. Lifetime Tax'], c, rows)
    if '8. Charts Dashboard' in sheets:
        print('  Sheet 8 — Charts Dashboard')
        build_sheet_charts_dashboard(sheets['8. Charts Dashboard'], c, rows, mc_data)
    if '9. Retirement Strategy' in sheets:
        print('  Sheet 9 — Retirement Strategy')
        build_sheet_retirement_strategy(sheets['9. Retirement Strategy'], c, rows)
    if '11. Roth Conversion' in sheets:
        print('  Sheet 11 — Roth Conversion')
        build_sheet_roth_conversion(sheets['11. Roth Conversion'], c, rows)
    if '11C. HSA Drawdown' in sheets:
        print('  Sheet 11C — HSA Drawdown')
        build_sheet_hsa_drawdown(sheets['11C. HSA Drawdown'], c, rows)
    if '11B. Tax Capacity' in sheets:
        print('  Sheet 11B — Tax Capacity')
        build_sheet_tax_capacity(sheets['11B. Tax Capacity'], c, rows)
    if '12. Charitable Giving' in sheets:
        print('  Sheet 12 — Charitable Giving')
        build_sheet_charitable_giving(sheets['12. Charitable Giving'], c, rows)
    if '12B. Tax-Loss Harvesting' in sheets:
        print('  Sheet 12B — Tax-Loss Harvesting')
        build_sheet_tlh(sheets['12B. Tax-Loss Harvesting'], c, rows)
    if '12C. Gain Harvesting' in sheets:
        print('  Sheet 12C — Gain Harvesting')
        build_sheet_gain_harvest(sheets['12C. Gain Harvesting'], c, rows)
    if '13. State Residency' in sheets:
        print('  Sheet 13 — State Residency')
        build_sheet_state_residency(sheets['13. State Residency'], c, rows)
    if '14. Estate Plan' in sheets:
        print('  Sheet 14 — Estate Plan')
        build_sheet_estate_plan(sheets['14. Estate Plan'], c, rows)
    print('  Sheet 27 — Planning Levers')
    build_sheet_planning_levers(sheets['27. Planning Levers'], c, rows, mc_data)
    if '15. Market-Luck Stress Test' in sheets:
        print('  Sheet 15 — Monte Carlo')
        build_sheet_market_luck_stress(sheets['15. Market-Luck Stress Test'], c, rows, mc_data)
    if '16. Scenario Analysis' in sheets:
        print('  Sheet 16 — Scenario Analysis')
        build_sheet_scenario_analysis(sheets['16. Scenario Analysis'], c, rows)
    if '17. LTC Stress Test' in sheets:
        print('  Sheet 17 — LTC Stress Test')
        build_sheet_ltc_stress(sheets['17. LTC Stress Test'], c, rows)
    if '18. Survivor Stress Test' in sheets:
        print('  Sheet 18 — Survivor Stress Test')
        build_sheet_survivor_stress(sheets['18. Survivor Stress Test'], c, rows)
    if '19. Life Insurance' in sheets:
        print('  Sheet 19 — Life Insurance')
        build_sheet_life_insurance(sheets['19. Life Insurance'], c, rows)
    # #329 §1.2/§3.3 (W9): new sheet -- Divorce/QDRO gains a workbook
    # counterpart, reusing Sheet 16's own re-projection.
    if '39. Divorce QDRO Stress Test' in sheets:
        print('  Sheet 39 — Divorce / QDRO Stress Test')
        build_sheet_divorce_qdro_stress(sheets['39. Divorce QDRO Stress Test'], c, rows)
    if '20. RMD Audit' in sheets:
        print('  Sheet 20 — RMD Audit')
        build_sheet_rmd_audit(sheets['20. RMD Audit'], c, rows)
    if '22. Glossary' in sheets:
        print('  Sheet 22 — Glossary')
        build_sheet_glossary(sheets['22. Glossary'])
    if '23. Methodology' in sheets:
        print('  Sheet 23 — Methodology')
        build_sheet_methodology(sheets['23. Methodology'], c)
    if '24. Asset Location' in sheets:
        print('  Sheet 24 — Asset Location')
        build_sheet_asset_location(sheets['24. Asset Location'], c, rows)
    # W8b: both were unconditional -- the same W8a found on '24. Asset
    # Location' and '37. Current vs Proposed'. Once `module_key` is set on
    # their SHEET_REGISTRY entries, `disabled_sheets` prunes them out of
    # `sheets`, and an unguarded call KeyErrors the moment the Spending
    # Tracker / YTD switch that bundles them is turned off. Same membership
    # guard every other optional sheet in this function already uses.
    if '25. Account Reconciliation' in sheets:
        print('  Sheet 25 — Account Reconciliation')
        build_sheet_account_reconciliation(sheets['25. Account Reconciliation'], c, rows)
    if '29. Spending Summary' in sheets:
        print('  Sheet 29 — Spending Summary (taxonomy)')
        build_sheet_spending_summary(sheets['29. Spending Summary'], c)
    if '37. Current vs Proposed' in sheets:
        print('  Sheet 37 — Current vs. Proposed')
        build_sheet_current_vs_proposed(sheets['37. Current vs Proposed'], c, rows)
    if '26. Workbook Warnings' in sheets:
        print('  Sheet 26 — Workbook Warnings')
        build_sheet_workbook_warnings(sheets['26. Workbook Warnings'], c, rows)

    # ── Optional advanced planning modules ────────────────────────────────────
    # Built under legacy names like every other sheet. The OPTIONAL_MODULE_SHEETS
    # pruning above skips creation when the module's toggle is off (so these
    # `in sheets` guards no-op), and the FINAL_SHEET_RENAMES pass relabels the
    # survivors into their 2x / 3x section tabs.
    if '30. Education Funding' in sheets:
        print('  Sheet 30 — Education Funding')
        build_education_funding(sheets['30. Education Funding'], c, rows)
    if '31. Existing Life Insurance' in sheets:
        print('  Sheet 31 — Existing Life Insurance')
        build_existing_life(sheets['31. Existing Life Insurance'], c, rows)
    if '32. Disability Income' in sheets:
        print('  Sheet 32 — Disability Income')
        build_disability(sheets['32. Disability Income'], c, rows)
    if '33. P&C Umbrella' in sheets:
        print('  Sheet 33 — P&C Umbrella')
        build_pc_umbrella(sheets['33. P&C Umbrella'], c, rows)
    if '35. Equity Compensation' in sheets:
        print('  Sheet 35 — Equity Compensation')
        build_equity_comp(sheets['35. Equity Compensation'], c, rows)
    if '36. Special-Needs Planning' in sheets:
        print('  Sheet 36 — Special-Needs Planning')
        build_special_needs(sheets['36. Special-Needs Planning'], c, rows)
    if '34. Business Succession' in sheets:
        print('  Sheet 34 — Business Succession')
        build_business_succession(sheets['34. Business Succession'], c, rows)
    if '38. Housing Comparison' in sheets:
        print('  Sheet 38 — Housing Trajectory Comparison')
        build_sheet_housing_comparison(sheets['38. Housing Comparison'], c, rows)
    # WP12.7: present only while rental_property_income is on (module_key gate).
    if '40. Rental Properties' in sheets:
        print('  Sheet 40 — Rental Properties')
        build_sheet_rental(sheets['40. Rental Properties'], c, rows)
    # Present only while draw_forecast is on. Writes what GET /api/draw-forecast returns for this build's run.
    if '41. Draw Forecast' in sheets:
        print('  Sheet 41 — Draw Forecast')
        build_sheet_draw_forecast(sheets['41. Draw Forecast'], _draw_forecast_payload(artifacts.result_id))

    # QC last
    print('  Sheet 21 — Quality Control')
    qc('21. Quality Control', 'QC sheet itself has checks', True, f'{len(QC_CHECKS)} checks')
    build_sheet_quality_control(sheets['21. Quality Control'], QC_CHECKS, rows, c)

    # ── Final user-facing workbook layout ───────────────────────────────────
    # Build-time sheets use legacy stable names.  After all formulas/charts/QC
    # have been built, merge/rename/reorder into the user-facing numbered
    # section tabs requested by the workbook UI refactor.
    apply_final_workbook_structure(wb, c)

    # ── Numbered section navigation, tab colours, and sheet order ─────────────
    # Excel has a flat sheet-tab model, so the workbook mirrors the app's top
    # areas with visible divider tabs and lettered sheets ordered immediately
    # after each divider.  Excel/PDF remain output-only surfaces.
    # Prune each area to the sheets that actually survived module gating so a
    # divider never links to a removed sheet, and drop a section entirely when
    # none of its sheets remain.
    # #209/#210/#212/#228: area['sheets'] are STABLE names; sheets are already
    # renamed to their live final titles by apply_final_workbook_structure
    # above, so translate through this build's FINAL_SHEET_RENAMES before
    # checking presence/building the tab order.
    pruned_layout = []
    for area in WORKBOOK_SECTION_LAYOUT:
        present = [FINAL_SHEET_RENAMES.get(s, s) for s in area['sheets']]
        present = [s for s in present if s in wb.sheetnames]
        if present:
            pruned_layout.append({**area, 'sheets': present})
        else:
            _delete_sheet_if_present(wb, area['section'])

    for area in pruned_layout:
        section_name = area['section']
        if section_name not in wb.sheetnames:
            wb.create_sheet(section_name)
        build_workbook_section_divider(wb[section_name], area)

    FULL_LAYOUT = []
    for area in pruned_layout:
        FULL_LAYOUT.append((area['section'], area['code']))
        FULL_LAYOUT.extend((sheet_name, area['code']) for sheet_name in area['sheets']        )

    # Reorder sheets to match the FULL_LAYOUT order
    ordered_names = [name for name, _ in FULL_LAYOUT if name in wb.sheetnames]
    remainder = [s for s in wb.sheetnames if s not in set(ordered_names)]
    final_order = ordered_names + remainder

    for idx, name in enumerate(final_order):
        if name in wb.sheetnames:
            wb.move_sheet(name, offset=idx - wb.sheetnames.index(name))

    # Apply tab colours by section code
    for sheet_name, code in FULL_LAYOUT:
        if sheet_name in wb.sheetnames:
            color = SECTION_COLOR.get(code, NAVY)
            wb[sheet_name].sheet_properties.tabColor = color

    optimize_workbook_layout(wb)
    apply_numeric_centering(wb)
    apply_template_layout(wb)
    # User-managed per-column width overrides (Settings → Workbook Formatting)
    # are applied last so they win over both the heuristic pass and the
    # reference template.
    protected_width_columns = {}
    format_override_warning = None
    try:
        from .workbook_format_config import apply_overrides as _apply_format_overrides, apply_alignments as _apply_format_alignments, overridden_width_columns as _overridden_width_columns
        _apply_format_overrides(wb, sheet_renames=FINAL_SHEET_RENAMES)
        _apply_format_alignments(wb, sheet_renames=FINAL_SHEET_RENAMES)
        protected_width_columns = _overridden_width_columns(wb, sheet_renames=FINAL_SHEET_RENAMES)
    except Exception as _fmt_exc:  # never let optional formatting block a build
        # Surfaced in the KPI summary (build_results) below (not just printed) so a build
        # that silently drops every saved column-width/alignment override
        # shows up in the UI's Build Preflight panel instead of only a
        # console line nobody watching the app ever sees.
        format_override_warning = f'Workbook format overrides (column widths/alignment) were not applied: {_fmt_exc}'
        print(f'Warning: {format_override_warning}')

    # KPI computation (summary_data) and the KPI-history DB archive happen
    # here -- before any essential output artifact (workbook, HTML dashboard,
    # results model, the KPI summary (build_results), build_snapshot) is written to disk --
    # for the same reason checkpoint_sqlite_database() above runs before any
    # artifact write: src/server_services/build_service.py flags an artifact
    # "stale" whenever its mtime is older than the SQLite DB's mtime.
    # save_kpi_snapshot() below performs a real DB write (not just a WAL
    # checkpoint), so if it ran after the essential artifacts were saved, the
    # DB's mtime would advance past every artifact's and the build would look
    # stale to the UI the instant it finished -- lastBuildOk would flip back
    # to false right after a successful build, and downloadWithBuild()'s
    # retry-build path would never reach downloadFile().
    import json as _json
    build_id = _os.environ.get('RETIREMENT_SYSTEM_BUILD_ID', '')
    terminal = rows[-1] if rows else {}
    passed = sum(1 for _, _, status, _ in QC_CHECKS if status == 'PASS')
    qc_result = f'QC: {passed} / {len(QC_CHECKS)} PASS'
    summary_data: dict = {
        'build_id': build_id,
        'qc_result': qc_result,
        'h_name': str(c.get('h_name') or 'Member 1'),
        'w_name': str(c.get('w_name') or 'Member 2'),
        'h_nick': str(c.get('h_nick') or c.get('h_name') or 'Member 1'),
        'w_nick': str(c.get('w_nick') or c.get('w_name') or 'Member 2'),
        'terminal_nw': 0.0,
        'terminal_pretax_nw': 0.0,
        'terminal_roth_nw': 0.0,
        'lifetime_tax': 0.0,
        'lcv': 0.0,
        'lcv_all_in_including_taxes': 0.0,
        'eltr': 0.0,
        'fcv': 0.0,
        'eftr': 0.0,
        'npv_future_taxes': 0.0,
        'terminal_nw_mc_p5': 0.0,
        'total_roth_conversions': 0.0,
        'mc_success': 0.0,
        'after_tax_terminal_nw': 0.0,
        'after_tax_terminal_net_worth': 0.0,
        'terminal_deferred_pretax_tax': 0.0,
        'terminal_deferred_taxable_cap_gain_tax': 0.0,
        'terminal_taxable_unrealized_gain_est': 0.0,
        'terminal_taxable_basis_est': 0.0,
        'terminal_deferred_tax_total': 0.0,
        'terminal_estate_tax': 0.0,
        'post_tax_inheritance': 0.0,
        'validation_fail_count': int((validation_summary or {}).get('fail_count', 0) or 0),
        'validation_warn_count': int((validation_summary or {}).get('warn_count', 0) or 0),
        'validation_first_fail': (validation_summary or {}).get('first_fail'),
        'format_override_warning': format_override_warning,
        # WI-010 / WI-010a: limitation notices for this plan (display only).
        'limitation_notices': list(c.get('limitation_notices') or []),
        # W4-2 (N1) disclosure: surface the vectorized-vs-exact_scalar
        # approximation status on the KPI tile, not just the workbook's
        # "Model Risk Rating" headline (sheets_summary_builder.py already
        # reads mc_data['model_risk']). No calculation logic changes here --
        # display-only, sourced from governance.model_risk_rating() via
        # report_compute.run_projection_artifacts()'s advisor_readiness call.
        'mc_approximation_status': None,
        'mc_parity_tolerance_pp': None,
        'mc_success_within_tier_policy': None,
        'model_risk_rating': None,
        'model_risk_label': None,
        # #329 §4.5 path 1 (W10a): the Roth optimizer's own result, so the
        # Strategy > Optimize > Roth Conversion panel can show what the last
        # build concluded instead of being an input form with nothing on
        # screen to read. the KPI summary (build_results) is the artifact /api/summary
        # already serves, so this needs no new endpoint and survives a page
        # reload; nothing is recomputed here -- the value is a projection of
        # the RothStrategyResult contract attach_plan_result() already built.
        'roth_strategy_result': None,
        # #329 P6 (W10c): the Social Security claim-age sweep's winner, so the
        # Income & Social Security page can offer apply-to-plan on it. Same
        # artifact and same reasoning as roth_strategy_result above: a
        # projection of the sweep Sheet 10 already ran, not a second sweep.
        # Stays None when the Social Security optimizer module is off, exactly
        # as ss_sweep itself does -- an absent result is how the UI is told
        # there is nothing to apply.
        'social_security_timing_result': None,
    }
    try:
        from .summary_figures import roth_strategy_result_payload
        summary_data['roth_strategy_result'] = roth_strategy_result_payload(c)
    except Exception as _roth_payload_exc:
        print(f'Warning: Roth strategy result payload skipped (build continues): {_roth_payload_exc}')
    try:
        from .summary_figures import social_security_timing_payload
        summary_data['social_security_timing_result'] = social_security_timing_payload(ss_sweep, c)
    except Exception as _ss_payload_exc:
        print(f'Warning: Social Security timing payload skipped (build continues): {_ss_payload_exc}')
    try:
        after_tax_kpis = estimate_after_tax_terminal_net_worth(c, terminal)
        lifetime_tax = sum(float(r.get('total_tax', 0.0) or 0.0) for r in rows)
        total_roth_conversions = sum(float(r.get('roth_conv', 0.0) or 0.0) for r in rows)
        mc_success = float((mc_data or {}).get('success_rate', 0.0) or 0.0)
        baseline_lcv_eltr = compute_baseline_lcv_and_eltr(c, rows)
        future_fcv_eftr = compute_future_lcv_and_eftr(c, rows)
        model_risk = (mc_data or {}).get('model_risk') or {}
        summary_data.update({
            'terminal_nw': float(terminal.get('total_nw', 0.0) or 0.0),
            'terminal_pretax_nw': float(terminal.get('pretax_nw', 0.0) or 0.0),
            'terminal_roth_nw': float(terminal.get('roth_nw', 0.0) or 0.0),
            'lifetime_tax': lifetime_tax,
            'lcv': float(baseline_lcv_eltr.get('lcv', 0.0) or 0.0),
            # All-in companion to LCV: nominal lifetime spending + nominal
            # lifetime taxes paid + after-tax terminal transfer (PTI). LCV
            # itself intentionally stays tax-exclusive (spending + PTI) so it
            # stays comparable to the separate NPV-of-Future-Taxes dial
            # without double-counting; this figure is the "everything, incl.
            # taxes" total for users who want one all-in number. Both terms
            # are nominal/undiscounted, matching lcv's own convention.
            'lcv_all_in_including_taxes': float(baseline_lcv_eltr.get('lcv', 0.0) or 0.0) + lifetime_tax,
            'eltr': float(baseline_lcv_eltr.get('eltr', 0.0) or 0.0),
            'fcv': float(future_fcv_eftr.get('fcv', 0.0) or 0.0),
            'eftr': float(future_fcv_eftr.get('eftr', 0.0) or 0.0),
            'npv_future_taxes': float(baseline_lcv_eltr.get('npv_future_taxes', 0.0) or 0.0),
            'terminal_nw_mc_p5': float((mc_data or {}).get('terminal_total_nw', {}).get(5, 0.0) or 0.0),
            'total_roth_conversions': total_roth_conversions,
            'mc_success': mc_success,
            'mc_approximation_status': (mc_data or {}).get('mc_approximation_status'),
            'mc_parity_tolerance_pp': (mc_data or {}).get('mc_parity_tolerance_pp'),
            'mc_success_within_tier_policy': (mc_data or {}).get('success_rate_within_tier_policy'),
            'model_risk_rating': model_risk.get('rating') or (mc_data or {}).get('model_risk_rating'),
            'model_risk_label': model_risk.get('label'),
            'after_tax_terminal_nw': float(after_tax_kpis.get('after_tax_terminal_nw', 0.0) or 0.0),
            'after_tax_terminal_net_worth': float(after_tax_kpis.get('after_tax_terminal_net_worth', 0.0) or 0.0),
            'terminal_deferred_pretax_tax': float(after_tax_kpis.get('terminal_deferred_pretax_tax', 0.0) or 0.0),
            'terminal_deferred_taxable_cap_gain_tax': float(after_tax_kpis.get('terminal_deferred_taxable_cap_gain_tax', 0.0) or 0.0),
            'terminal_taxable_unrealized_gain_est': float(after_tax_kpis.get('terminal_taxable_unrealized_gain_est', 0.0) or 0.0),
            'terminal_taxable_basis_est': float(after_tax_kpis.get('terminal_taxable_basis_est', 0.0) or 0.0),
            'terminal_deferred_tax_total': float(after_tax_kpis.get('terminal_deferred_tax_total', 0.0) or 0.0),
            'terminal_estate_tax': float(after_tax_kpis.get('terminal_estate_tax', 0.0) or 0.0),
            'post_tax_inheritance': float(after_tax_kpis.get('post_tax_inheritance', 0.0) or 0.0),
        })
    except Exception as _kpi_exc:
        print(f'Warning: KPI computation for plan summary failed (defaults used): {_kpi_exc}')

    # Archive a small dated headline-KPI snapshot (Wave 1 item 1.15 --
    # documentation/archive/reports/SYSTEM_REVIEW_2026-08-31.md, finding F13). This is
    # comparison-only: no attribution logic, that is Wave 3's job once a real
    # snapshot series exists. Best-effort -- a snapshot failure must never
    # fail an otherwise-successful build.
    try:
        mc_terminal_pct = (mc_data or {}).get('terminal_total_nw') or {}
        frozen_today = _os.environ.get('RETIREMENT_SYSTEM_FROZEN_TODAY', '').strip()
        # Under a frozen clock (tests, and any reproducible-build run), date
        # the snapshot by the plan's projection basis date rather than the
        # moment the build subprocess happened to run, so two builds of the
        # same plan a week apart produce a comparable, sensibly-dated pair of
        # rows instead of two rows a few seconds apart under today's real date.
        kpi_created_at = f'{frozen_today}T00:00:00Z' if frozen_today else None
        kpi_payload = {
            'probability_of_success': summary_data.get('mc_success'),
            'terminal_nw_deterministic': summary_data.get('terminal_nw'),
            'terminal_nw_mc_median': mc_terminal_pct.get(50),
            'terminal_nw_mc_p10': mc_terminal_pct.get(10),
            'terminal_nw_mc_p90': mc_terminal_pct.get(90),
            'lifetime_tax': summary_data.get('lifetime_tax'),
            'lcv': summary_data.get('lcv'),
            'eltr': summary_data.get('eltr'),
            'fcv': summary_data.get('fcv'),
            'eftr': summary_data.get('eftr'),
            'total_roth_conversions': summary_data.get('total_roth_conversions'),
            'after_tax_terminal_nw': summary_data.get('after_tax_terminal_nw'),
            'npv_future_taxes': summary_data.get('npv_future_taxes'),
            'terminal_nw_mc_p5': mc_terminal_pct.get(5),
        }
        kpi_snapshot_id = save_kpi_snapshot(kpi_payload, build_id=build_id, created_at=kpi_created_at)
        print(f'KPI snapshot archived: {kpi_snapshot_id}')
    except Exception as _kpi_snap_exc:
        print(f'Warning: KPI snapshot archive failed (build continues): {_kpi_snap_exc}')
    # The KPI snapshot lives in app.db (WI-038), not in the plan file the build snapshots below,
    # so the checkpoint here only settles the plan file's own pending writes.
    checkpoint_sqlite_database(config_meta.get('plan_db') or config_meta.get('path'))

    # Widen any numeric column that would otherwise render "#####" at its
    # current width before row heights are computed from final widths --
    # except a column the user explicitly overrode above, which must keep
    # winning (#251).
    widen_overflowing_number_columns(wb, protected_columns=protected_width_columns)
    # Row heights are recomputed last, against the final column widths above,
    # so every row is as short as possible while still showing all of its
    # text (including text wrapped across merged cells).
    minimize_row_heights(wb)

    # Save workbook
    print(f'Saving workbook to {out_path}')
    wb.save(out_path)
    print(f'Workbook saved: {out_path}')
    _proj_path = write_or_clear_projection_tables(
        output_path_dir, projection_tables, build_id=build_id or 'local',
        built_at=_dt.now(_UTC).isoformat(timespec='seconds').replace('+00:00', 'Z'),
        owners=[str(c.get('h_nick') or c.get('h_name') or 'Member 1'),
                str(c.get('w_nick') or c.get('w_name') or 'Member 2')])
    if _proj_path:
        print(f'Projection tables saved: {_proj_path}')

    # Post-save XML patch: enlarges chart titles (openpyxl doesn't expose title
    # run-property font size directly) and refreshes chart caches. Best-effort:
    # the .xlsx itself is already valid and saved, so a patch failure must not
    # fail the whole build.
    try:
        _patch_result = post_save_patch(out_path)
        print(f'Workbook XML patch: {_patch_result}')
    except Exception as _patch_err:  # noqa: BLE001 - non-fatal, xlsx already saved
        print(f'WARNING: chart title XML patch failed ({_patch_err}); workbook build continues.')

    # Build offline HTML dashboard from the workbook and projection rows.
    build_html_dashboard(out_path, html_path, rows, c)
    print(f'HTML dashboard saved: {html_path}')

    # The Results Explorer model, KPI summary, build snapshot and report package are the build's
    # results: rows of the plan file's build_results table (summary_data and its KPI math were
    # computed above, before the workbook/HTML dashboard were saved -- see the comment there
    # for why).
    explorer_model = build_result_explorer_model(c, rows, mc_data)
    plan_input_fingerprint = _build_plan_input_fingerprint(base_dir, config_meta)
    plan_state = plan_input_fingerprint.get('plan_state', '')
    # The fingerprint above is the last read of the plan: end the read transaction so the
    # snapshot copy below checkpoints and copies a plan file no reader of this build holds.
    plan_read.release()
    snapshot = make_build_snapshot(
        output_path_dir,
        build_id=build_id,
        plan_input_fingerprint=plan_input_fingerprint,
        plan_state=plan_state,
        summary=summary_data,
        explorer=explorer_model,
        system_settings=_system_settings_record((config_meta or {}).get('app_db')),
        pricing=pricing_diag,
        sqlite_db_path=(config_meta or {}).get('plan_db') or (config_meta or {}).get('path'),
        calc_code=calc_code_fingerprint(),
    )
    package = build_report_package(
        output_path_dir,
        build_id=build_id,
        summary=summary_data,
        results_model=explorer_model,
        build_snapshot=snapshot,
        pricing=pricing_diag,
    )
    write_build_results(
        build_id or 'local', path=plan_read.path, plan_state=plan_state,
        summary=summary_data, explorer=explorer_model, package=package, snapshot=snapshot, pricing=pricing_diag,
    )
    print(f'Build results written to the plan file ({snapshot.get("artifact_count", 0)} artifacts)')

    print('Build complete.')
    return out_path


if __name__ == '__main__':
    main()
