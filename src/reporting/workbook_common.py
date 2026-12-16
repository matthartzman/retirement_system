
"""
Retirement, Tax & Estate Plan Builder — v5 Institutional
Workbook/report orchestration layer. Financial engines live in extracted modules.
"""

import csv, math, random, datetime, sys, traceback
from copy import copy
from collections import defaultdict
from functools import lru_cache

from .. import taxes as _td  # consolidated from tax_data
from .. import core as _ar  # consolidated from account_registry
from .. import core as _aa  # consolidated from account_access
from .. import optimization as _ao  # consolidated from allocation_optimizer
from ..core import (  # W1-02: explicit names (replaces a wildcard import); sheet modules import these from here
    ASSET_CLASS_RETURNS,
    FEDERAL_BRACKETS_BASE_YEAR,
    IRMAA_TIERS_BASE_YEAR,
    NIIT_THRESHOLD,
    STATE_TAX_RULES,
    TAX_BASE_YEAR,
    annuity_cash_income,
    col_factors,
    deflate_to_present,
    estate_exemption_dsue_kwargs,
    federal_cst_exclusion,
    indexed_federal_estate_exemption,
    inflate_brackets,
    ltcg_tax_on_gain,
    marginal_rate,
    resolved_state_estate_exemption,
    salt_cap,
    standard_deduction,
    state_estate_tax,
    state_income_tax,
    supported_states,
)
from ..market_data import PRICE_CACHE, fetch_price, price_source, pricing_diagnostics, pricing_source_summary, report_pricing_diagnostics  # consolidated from market_data_providers

import openpyxl
from openpyxl import Workbook
from openpyxl.styles import (PatternFill, Font, Alignment, Border, Side,
                              numbers as xl_numbers)
from openpyxl.utils import get_column_letter
from openpyxl.comments import Comment
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.series import SeriesLabel
from openpyxl.chart.shapes import GraphicalProperties

# ─────────────────────────────────────────────────────────────────────────────
# 1.  DATA INPUT
# ─────────────────────────────────────────────────────────────────────────────
from ..data_io import parse_client, build_plan_from_json  # consolidated from data_parser
from ..config_backend import load_active_config  # Version 7 active CSV/JSON/YAML/SQLite config loader
from ..workspace_context import workspace_output_dir, workspace_input_dir, sanitize_id
from ..report_compute import prepare_config_from_sectioned_data, run_projection_artifacts

# ─────────────────────────────────────────────────────────────────────────────
# 2.  LIVE PRICE FETCHING
# ─────────────────────────────────────────────────────────────────────────────
# Implemented in market_data_providers.py and imported above.

# ─────────────────────────────────────────────────────────────────────────────
# 3.  STYLE HELPERS
# ─────────────────────────────────────────────────────────────────────────────

NAVY   = '1F3864'
BLUE   = '2E75B6'
ORANGE = 'C55A11'
GREEN  = '375623'
GRAY   = 'F2F2F2'
LGRAY  = 'D9D9D9'
DGRAY  = '595959'
GOLD   = 'FFC000'
RED    = 'C00000'
WHITE  = 'FFFFFF'
YELLOW_INPUT = 'FFFF00'
BLUE_TEXT    = '0000FF'

THIN = Side(style='thin')
MED  = Side(style='medium')

def thin_border():
    return Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

def fill(hex_color):
    return PatternFill('solid', fgColor=hex_color)

def body_font(bold=False, color='000000', size=10):
    return Font(name='Arial', bold=bold, color=color, size=size)

def input_style(ws, cell):
    cell.fill = PatternFill('solid', fgColor=YELLOW_INPUT)
    cell.font = Font(name='Arial', color=BLUE_TEXT, size=10)
    cell.border = thin_border()


@lru_cache(maxsize=None)
def _cached_font(bold: bool, fg: str):
    return Font(name='Arial', bold=bold, color=fg, size=10)


@lru_cache(maxsize=None)
def _cached_alignment(align: str):
    return Alignment(horizontal=align, vertical='center')


@lru_cache(maxsize=None)
def _cached_fill(bg: str):
    return fill(bg)


@lru_cache(maxsize=None)
def _cached_border():
    return thin_border()


FMT_DOLLAR   = '$#,##0;($#,##0);"-"'
FMT_DOLLAR_K = '$#,##0;($#,##0);"-"'
# Cash Flow / Net Worth sheets: amounts strictly between -$1 and $1 are
# rounding noise, not real dollars, so they display as "-" like an exact zero
# instead of "$0"/"($0)". Excel custom formats allow two bracketed
# conditions, so this bands the outer sections to |value| >= 1.
FMT_DOLLAR_ZERO_BAND = '[>=1]$#,##0;[<=-1]($#,##0);"-"'
FMT_PCT      = '0.0%'
FMT_YEAR     = '0'
FMT_INT      = '#,##0'
# Normalized 0-100 candidate-ranking score (not a dollar amount — see FMT_DOLLAR
# for the underlying weighted-dollar objective value it is derived from).
FMT_SCORE    = '0.0"/100"'

class Formula(str):
    """A string that is meant to be a spreadsheet formula. Everything else written through ``write_cell``,
    ``write_hdr`` or ``section_title`` stays text, even when it starts with ``=`` (W2-16: imported names and
    notes must never reach a workbook as a live formula). Build one with ``write_formula`` or ``Formula('=...')``."""


def _keep_text(cell, value):
    """openpyxl types any string starting with ``=`` as a formula; a plain string must stay a string."""
    if isinstance(value, str) and value.startswith('=') and not isinstance(value, Formula):
        cell.data_type = 's'
    return cell


def write_hdr(ws, row, col, text, bg=NAVY, fg=WHITE, bold=True, span=1, size=11):
    c = _keep_text(ws.cell(row=row, column=col, value=text), text)
    c.fill = fill(bg)
    c.font = Font(name='Arial', bold=bold, color=fg, size=size)
    c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    c.border = thin_border()
    if span > 1:
        ws.merge_cells(start_row=row, start_column=col,
                       end_row=row, end_column=col+span-1)
    return c

def write_cell(ws, row, col, value, fmt=None, bold=False, bg=None, fg='000000',
               align='left', border=True):
    c = _keep_text(ws.cell(row=row, column=col, value=value), value)
    c.font = _cached_font(bold, fg)
    c.alignment = _cached_alignment(align)
    if border:
        c.border = _cached_border()
    if bg:
        c.fill = _cached_fill(bg)
    if fmt:
        c.number_format = fmt
    return c

def write_formula(ws, row, col, formula, **kwargs):
    """``write_cell`` for a formula the code itself built (never for imported text)."""
    return write_cell(ws, row, col, Formula(formula), **kwargs)

def section_title(ws, row, text, span=8, bg=None):
    ws.row_dimensions[row].height = 22
    c = _keep_text(ws.cell(row=row, column=1, value=text), text)
    c.fill = fill(bg or NAVY)
    c.font = Font(name='Arial', bold=True, color=WHITE, size=13)
    c.alignment = Alignment(horizontal='left', vertical='center')
    if span > 1:
        ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)

# ─────────────────────────────────────────────────────────────────────────────
# 4.  DATA PARSING
# ─────────────────────────────────────────────────────────────────────────────
# Implemented in data_parser.py and imported above.

# ─────────────────────────────────────────────────────────────────────────────
# 5.  TAX / ANNUITY HELPERS
# ─────────────────────────────────────────────────────────────────────────────
# Engine primitives are imported from engine_core.py. Workbook/reporting code must
# not carry separate financial implementations.

# ─────────────────────────────────────────────────────────────────────────────
# 6.  (removed — see item 2.16 below)
# ─────────────────────────────────────────────────────────────────────────────
# Finding A11 (system review 2026-08-31): this used to re-export project,
# monte_carlo, optimize_roth_conversion_strategy, run_scenario, and
# essential_discretionary_floor_check from planning_engines, so sheet
# builders reached the engine *through* this reporting-layer module instead
# of importing it directly -- hiding the real dependency. monte_carlo and
# optimize_roth_conversion_strategy had no importers anywhere (dead
# re-exports); project/run_scenario/essential_discretionary_floor_check's
# two real importers (sheets_stress.py, sheets_current_vs_proposed.py) now
# import from ..planning_engines directly (item 2.16).

# ─────────────────────────────────────────────────────────────────────────────
# 9.  WORKBOOK BUILDER
# ─────────────────────────────────────────────────────────────────────────────

SECTION_COLOR = {
    '1': '2E75B6',  # Reports — blue
    '2': '7030A0',  # Optimizers — purple
    '3': '548235',  # Comparisons — green
    '4': 'C00000',  # Risks — red
    '5': 'B45F06',  # System — amber
    'H': '4472C4',  # Hidden/helper sheets — medium blue
}

# Final workbook tab layout. Excel exposes one flat tab strip, so visible
# section-summary tabs are numbered sequentially and their child tabs use
# section-letter labels (1A, 1B, ...). The source builders still create the
# legacy numbered sheets first; workbook_builder.apply_final_workbook_structure
# then merges/relabels/reorders them into this presentation layout.
#
# #209/#210/#212/#228: the 'sheets' lists below are STABLE (build-time/legacy)
# names, in the physical tab order the final workbook should show them in --
# NOT final letters. Final letters (1A, 2J, 3F, ...) are computed fresh every
# build from SHEET_LETTER_ORDER + whichever sheets actually survived module
# gating (compute_final_sheet_renames, below), so a disabled module closes its
# letter gap instead of leaving one, and every consumer keyed off a sheet name
# (format overrides/alignments, template layout, cross-reference text) reads
# through the same live FINAL_SHEET_RENAMES mapping instead of a hand-typed
# dict that can silently drift out of sync with what the section list says.
# WORKBOOK_SECTION_LAYOUT, SHEET_LETTER_ORDER, SHEET_DISPLAY_TITLES, and
# V5_LAYOUT are all derived from module_catalog.SHEET_REGISTRY -- the single
# source of truth for sheet identity (system review 2026-08-04, architect
# finding `sheet-identity-scattered-across-five-tables`). See the field
# documentation on SHEET_REGISTRY/SheetSpec in module_catalog.py.
#
# 'H' is not a section code: it marks hidden/helper sheets ('16. Scenario
# Analysis', '26. Workbook Warnings') that are created and dispatched but
# deliberately absent from the visible nav (no `section`/`letter_prefix`).
from ..module_catalog import SHEET_REGISTRY as _SHEET_REGISTRY
from ..module_catalog import CATALOG as _CATALOG, WHOLE_PLAN as _WHOLE_PLAN, DOMAINS as _DOMAINS

_SECTION_META = {
    '1': ('1. Reports', 'Read-only plan reports and advisor-review outputs.'),
    '2': ('2. Optimizers', 'Decision-support modules and optimization outputs.'),
    '3': ('3. Comparisons', "Alternatives the user named, scored side by side — no search."),
    '4': ('4. Risks', 'Stress tests and the protection decisions they motivate.'),
    '5': ('5. Reference', 'Plan data snapshot, assumptions, reconciliation, quality control, RMD audit, methodology, and glossary.'),
}


def sheet_topic(name):
    """Topic (catalog domain) a stable sheet name belongs to (design
    2026-09-24 §9.1/§1.3): the owning module's domain, or "Reports & Review" for a
    sheet with no module (Plan Data, Assumptions, Balance Sheet, ...).
    """
    spec = _SHEET_REGISTRY.get(name)
    module_key = spec.module_key if spec is not None else None
    if module_key and module_key in _CATALOG:
        return _CATALOG[module_key].domain
    return _WHOLE_PLAN


def _derive_sheet_tables(registry):
    """Derive (V5_LAYOUT, WORKBOOK_SECTION_LAYOUT, SHEET_LETTER_ORDER,
    SHEET_DISPLAY_TITLES, SHEET_SLUGS) from SHEET_REGISTRY.
    tests/test_sheet_table_consistency.py pins the resulting shape against the
    pre-registry hand-typed tables -- if this derivation goes wrong, that test
    (not just a build failure) is what should catch it.
    """
    v5_layout = [(name, spec.v5_code) for name, spec in registry.items()
                 if spec.v5_code is not None]

    by_section = defaultdict(list)
    by_letter = defaultdict(list)
    display_titles = {}
    slugs = {}
    for name, spec in registry.items():
        # #332 W-F Task F6 (design 2026-09-24 §9.1): within a section, sheets
        # order by Topic first, then by the existing section_rank/letter_rank
        # -- letters stay derived, so the tab strip shows both facets
        # (answer-type number, Topic sequence). Both by_section (drives
        # physical tab order) and by_letter (drives letter assignment) get
        # the same Topic prefix so a sheet's letter always matches its
        # physical position.
        #
        # Section 1 (Reports) is the exception: it reads as a narrative
        # (Executive Summary, Net Worth, Cash Flow, Balance Sheet, Lifetime
        # Taxes, Charts, Spending Summary), so it orders by rank alone.
        topic_rank = _DOMAINS.index(sheet_topic(name))
        if spec.section is not None:
            by_section[spec.section].append(
                ((0 if spec.section == '1' else topic_rank, spec.section_rank), name))
        if spec.letter_prefix is not None:
            by_letter[spec.letter_prefix].append(
                ((0 if spec.letter_prefix == '1' else topic_rank, spec.letter_rank), name))
        if spec.display is not None:
            display_titles[name] = spec.display
        slugs[name] = spec.slug

    section_layout = [
        {
            'section': _SECTION_META[code][0],
            'code': code,
            'description': _SECTION_META[code][1],
            'sheets': [name for _rank, name in sorted(by_section[code])],
        }
        for code in sorted(_SECTION_META)
    ]
    letter_order = {
        prefix: [name for _rank, name in sorted(entries)]
        for prefix, entries in by_letter.items()
    }
    return v5_layout, section_layout, letter_order, display_titles, slugs


V5_LAYOUT, WORKBOOK_SECTION_LAYOUT, SHEET_LETTER_ORDER, SHEET_DISPLAY_TITLES, _SHEET_SLUGS = (
    _derive_sheet_tables(_SHEET_REGISTRY)
)



# ─────────────────────────────────────────────────────────────────────────────
# Optional-module gating
# ─────────────────────────────────────────────────────────────────────────────
# OPTIONAL_MODULE_SHEETS, module_enabled, effective_enabled_modules, and
# module_status moved to src/module_catalog.py (A9): config_service needs
# module_status for the UI's gating payload but must not import this
# openpyxl-backed reporting package to get it. module_catalog has no such
# dependency, and now owns the gating logic outright instead of this module
# reaching into module_catalog.prerequisite_outputs via a lazy import.
# Only OPTIONAL_MODULE_SHEETS/module_enabled are re-imported here - the sheet
# builders (via the explicit imports each converted to in A8) are the only
# things in this package that still need them; effective_enabled_modules and
# module_status have no caller left in src/reporting. (SHEET_REGISTRY itself
# was imported earlier, above WORKBOOK_SECTION_LAYOUT, since the four derived
# sheet-identity tables need it before this point in the module.)
from ..module_catalog import OPTIONAL_MODULE_SHEETS, module_enabled, plan_flag_enabled


# ─────────────────────────────────────────────────────────────────────────────
# Final user-facing sheet relabeling — single source of truth.
#
# Everything that turns a legacy build-time sheet name (V5_LAYOUT, e.g.
# "4. Asset Allocation") into the numbered/lettered name a user sees
# (WORKBOOK_SECTION_LAYOUT, e.g. "2B. Asset Allocation") lives here so
# workbook_builder.apply_final_workbook_structure and any other consumer
# (e.g. dashboard.py's post-build sheet lookups) share one definition instead
# of re-deriving or re-guessing the same rename.
# ─────────────────────────────────────────────────────────────────────────────

# Populated fresh every build by refresh_final_sheet_renames(wb) -- starts
# empty so an accidental read before the first refresh fails loudly (empty
# lookups) instead of silently returning stale data from a previous build.
FINAL_SHEET_RENAMES: dict = {}


def compute_final_sheet_renames(wb) -> dict:
    """#209/#210/#212/#228: compute {stable_name: final_name} fresh from the
    sheets that actually survived module gating in this build. Letters are
    assigned densely (A, B, C, ... with no gaps) per SHEET_LETTER_ORDER's
    canonical order, using only the sheets present in `wb` -- so disabling a
    module closes its letter gap instead of leaving one, and the same
    computed mapping is reused everywhere a final sheet name is needed
    (rename, cross-reference text, format overrides/alignments, template
    layout) instead of each place re-deriving or hand-typing it.

    #329 P2 (W2): also dual-keys the same final name under the sheet's
    letter-independent `slug` (module_catalog.SheetSpec.slug), so
    `FINAL_SHEET_RENAMES[slug]` always resolves regardless of which letter
    this build assigned. The stable-name key stays primary -- it is what
    `wb.sheetnames`, persisted format overrides, and _replace_text_refs'
    in-cell substring search all key off -- the slug key is additive.
    """
    renames = {}
    present = set(wb.sheetnames)
    for prefix, ordered in SHEET_LETTER_ORDER.items():
        idx = 0
        for stable in ordered:
            if stable not in present:
                continue
            idx += 1
            letter = get_column_letter(idx)
            title = SHEET_DISPLAY_TITLES.get(stable, stable)
            final_title = f'{prefix}{letter}. {title}'
            renames[stable] = final_title
            slug = _SHEET_SLUGS.get(stable)
            if slug:
                renames[slug] = final_title
    return renames


def refresh_final_sheet_renames(wb) -> dict:
    """Recompute and install this build's FINAL_SHEET_RENAMES. Must run once,
    early in apply_final_workbook_structure, before anything reads final
    sheet names (rename pass, cross-reference text, format/template lookups)."""
    FINAL_SHEET_RENAMES.clear()
    FINAL_SHEET_RENAMES.update(compute_final_sheet_renames(wb))
    return FINAL_SHEET_RENAMES


# #209/#210/#212/#228: "Sheet N" -> the STABLE name whose live final label
# should replace it. The actual final label is resolved fresh at
# sheet_num_label_replacements() call time via FINAL_SHEET_RENAMES, not
# hand-typed here, so it can't go stale when a module toggle shifts letters.
_SHEET_NUM_TO_STABLE = {
    3: '3. Balance Sheet',
    4: '4. Asset Allocation',
    5: '5. Net Worth Projection',
    6: '6. Cash Flow Projection',
    7: '7. Lifetime Tax',
    8: '8. Charts Dashboard',
    9: 'S-Corp vs LLC',
    10: '10. Social Security',
    11: '11. Roth Conversion',
    12: '12. Charitable Giving',
    13: '13. State Residency',
    14: '14. Estate Plan',
    15: '15. Market-Luck Stress Test',
    # W3 (#329 O10): LTC Stress Test is split back out of Life Insurance, so
    # "Sheet 17" now resolves to its own tab again, not the sheet it used to
    # be merged into.
    17: '17. LTC Stress Test',
    18: '18. Survivor Stress Test',
    19: '19. Life Insurance',
    20: '20. RMD Audit',
    21: '21. Quality Control',
    22: '22. Glossary',
    23: '23. Methodology',
    24: '4. Asset Allocation',
    25: '25. Account Reconciliation',
}


def sheet_num_label_replacements() -> dict:
    """Build the 'Sheet N' -> final-label text-replacement map fresh from this
    build's live FINAL_SHEET_RENAMES. Call only after refresh_final_sheet_renames."""
    def final(stable):
        # #329 P2 (W2): resolved through the slug, per the design's naming of
        # this table as one of the things that must route through
        # FINAL_SHEET_RENAMES[slug] -- equivalent in value to keying on
        # `stable` directly (compute_final_sheet_renames dual-keys both to
        # the same final title) but makes the slug the canonical lookup.
        slug = _SHEET_SLUGS.get(stable, stable)
        return FINAL_SHEET_RENAMES.get(slug, stable)
    out = {f'Sheet {n}': final(stable) for n, stable in _SHEET_NUM_TO_STABLE.items()}
    out['Sheet 13 & 14'] = f"{final('13. State Residency')} & {final('14. Estate Plan')}"
    out['Sheet 17) shows'] = f"{final('17. LTC Stress Test')} shows"
    out['Sheet 16'] = 'Scenario Analysis'
    out['Sheet 26'] = 'Workbook Warnings'
    return out

CSV_LABEL_REPLACEMENTS = {
    'Plan Data CSV': 'database-backed Plan Data',
    'stored in database-backed Plan Data': 'stored in database-backed Plan Data',
    'CSV Current': 'Current database setting',
    'CSV:': 'App setting:',
    'set in CSV': 'configured in the app',
    'set in client data CSV': 'configured in the app',
    'client_assets.csv': 'Plan Data import/export',
    'client_holdings.csv': 'holdings data',
    'All CSV scenarios': 'All configured scenarios',
    'CSV scenarios': 'configured scenarios',
    'CSV policy rows': 'configured policy rows',
    'CSV Forced Actions': 'configured Forced Actions',
    'reasonable salary $60K on $290K income': 'reasonable salary $60K on $290K income',
    'Required ($60,000 set in CSV)': 'Required ($60,000 configured in the app)',
    'Set enabled:TRUE in [DAF][Settings] of CSV': 'Enable DAF in Plan Data / System',
    'add enabled:TRUE to CSV': 'enable in Plan Data / System',
    'per CSV': 'per configured',
    'CSV settings:': 'Configured settings:',
    'expert CSV assumptions': 'expert import assumptions',
}


def _rename_final_sheets(wb):
    """Apply FINAL_SHEET_RENAMES: retitle each surviving legacy sheet in place."""
    for old, new in FINAL_SHEET_RENAMES.items():
        if old in wb.sheetnames:
            if new in wb.sheetnames:
                wb.remove(wb[new])
            wb[old].title = new


def _replace_text_refs(wb):
    """Rewrite legacy sheet-name/number/CSV mentions inside cell text to match
    the final relabeled sheet names, using the tables above as the single
    source of truth for what each legacy reference now reads."""
    # #329 P2 (W2): search only the stable-name half of FINAL_SHEET_RENAMES,
    # not the dual-keyed slug half. Sheet builders write stable names (long,
    # punctuated, e.g. '11B. Tax Capacity') into cell prose, never slugs, and
    # a slug is a short snake_case fragment ('tax_capacity', 'pc_umbrella')
    # that a raw substring pass could accidentally match inside unrelated
    # existing text (an internal identifier, a QC check name). Restricting
    # the search set to real dict keys of SHEET_REGISTRY keeps this pass as
    # safe as it was before slugs existed; FINAL_SHEET_RENAMES[slug] is still
    # resolved into the value on the stable-name side, so the design's
    # "resolve through FINAL_SHEET_RENAMES[slug]" holds for what gets
    # written, just not for what gets searched.
    text_replacements = {name: FINAL_SHEET_RENAMES[name]
                          for name in _SHEET_REGISTRY if name in FINAL_SHEET_RENAMES}
    text_replacements.update(sheet_num_label_replacements())
    text_replacements.update(CSV_LABEL_REPLACEMENTS)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                val = cell.value
                if not isinstance(val, str):
                    continue
                new_val = val
                for old, new in text_replacements.items():
                    new_val = new_val.replace(old, new)
                if new_val != val:
                    cell.value = new_val


QC_CHECKS = []   # [(sheet_name, check, status, detail)]

def qc(sheet, check, passed, detail=''):
    QC_CHECKS.append((sheet, check, 'PASS' if passed else 'FAIL', detail))

# ─────────────────────────────────────────────────────────────────────────────
# Sheet builders
# ─────────────────────────────────────────────────────────────────────────────

# ─────────────────────────────────────────────────────────────────────────────
# Workbook-wide readability pass
# ─────────────────────────────────────────────────────────────────────────────
def _display_len(value):
    """Approximate rendered character length for data-driven sizing."""
    if value is None:
        return 0
    if isinstance(value, (int, float)):
        return 10
    s = str(value)
    if s.startswith('='):
        return min(len(s), 10)
    return max(len(line) for line in s.splitlines() or [''])


def _is_textual(value):
    if value is None:
        return False
    return isinstance(value, str) and not value.startswith('=')


def _is_heading_row(ws, row_idx, max_col=None):
    """Identify rows that should not determine column width.

    Table headers and merged section titles are excluded, but label/value rows
    are kept as data even when bold/fill styling is applied.

    ``max_col``: pass the caller's already-computed ``ws.max_column`` when
    scanning many rows in a loop -- it's an O(cell count) scan with no
    internal caching, so recomputing it fresh per row turns a whole-sheet
    scan quadratic.
    """
    if row_idx <= 2:
        return True
    if max_col is None:
        max_col = ws.max_column
    cells = [ws.cell(row=row_idx, column=c) for c in range(1, max_col + 1)]
    nonblank = [c for c in cells if c.value not in (None, '')]
    if not nonblank:
        return False
    for mr in ws.merged_cells.ranges:
        if mr.min_row <= row_idx <= mr.max_row and mr.min_col == 1 and (mr.max_col - mr.min_col + 1) >= 3:
            return True
    if len(nonblank) >= 3:
        bold = sum(1 for c in nonblank if c.font and c.font.bold)
        filled = sum(1 for c in nonblank if c.fill and c.fill.fill_type)
        if bold >= max(2, len(nonblank) * 0.5) or filled >= max(2, len(nonblank) * 0.5):
            return True
    return False


def optimize_workbook_layout(wb, target_total_width=118):
    """Apply workbook-wide sizing using data rows, not headings.

    Caps are intentionally expressed in Excel character units approximating the
    requested pixels: dollars <= 71px (~9.4 chars), integer columns <= 40px
    (~5 chars), label-style text columns <= ~36 chars, and narrative/notes
    columns (a column whose longest cell exceeds narrative_threshold) <= ~46
    chars. Headings are wrapped within those caps and do not widen columns.

    Text-cap calibration: derived from a reference workbook
    (groups_accounts.xlsx) whose author hand-set column widths. Short/coded
    columns there were sized to ~1.0x their longest value (e.g. a 34-char
    category column got a 33.1-char width) rather than the ~28-char cap this
    algorithm used previously — so text_cap is raised to 36 to stop clipping
    ordinary label columns. Free-text notes columns in that same file held up
    to 141 characters but were still only given ~27-46 char widths (~0.33x
    ratio, not a full fit) — so genuinely long narrative columns get their own
    higher-but-still-capped narrative_cap (46) instead of sharing text_cap,
    trading a bit of width for far fewer wrapped lines per row.
    """
    import math as _math
    from copy import copy as _copy
    from openpyxl.styles import Alignment as _Alignment

    dollar_cap = (71 - 5) / 7
    text_cap = 36.0
    narrative_cap = 46.0
    narrative_threshold = 60  # column max content length beyond which it's treated as free-text notes, not a label
    int_cap = (40 - 5) / 7
    pct_cap = 7.5
    num_cap = 12.0
    min_text = 10.0
    min_dollar = (71 - 5) / 7  # 71 px minimum for dollar columns
    min_int = 4.4
    min_num = 7.0

    def _header_text(ws, col):
        vals = []
        for r in range(1, min(ws.max_row, 12) + 1):
            val = ws.cell(r, col).value
            if isinstance(val, str) and val.strip():
                vals.append(val.lower())
        return ' '.join(vals)

    def _cell_len(cell):
        val = cell.value
        if val is None:
            return 0
        if isinstance(val, (int, float)):
            fmt = (cell.number_format or '').lower()
            if '$' in fmt or 'accounting' in fmt:
                return 10
            if '%' in fmt:
                return 6
            if float(val).is_integer():
                return len(str(int(abs(val)))) + (1 if val < 0 else 0)
            return 9
        return _display_len(val)

    def _classify(ws, col, cells):
        vals = [c.value for c in cells if c.value not in (None, '')]
        header = _header_text(ws, col)
        if not vals:
            return 'text'
        if any(isinstance(v, str) and not v.startswith('=') for v in vals):
            return 'text'
        if all(isinstance(v, (int, float)) for v in vals):
            nf = ' '.join((c.number_format or '') for c in cells).lower()
            if '$' in nf or 'accounting' in nf or any(k in header for k in ('$','amount','value','balance','tax','cash','income','spend','expense','asset','liability','net worth','rmd','ira','roth','trust','portfolio','withdrawal','premium','deduction','contribution')):
                return 'dollar'
            if '%' in nf or any(k in header for k in ('percent','%','rate','probability','success')):
                return 'percent'
            if all(float(v).is_integer() for v in vals):
                if any(k in header for k in ('year','age','item','#','count','row')) or max(abs(float(v)) for v in vals) < 10000:
                    return 'integer'
            return 'number'
        return 'text'

    for ws in wb.worksheets:
        if getattr(ws, 'sheet_state', 'visible') != 'visible':
            continue
        max_row = ws.max_row or 1
        max_col = ws.max_column or 1
        heading_rows = {r for r in range(1, max_row + 1) if _is_heading_row(ws, r, max_col)}
        specs = {}
        for col in range(1, max_col + 1):
            cells = [ws.cell(r, col) for r in range(1, min(max_row, 400) + 1)
                     if r not in heading_rows and ws.cell(r, col).value not in (None, '')]
            kind = _classify(ws, col, cells)
            lengths = sorted([_cell_len(c) for c in cells] or [0])
            p85 = lengths[int((len(lengths) - 1) * 0.85)] if lengths else 0
            max_len = max(lengths or [0])
            if kind == 'dollar':
                width = max(min_dollar, min(dollar_cap, p85 + 1)); wrap = False
            elif kind == 'integer':
                width = max(min_int, min(int_cap, p85 + 1)); wrap = False
            elif kind == 'percent':
                width = max(5.5, min(pct_cap, p85 + 1)); wrap = False
            elif kind == 'text':
                # Genuinely long free-text (notes/descriptions) gets a wider
                # cap than short labels/category names, since squeezing 100+
                # character narrative into a label-width column just produces
                # excessively tall wrapped rows.
                cap = narrative_cap if max_len > narrative_threshold else text_cap
                width = max(min_text, min(cap, (p85 + 2) if p85 else 14)); wrap = True
            else:
                width = max(min_num, min(num_cap, p85 + 1)); wrap = False
            ws.column_dimensions[get_column_letter(col)].width = round(width, 1)
            specs[col] = (kind, width, wrap, max_len)

        if specs and max(specs) <= 18:
            total_width = sum(width for _kind, width, _wrap, _max_len in specs.values())
            if total_width > target_total_width:
                mins = {
                    'text': 8.0,
                    'dollar': min_dollar,
                    'integer': min_int,
                    'percent': 5.5,
                    'number': 6.0,
                }
                shrinkable = sum(max(0.0, width - mins.get(kind, 6.0)) for kind, width, _wrap, _max_len in specs.values())
                if shrinkable > 0:
                    factor = min(1.0, (total_width - target_total_width) / shrinkable)
                    for col, (kind, width, wrap, max_len) in list(specs.items()):
                        floor = mins.get(kind, 6.0)
                        new_width = width - max(0.0, width - floor) * factor
                        ws.column_dimensions[get_column_letter(col)].width = round(new_width, 1)
                        specs[col] = (kind, new_width, wrap, max_len)

        for row_idx in range(1, max_row + 1):
            max_lines = 1
            any_wrap = False
            for col, (kind, width, wrap, _) in specs.items():
                cell = ws.cell(row_idx, col)
                if cell.value in (None, ''):
                    continue
                if kind == 'text' or row_idx in heading_rows:
                    # Standard vertical alignment across every sheet: 'center'.
                    # Wrapped multi-line text cells still center vertically
                    # rather than pinning to the top, so a wrapped notes cell
                    # lines up visually with its single-line neighbors in the
                    # same row instead of looking anchored high.
                    old = cell.alignment or _Alignment()
                    cell.alignment = _Alignment(
                        horizontal=old.horizontal,
                        vertical='center',
                        text_rotation=old.text_rotation,
                        wrap_text=True,
                        shrink_to_fit=old.shrink_to_fit,
                        indent=old.indent,
                    )
                    any_wrap = True
                    effective_width = width
                    for mr in ws.merged_cells.ranges:
                        if mr.min_row <= row_idx <= mr.max_row and mr.min_col <= col <= mr.max_col:
                            effective_width = sum(specs.get(c, ('text', width, True, 0))[1] for c in range(mr.min_col, mr.max_col + 1))
                            break
                    text = str(cell.value)
                    lines = 0
                    for line in text.splitlines() or ['']:
                        lines += max(1, _math.ceil(len(line) / max(effective_width, 1)))
                    max_lines = max(max_lines, min(lines, 6))
                else:
                    # Numeric column kinds: dollars/percents/generic numbers are
                    # right-aligned, integers/years/ages centered; all vertically
                    # centered. Only fill alignment that is currently unset so any
                    # deliberate per-cell alignment from sheet builders is preserved.
                    old = cell.alignment or _Alignment()
                    if old.horizontal is None:
                        cell.alignment = _Alignment(
                            horizontal='center' if kind == 'integer' else 'right',
                            vertical='center',
                            text_rotation=old.text_rotation,
                            wrap_text=False,
                            shrink_to_fit=old.shrink_to_fit,
                            indent=old.indent,
                        )
            if any_wrap:
                ws.row_dimensions[row_idx].height = min(90, max(15, max_lines * (18 if row_idx <= 2 else 15)))

        if ws.title in {FINAL_SHEET_RENAMES.get('4. Asset Allocation', '2C. Asset Allocation'), '4. Asset Allocation'}:
            for row_idx in (211, 285):
                cell = ws.cell(row=row_idx, column=1)
                old = cell.alignment or _Alignment()
                cell.alignment = _Alignment(
                    horizontal=old.horizontal,
                    vertical=old.vertical or 'top',
                    text_rotation=old.text_rotation,
                    wrap_text=True,
                    shrink_to_fit=old.shrink_to_fit,
                    indent=old.indent,
                )
            # Height is no longer forced here: minimize_row_heights() sizes
            # every wrapped row (including these) from actual content once
            # final column widths are known.

    return wb


def apply_numeric_centering(wb):
    """Percentages and 2-4 digit plain numbers (ages, years, counts, ranks...)
    are always centered horizontally, overriding whatever alignment the
    individual sheet builder set. Dollar-formatted cells are left untouched
    (they stay right-aligned) since the rule only covers %/plain numbers.
    """
    from openpyxl.styles import Alignment as _Alignment
    for ws in wb.worksheets:
        if getattr(ws, 'sheet_state', 'visible') != 'visible':
            continue
        for row in ws.iter_rows():
            for cell in row:
                val = cell.value
                if val is None:
                    continue
                nf = (cell.number_format or '').strip()
                if not nf or nf.lower() == 'general':
                    continue
                is_percent = '%' in nf
                is_plain_int = (not is_percent and '$' not in nf
                                 and 'accounting' not in nf.lower()
                                 and set(nf) <= set('0#,;()- '))
                center = False
                if is_percent:
                    center = True
                elif is_plain_int and isinstance(val, (int, float)):
                    digits = len(str(int(abs(val))))
                    if 2 <= digits <= 4:
                        center = True
                if not center:
                    continue
                old = cell.alignment or _Alignment()
                cell.alignment = _Alignment(
                    horizontal='center',
                    vertical=old.vertical or 'center',
                    text_rotation=old.text_rotation,
                    wrap_text=old.wrap_text,
                    shrink_to_fit=old.shrink_to_fit,
                    indent=old.indent,
                )
    return wb


# ─────────────────────────────────────────────────────────────────────────────
# Exact column widths / row heights from the reference formatting workbook
# ─────────────────────────────────────────────────────────────────────────────
# Captured once from "template for column widths and height.xlsx" (hand-tuned
# by the user) into the reference database, keyed by sheet's STABLE (build-time) name,
# so the build doesn't depend on any external file's path at run time.
from src.stores.ref_getters.template_layout import template_layout_data as _template_layout_data


def _load_template_layout():
    """Load template layout from the reference database."""
    try:
        return _template_layout_data()
    except Exception:
        return {}


TEMPLATE_LAYOUT = _load_template_layout()


def apply_template_layout(wb):
    """Pin exact column widths and row heights captured from the reference
    formatting workbook, keyed by each sheet's STABLE (build-time) name --
    section-divider sheets ("1. Reports", ...) are never renamed and are
    looked up by their own (already-stable) title.

    #209/#210/#212/#228: resolves each worksheet's current (final, computed
    this build) title back to its stable key via FINAL_SHEET_RENAMES, so a
    template entry keeps applying to the same sheet even when module gating
    shifts its letter.

    Runs after optimize_workbook_layout so its heuristic sizing is the
    fallback for any column/row the template doesn't specify (e.g. columns
    added by data that wasn't present when the template was captured). The
    row heights pinned here are themselves a starting point, not final: they
    get recomputed by minimize_row_heights() once every column-width pass
    (including user overrides from Settings -> Workbook Formatting) has run,
    since a pinned height only matches the template's own column widths.
    """
    # #329 P2 (W2): FINAL_SHEET_RENAMES is dual-keyed by stable name and by
    # slug (same final value under both). Inverting the whole dict would let
    # the slug-keyed entries clobber the stable-keyed ones (same value, so
    # whichever key is iterated last wins) and hand back a slug where a
    # stable name is required below -- restrict the inversion to the real
    # SHEET_REGISTRY keys, exactly as _replace_text_refs does.
    final_to_stable = {FINAL_SHEET_RENAMES[name]: name
                        for name in _SHEET_REGISTRY if name in FINAL_SHEET_RENAMES}
    for ws in wb.worksheets:
        stable_key = final_to_stable.get(ws.title, ws.title)
        spec = TEMPLATE_LAYOUT.get(stable_key)
        if not spec:
            continue
        for letter, width in spec.get('cols', {}).items():
            ws.column_dimensions[letter].width = width
        for row_str, height in spec.get('rows', {}).items():
            ws.row_dimensions[int(row_str)].height = height
    return wb


def _format_sections(fmt):
    """Split an Excel number-format string on ';' outside quoted literals,
    e.g. '$#,##0;($#,##0);"-"' -> ['$#,##0', '($#,##0)', '"-"']."""
    sections = []
    current = []
    in_quotes = False
    for ch in fmt:
        if ch == '"':
            in_quotes = not in_quotes
            current.append(ch)
        elif ch == ';' and not in_quotes:
            sections.append(''.join(current))
            current = []
        else:
            current.append(ch)
    sections.append(''.join(current))
    return sections


def _pick_format_section(sections, value):
    """Excel's positional positive/negative/zero section convention. Doesn't
    evaluate explicit [condition] brackets (e.g. FMT_DOLLAR_ZERO_BAND's
    '[>=1]...;[<=-1]...' pair) -- those still resolve correctly for genuinely
    positive/negative/zero values, just not for the narrow banded range
    in-between, which is an acceptable gap for a column-width estimate."""
    if len(sections) >= 3:
        if value > 0:
            return sections[0]
        if value < 0:
            return sections[1]
        return sections[2]
    if len(sections) == 2:
        return sections[0] if value >= 0 else sections[1]
    return sections[0]


def _strip_format_condition(section):
    if section.startswith('[') and ']' in section:
        return section[section.index(']') + 1:]
    return section


def _needed_number_width(value, fmt):
    """Character width Excel needs to display `value` under number-format
    `fmt` without collapsing to "#####". Handles this workbook's actual
    format vocabulary (FMT_DOLLAR/FMT_PCT/FMT_INT/FMT_SCORE and similar
    $/%/#,##0 custom formats, including accounting-style parenthesized
    negatives and literal zero/banded sections like "-") rather than
    Excel's full format-string grammar."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    fmt = (fmt or '').strip()
    if not fmt or fmt.lower() == 'general':
        return None
    section = _strip_format_condition(_pick_format_section(_format_sections(fmt), v))

    literal_len = 0
    unquoted = []
    in_quotes = False
    for ch in section:
        if ch == '"':
            in_quotes = not in_quotes
            continue
        if in_quotes:
            literal_len += 1
        else:
            unquoted.append(ch)
    unquoted = ''.join(unquoted)

    if not any(ch in '0#' for ch in unquoted):
        # Purely literal section (e.g. the zero/banded "-" case) -- no
        # number is rendered at all.
        return max(literal_len, 1)

    is_percent = '%' in unquoted
    is_dollar = '$' in unquoted
    decimals = 0
    if '.' in unquoted:
        for ch in unquoted.split('.', 1)[1]:
            if ch in '0#':
                decimals += 1
            else:
                break
    grouped = ',' in unquoted.split('.', 1)[0]

    magnitude = abs(v) * 100 if is_percent else abs(v)
    number_str = f'{magnitude:,.{decimals}f}' if grouped else f'{magnitude:.{decimals}f}'
    width = len(number_str) + literal_len
    if is_dollar:
        width += 1
    if is_percent:
        width += 1
    if v < 0:
        width += 2 if '(' in unquoted else 1
    return width


def widen_overflowing_number_columns(wb, buffer=0.6, protected_columns=None):
    """Widen any column whose formatted numeric content would render as
    Excel's "#####" overflow indicator at its current width.

    Must run after every width-setting pass (heuristic sizing, the reference
    template, and user overrides from Settings -> Workbook Formatting) --
    each of those can shrink a numeric column purely to hit a target total
    width or to match a pinned template value, without checking whether the
    result still fits that column's actual formatted values. It must also
    run before minimize_row_heights(), so any widening here is reflected in
    that pass's final-column-width-dependent wrap calculations for text
    merged across the same columns.

    `protected_columns` (#251): {sheet title: {column letters}} the caller
    has resolved to a saved user width override (see workbook_format_config.
    overridden_width_columns). apply_overrides() is documented to run "last
    so user edits always win" -- this pass runs after it, so without this
    exclusion it would silently re-widen a column the user deliberately
    narrowed (accepting the "#####" tradeoff, e.g. to keep a sheet printable
    on one page), defeating the override the moment that build's data
    happened to overflow it. A merged range is skipped as a whole if its
    first column is protected, since widening only ever touches that column.
    """
    DEFAULT_WIDTH = 8.43  # Excel's default column width when none is set
    protected_columns = protected_columns or {}

    for ws in wb.worksheets:
        if getattr(ws, 'sheet_state', 'visible') != 'visible':
            continue
        max_row = ws.max_row or 0
        max_col = ws.max_column or 0
        if not max_row or not max_col:
            continue
        protected = protected_columns.get(ws.title) or set()

        merge_span = {(mr.min_row, mr.min_col): mr for mr in ws.merged_cells.ranges}
        needed_by_first_col = {}
        for row_idx in range(1, max_row + 1):
            for c in range(1, max_col + 1):
                cell = ws.cell(row_idx, c)
                if isinstance(cell.value, bool) or not isinstance(cell.value, (int, float)):
                    continue
                needed = _needed_number_width(cell.value, cell.number_format)
                if needed is None:
                    continue
                needed += buffer
                mr = merge_span.get((row_idx, c))
                span = range(mr.min_col, mr.max_col + 1) if mr else range(c, c + 1)
                first = span[0]
                if get_column_letter(first) in protected:
                    continue
                current = sum(
                    float(dim.width) if (dim := ws.column_dimensions.get(get_column_letter(cc))) and dim.width
                    else DEFAULT_WIDTH
                    for cc in span
                )
                if needed > current:
                    shortfall = needed - current
                    prior = needed_by_first_col.get(first, 0.0)
                    needed_by_first_col[first] = max(prior, shortfall)

        for col, shortfall in needed_by_first_col.items():
            letter = get_column_letter(col)
            dim = ws.column_dimensions.get(letter)
            current = float(dim.width) if (dim and dim.width) else DEFAULT_WIDTH
            ws.column_dimensions[letter].width = round(current + shortfall, 1)

    return wb


def minimize_row_heights(wb):
    """Shrink (or grow) every content row to the minimum height that fully
    displays its text at the sheet's FINAL column widths.

    Must run last, after every column-width pass (heuristic, template,
    user overrides), since how many lines a wrapped cell needs depends on
    the width it will actually render at. Handles text merged across
    multiple columns (the wrap width is the merged range's combined column
    width) and, for robustness, text merged across multiple rows (the
    needed height is spread across the spanned rows). Rows with no cell
    content are left untouched so chart-anchor spacer rows aren't disturbed.
    """
    import math as _math
    from collections import defaultdict

    EXCEL_MAX_ROW_HEIGHT = 409.0  # points; Excel's own hard ceiling
    LINE_PAD = 4.0  # points of padding per line, above the raw font size
    # Extra top+bottom breathing room per cell (~a few pixels at 96 DPI),
    # beyond the per-line leading above. LINE_PAD only adds space between/
    # around individual lines; without a separate margin term a wrapped (or
    # row-spanning merged) block could compute to exactly the height its text
    # occupies with zero cushion above the first line or below the last,
    # which Excel can render as the top/bottom line looking clipped against
    # the cell border even though every character technically fits. Added
    # once per cell (not per line) so it doesn't compound with line count.
    CELL_VPAD = 3.0
    DEFAULT_WIDTH = 8.43  # Excel's default column width when none is set
    # #249: Excel's column-width unit is defined by the MAXIMUM DIGIT width of
    # the default font ("0"-"9", ~7px wide in Calibri 11) -- but wrapped prose
    # is mostly lowercase letters and spaces, which average ~5.5px wide, so a
    # real line fits noticeably more characters than a naive 1-char-per-width-
    # unit count assumes. Undercounting capacity here was the actual bug behind
    # "rows aren't minimized": every wrapped narrative cell was estimated at
    # ~1.3x more lines than Excel will actually wrap it into, inflating every
    # row that holds one. 1.3 is the digit-width/average-char-width ratio for
    # Calibri 11; deliberately conservative (under-crediting slightly) so a
    # cell can only end up a bit taller than needed, never clipped.
    CHARS_PER_WIDTH_UNIT = 1.3
    # CHARS_PER_WIDTH_UNIT above was calibrated against generic lowercase
    # prose, but this workbook's cells are packed with dollar figures and
    # short ALL-CAPS/Title-Case labels -- digits, uppercase letters, and
    # financial symbols ($%#&) render measurably WIDER than the average
    # lowercase character that ratio assumes (Excel's column-width unit is
    # itself defined by a digit's width, and uppercase/financial symbols run
    # close to or wider than a digit). A single flat ratio under-counts
    # lines for number/caps-heavy text -- e.g. Executive Summary C26 ("Face
    # value $250K-$500K covers facility care risk; avoids...") measured at
    # 97 raw characters against a ~105-character flat-ratio capacity and was
    # predicted (wrongly) to fit on one line, clipping it to a single-line
    # row. Weight digit/uppercase/financial-symbol characters at 1.15
    # width-units each instead of folding them into the narrow-prose ratio.
    import string as _string
    WIDE_CHARS = set(_string.digits) | set(_string.ascii_uppercase) | set('$%#&')
    WIDE_CHAR_WIDTH_UNITS = 1.15

    def _weighted_text_width(s):
        narrow_width = 1.0 / CHARS_PER_WIDTH_UNIT
        return sum(WIDE_CHAR_WIDTH_UNITS if ch in WIDE_CHARS else narrow_width for ch in s)

    for ws in wb.worksheets:
        if getattr(ws, 'sheet_state', 'visible') != 'visible':
            continue
        max_row = ws.max_row or 0
        max_col = ws.max_column or 0
        if not max_row or not max_col:
            continue

        col_width = {}
        sheet_default = getattr(ws.sheet_format, 'defaultColWidth', None) or DEFAULT_WIDTH
        for c in range(1, max_col + 1):
            dim = ws.column_dimensions.get(get_column_letter(c))
            col_width[c] = float(dim.width) if (dim and dim.width) else float(sheet_default)

        merge_span = {(mr.min_row, mr.min_col): mr for mr in ws.merged_cells.ranges}

        row_needed = defaultdict(float)
        for row_idx in range(1, max_row + 1):
            for c in range(1, max_col + 1):
                cell = ws.cell(row_idx, c)
                if cell.value in (None, ''):
                    continue
                font_size = float(cell.font.size) if (cell.font and cell.font.size) else 10.0
                line_pt = font_size + LINE_PAD
                mr = merge_span.get((row_idx, c))
                col_span = range(mr.min_col, mr.max_col + 1) if mr else range(c, c + 1)
                row_span = range(mr.min_row, mr.max_row + 1) if mr else range(row_idx, row_idx + 1)
                wrap = bool(cell.alignment and cell.alignment.wrap_text)
                # Numbers/dates render as one unbroken token (no spaces to
                # wrap at), so Excel never splits them across lines even with
                # wrap_text on -- only word-wrappable strings actually grow a
                # row. Measuring a raw float's repr would otherwise wildly
                # overstate the height a numeric cell needs. Formula cells are
                # also strings in openpyxl (e.g. '=MIN(0.30,MAX(-0.30,...))')
                # but Excel wraps the DISPLAYED result, not the formula
                # source -- measuring the source text the same way inflated
                # rows full of short-result formulas (Planning Levers'
                # rank/impact columns) to several times their needed height.
                is_formula = isinstance(cell.value, str) and cell.value.startswith('=')
                if wrap and isinstance(cell.value, str) and not is_formula:
                    eff_width = max(sum(col_width.get(cc, DEFAULT_WIDTH) for cc in col_span), 1.0)
                    lines = 0
                    for line in (cell.value.splitlines() or ['']):
                        lines += max(1, _math.ceil(_weighted_text_width(line) / eff_width))
                    lines = max(1, lines)
                else:
                    lines = 1
                per_row_pts = (lines * line_pt + CELL_VPAD) / max(1, len(row_span))
                for r in row_span:
                    if per_row_pts > row_needed[r]:
                        row_needed[r] = per_row_pts

        for row_idx, pts in row_needed.items():
            ws.row_dimensions[row_idx].height = round(min(EXCEL_MAX_ROW_HEIGHT, pts), 1)

    return wb


# Wave 5 ARC-5 (system review 2026-09-07): this used to be
# `[name for name in globals() if not name.startswith("__")]`, which re-exported
# every stdlib/openpyxl name this module merely imports for its own use (csv,
# math, random, sys, traceback, json, Border, Side, xl_numbers, ...) alongside
# its genuine public surface. Every real consumer already does an explicit
# `from .workbook_common import (name, ...)` (grep `workbook_common import \(`
# under src/reporting/), so `__all__` had no actual effect on any importer --
# but a wildcard-import consumer added later would have silently inherited
# that entire junk-drawer surface. This list is exactly the names those
# explicit imports draw on today; add a name here only when a new consumer
# actually imports it.
__all__ = [
    "ASSET_CLASS_RETURNS",
    "Alignment",
    "BLUE",
    "BarChart",
    "Comment",
    "DGRAY",
    "FEDERAL_BRACKETS_BASE_YEAR",
    "FINAL_SHEET_RENAMES",
    "FMT_DOLLAR",
    "FMT_DOLLAR_ZERO_BAND",
    "FMT_INT",
    "FMT_PCT",
    "FMT_SCORE",
    "FMT_YEAR",
    "Font",
    "GOLD",
    "GRAY",
    "GREEN",
    "GraphicalProperties",
    "IRMAA_TIERS_BASE_YEAR",
    "LGRAY",
    "NAVY",
    "NIIT_THRESHOLD",
    "OPTIONAL_MODULE_SHEETS",
    "ORANGE",
    "PRICE_CACHE",
    "PatternFill",
    "PieChart",
    "QC_CHECKS",
    "RED",
    "Reference",
    "SECTION_COLOR",
    "STATE_TAX_RULES",
    "SeriesLabel",
    "TAX_BASE_YEAR",
    "V5_LAYOUT",
    "WHITE",
    "WORKBOOK_SECTION_LAYOUT",
    "Workbook",
    "_aa",
    "_ao",
    "_rename_final_sheets",
    "_replace_text_refs",
    "_td",
    "annuity_cash_income",
    "apply_numeric_centering",
    "apply_template_layout",
    "body_font",
    "col_factors",
    "copy",
    "datetime",
    "defaultdict",
    "deflate_to_present",
    "fetch_price",
    "fill",
    "get_column_letter",
    "estate_exemption_dsue_kwargs",
    "federal_cst_exclusion",
    "indexed_federal_estate_exemption",
    "inflate_brackets",
    "input_style",
    "load_active_config",
    "ltcg_tax_on_gain",
    "marginal_rate",
    "minimize_row_heights",
    "module_enabled",
    "optimize_workbook_layout",
    "plan_flag_enabled",
    "prepare_config_from_sectioned_data",
    "price_source",
    "pricing_diagnostics",
    "pricing_source_summary",
    "qc",
    "refresh_final_sheet_renames",
    "resolved_state_estate_exemption",
    "run_projection_artifacts",
    "salt_cap",
    "sanitize_id",
    "section_title",
    "sheet_topic",
    "standard_deduction",
    "state_estate_tax",
    "state_income_tax",
    "supported_states",
    "thin_border",
    "widen_overflowing_number_columns",
    "workspace_input_dir",
    "workspace_output_dir",
    "write_cell",
    "write_formula",
    "write_hdr",
    "report_pricing_diagnostics",
]
