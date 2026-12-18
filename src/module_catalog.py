"""Module catalog — the single source of truth for the Inputs/Outputs reframing.

This is the codified form of ``documentation/archive/MODULE_REFRAMING_INPUTS_OUTPUTS.md``
(v2). It classifies every workbook output module by the *question it answers*
and records, for each, the inputs and prerequisite outputs it needs plus a
demand band. Later phases (UI page gating, prerequisite auto-selection, section
ordering) consume this instead of the scattered hand-written guards.

Design constraints:

* **Zero heavy dependencies.** This module imports nothing beyond the stdlib so
  it can be loaded and validated without pulling in the reporting/engine stack
  (numpy, openpyxl, …). ``OPTIONAL_MODULE_SHEETS`` and the ``module_enabled``/
  ``module_status`` gating functions (A9) live here rather than in
  ``src.reporting.workbook_common`` for the same reason: ``config_service``
  needs per-module gating status for the UI without importing that
  openpyxl-backed package. ``workbook_common`` imports these back from here.
* **Additive.** Nothing here changes existing behavior yet. It provides the data
  and the resolver API that the follow-up phases wire in.

Two top-level categories:

* **Inputs** (:data:`INPUT_MODULES`) — the plan's facts, assumptions, and the
  levers the household controls. Consumed, never recommended.
* **Outputs** (:data:`CATALOG`) — the optional/selectable modules. Each produces
  exactly one *kind* of result.

The five output kinds, defined by the question each answers, with the axis that
separates the two that used to blur together:

    Optimization changes a variable the household *controls* (a lever).
    Stress test changes a variable *outside* their control (a risk).
"""
from __future__ import annotations

import os
from collections import namedtuple
from dataclasses import dataclass, field
from typing import Dict, FrozenSet, List, Optional, Tuple

# ─────────────────────────────────────────────────────────────────────────────
# Output kinds and demand bands
# ─────────────────────────────────────────────────────────────────────────────
PROJECTION = "projection"
OPTIMIZATION = "optimization"
COMPARISON = "comparison"
PROTECTION = "protection"
STRESS_TEST = "stress_test"
WORKSHEET = "worksheet"
DIAGNOSTICS = "diagnostics"
REFERENCE = "reference"

KINDS = (PROJECTION, OPTIMIZATION, COMPARISON, PROTECTION, STRESS_TEST,
         WORKSHEET, DIAGNOSTICS, REFERENCE)

KIND_QUESTION = {
    PROJECTION:      "What happens to the plan as-is over time?",
    OPTIMIZATION:    "What controllable lever should I change, and by how much?",
    COMPARISON:      "Of the alternatives I named, which scores better?",
    PROTECTION:      "How much coverage should I hold against this risk?",
    STRESS_TEST:     "Does the plan survive events outside my control?",
    WORKSHEET:       "What do the figures computed elsewhere add up to?",
    DIAGNOSTICS:     "Is the model itself trustworthy?",
    REFERENCE:       "What inputs and methods produced this?",
}

# ── Answer types (#332 §1.2) ─────────────────────────────────────────────────
# The user-facing vocabulary for `kind`: what SHAPE of answer a module gives,
# in the words a person (not a developer) would use. The workbook's lettered
# groups are a CONSEQUENCE of this vocabulary, not a second fact typed beside
# it -- KIND_LETTER_PREFIX below is derived from KIND_ANSWER_TYPE's order in
# ANSWER_TYPES, so renumbering the workbook groups means editing ANSWER_TYPES
# in one place.
ANSWER_TYPES = ("Reports", "Optimizers", "Comparisons", "Risks", "Reference")
KIND_ANSWER_TYPE: Dict[str, str] = {
    # Worksheets (Current vs Proposed, Planning Levers) answer "how do these
    # alternatives compare?", so they file under Comparisons, not Reports.
    PROJECTION: "Reports", WORKSHEET: "Comparisons",
    OPTIMIZATION: "Optimizers", COMPARISON: "Comparisons",
    STRESS_TEST: "Risks", PROTECTION: "Risks",
    DIAGNOSTICS: "Reference", REFERENCE: "Reference",
}

# ── Gate kinds (#330 §5.3, W6) ───────────────────────────────────────────────
# HOW a module is switched on, which is a different question from what it
# produces (`kind`) or what it concerns (`domain`).
#
#   module_toggle — a build-gating boolean in client_optional_functions.csv.
#                   The switch lives on Plan Features; `gate_ref` is None
#                   because the module key IS the toggle's identity.
#   plan_flag     — an ordinary plan row that other rows are semantically
#                   nested under, and which lives beside the fields it
#                   governs (HELOC's flag sits with the credit limit and the
#                   draw-year). The switch renders where its data is, never on
#                   Plan Features, so there is one writer per value.
#
# The two must stay distinct at the point of STORAGE -- a plan flag is plan
# data and travels with the household's CSV, a module toggle is a build
# preference -- and unified at the point of USE, which is what this pair of
# fields buys: `stepGatedByOptionalModule()` no longer needs to know which
# mechanism gates a step, only that the catalog declares one.
GATE_MODULE_TOGGLE = "module_toggle"
GATE_PLAN_FLAG = "plan_flag"
GATE_KINDS = (GATE_MODULE_TOGGLE, GATE_PLAN_FLAG)

# ── Domains (#330 §4.2) ──────────────────────────────────────────────────────
# The second, independent axis: `kind` is the shape of the answer a module
# produces, `domain` is the part of life it concerns. The workbook groups by
# kind (a flat Excel tab strip); the Plan Features switch nav groups by domain
# (the user is asking "is this about me"). NEITHER IS DERIVABLE FROM THE OTHER:
# Housing Comparison is an OPTIMIZATION in the Housing & Property domain,
# Monte Carlo a STRESS_TEST in Investments, Lifetime Taxes a PROJECTION
# in Taxes. validate() asserts every module declares both, separately.
# WP1.1 (T-P7): domains carry the left-nav group names. Investments became
# "Investments & Property" and Whole Plan became "Reports & Review". Housing &
# Property stays a separate Plan Features topic (its nav group dissolved in
# #338, so there is no nav name to adopt) and DOMAINS keeps its order: it
# drives the workbook's within-section sheet order, which must not move.
INCOME_BENEFITS = "Income & Benefits"
SPENDING = "Spending"
HOUSING_PROPERTY = "Housing & Property"
INVESTMENTS = "Investments & Property"
TAXES = "Taxes"
INSURANCE_CARE = "Insurance & Care"
ESTATE_LEGACY = "Estate & Legacy"
FAMILY_BUSINESS = "Family & Business"
WHOLE_PLAN = "Reports & Review"

DOMAINS = (INCOME_BENEFITS, SPENDING, HOUSING_PROPERTY, INVESTMENTS, TAXES,
           INSURANCE_CARE, ESTATE_LEGACY, FAMILY_BUSINESS, WHOLE_PLAN)

# High demand → obscure, five bands (ordered most- to least-common).
HIGH = "high"
MEDIUM_HIGH = "medium_high"
MEDIUM = "medium"
LOW = "low"
NICHE = "niche"

DEMAND_BANDS = (HIGH, MEDIUM_HIGH, MEDIUM, LOW, NICHE)
DEMAND_RANK = {band: i for i, band in enumerate(DEMAND_BANDS)}

# ── Feature tiers (design 2026-10-04 §4, WP1.2) ─────────────────────────────
# A tier is a starting set of switches, cumulative: Standard holds everything
# Simple does, and so on. `OutputModule.tier` is the SMALLEST tier whose preset
# turns the feature on; :func:`tier_preset` (WP5.1) reads it to build each tier's
# starting set of switches. Always-on core modules and the reference sheets carry
# SIMPLE because every tier builds them.
SIMPLE = "simple"
STANDARD = "standard"
ADVANCED = "advanced"
EXPERT = "expert"

TIERS = (SIMPLE, STANDARD, ADVANCED, EXPERT)
TIER_RANK = {tier: i for i, tier in enumerate(TIERS)}

# ``What-If``'s side-by-side layout is a *presentation mode*; the fact that it
# scores alternatives the user supplied is its `kind` (COMPARISON, #329 §3.1,
# promoted from this flag). Same string on purpose — the flag was a half-built
# version of the kind — but they answer different questions: `mode` is how the
# sheet is laid out, `kind` is what the sheet is. validate() asserts the flag
# only ever appears on a COMPARISON module.
MODE_COMPARISON = "comparison"

# ─────────────────────────────────────────────────────────────────────────────
# Input modules (the control/fact surface every Output draws from)
# ─────────────────────────────────────────────────────────────────────────────
# "files" names the plan datasets (csv_exchange.DATASETS keys) the module reads, not CSV files.
INPUT_MODULES: Dict[str, Dict[str, object]] = {
    "household":       {"label": "Household & timing",     "files": ["plan_rows"]},
    "income":          {"label": "Income",                 "files": ["plan_rows"]},
    "spending":        {"label": "Spending",               "files": ["plan_rows", "spending_budget_lines"]},
    "assets":          {"label": "Assets & liquidity",     "files": ["plan_rows"]},
    "liabilities":     {"label": "Liabilities",            "files": ["liabilities"]},
    "holdings":        {"label": "Holdings & lots",        "files": ["holdings", "security_master"]},
    "planning_levers": {"label": "Planning Levers",        "files": ["plan_rows", "target_allocation"]},
    "insurance_estate":{"label": "Insurance & estate",     "files": ["plan_rows"]},
    "business":        {"label": "Business",               "files": ["plan_rows"]},
    "assumptions":     {"label": "Assumptions (economic/tax)", "files": ["reference_data/*", "tax_law_v10.json"]},
    "pricing":         {"label": "Market pricing",         "files": ["security_master"]},
    "ytd":             {"label": "YTD actuals",            "files": ["ytd_transactions", "ytd_account_setup"]},
    "toggles":         {"label": "Module toggles",         "files": ["plan_rows"]},
}

ALL_INPUTS: Tuple[str, ...] = tuple(INPUT_MODULES)


# ─────────────────────────────────────────────────────────────────────────────
# Output module spec
# ─────────────────────────────────────────────────────────────────────────────
RequiredInput = Tuple[str, Tuple[str, ...]]  # (input_module_id, (specific elements, ...))
# (module_key, what this module loses when that module is off). The second half
# is a noun phrase that reads inside "Turning X off also removes ___" -- see
# OutputModule.degrades_without and _soft() below.
SoftDependency = Tuple[str, str]


@dataclass(frozen=True)
class OutputModule:
    key: str
    name: str
    kind: str
    demand: str
    description: str
    # `domain` is required (validate() asserts it) but declared with a default
    # so it can be passed by keyword, like every other optional field, rather
    # than forcing 40 call sites to pass it positionally between `demand` and
    # `description`. A module that omits it fails at import, not silently.
    domain: Optional[str] = None
    # ``optional`` mirrors membership in workbook_common.OPTIONAL_MODULE_SHEETS:
    # optional modules carry a client_optional_functions.csv toggle; core
    # modules are always on. ``sheet`` is the legacy build-time sheet name (the
    # stable internal identity used by the gate); ``tab`` is the final
    # presentation label. ``requires_outputs`` are prerequisite output keys.
    #
    # ``tab`` is DOCUMENTATION, not the source of truth: the real label is
    # derived per build from SHEET_LETTER_ORDER, so a letter here is only ever
    # a copy. Eight of them had silently drifted a letter out of date (adding
    # HSA Drawdown at 2B shifted the whole group and nothing noticed), which is
    # the hand-typed-twin problem #329 §3.1 exists to end. They are corrected
    # here; W3 removes the field once cross-references resolve through a slug.
    optional: bool = False
    sheet: Optional[str] = None
    tab: Optional[str] = None
    mode: Optional[str] = None
    requires_inputs: Tuple[RequiredInput, ...] = field(default_factory=tuple)
    requires_outputs: Tuple[str, ...] = field(default_factory=tuple)
    # ── #330 §3.4: the two relationships ``requires_outputs`` cannot express ──
    #
    # ``requires_outputs`` says exactly one thing: *B cannot run without A*, and
    # ``effective_enabled_modules()`` acts on it by auto-enabling A. Two real
    # relationships in this codebase are not that shape, and were invisible to
    # the catalog until now.
    #
    # ``degrades_without`` — a SOFT dependency. This module still builds when
    # the named module is off; it just says less (Exec Summary drops its Monte
    # Carlo headline rows, Charts drops the fan chart). Auto-enabling would be
    # wrong here, which is why this is a separate field rather than a flag on
    # ``requires_outputs``: nothing in the resolver reads it, by design. It is
    # consumed in both directions —
    #   forward:  "this output shows less because X is off", on the dependent;
    #   reverse:  the warning on X's own switch that names everything X's
    #             removal quietly takes with it ("Turning Monte Carlo off also
    #             removes the success-probability headline from Executive
    #             Summary and the fan chart from Charts"). #330 calls the
    #             reverse direction the single highest-value thing the field
    #             buys, because it is the question a user has *at the switch*.
    # See ``soft_dependents()`` for the reverse map.
    #
    # ``engine_participation`` — True when this module's toggle changes the
    # projection itself, not merely which sheets get written. Today exactly
    # three modules are read by the engine/tax layer directly
    # (``deterministic_engine.py``'s ``equity_compensation`` and
    # ``disability_income_insurance``, ``after_tax.py``'s
    # ``business_succession``). It drives a stronger toggle confirmation in the
    # UI, and it is what makes #330 §3.1's F3 checkable rather than
    # aspirational. W7 fixes the engine's toggle-read *bypass* (it reads raw
    # ``c['opt']`` instead of ``module_enabled()``); this field survives that
    # fix and then describes intended behavior rather than a divergence.
    degrades_without: Tuple[SoftDependency, ...] = field(default_factory=tuple)
    engine_participation: bool = False
    # §7.4 (system review Wave 3.5b): the single source of truth for the two
    # ad-hoc gates dashboard.js used to hand-maintain separately —
    # ``dashboard_step`` names the gated UI surface this module owns
    # outright; ``csv_sections`` names the input-CSV ``section`` value(s)
    # this module gates within a step that stays visible regardless (e.g.
    # DAF rows inside "Other Spending").
    # Populated only for modules that actually gate a dashboard surface
    # today — most Optimization/Stress/Diagnostics modules gate a workbook
    # *sheet*, not a UI surface, and have neither.
    #
    # "Surface", not "nav step", because the frontend reads this map from
    # exactly two places and they are not the same thing:
    #
    #   * ``visibleSteps()`` hides the nav STEP whose id matches, and
    #   * ``strategySection(..., gateStepId)`` replaces a Strategy-screen
    #     SECTION's body with the enable-note whose id matches.
    #
    # Every value here used to be both at once (``roth_conversion``,
    # ``entity_charitable``, ``divorce_options``, … each name a real STEPS
    # entry that a Strategy section also gates on), so the distinction never
    # had to be drawn. ``housing_location_search`` is the first that is a
    # section and nothing else: the "Where to live" panel is a section of the
    # Optimize screen and owns no input page of its own (its search
    # parameters are browser-local, not plan rows). An id naming no STEPS
    # entry is inert in ``visibleSteps()`` — it filters the STEPS array, so
    # an id not in it hides nothing — which is why one map still serves both
    # readers without a second field to say which kind it is.
    dashboard_step: Optional[str] = None
    csv_sections: Tuple[str, ...] = field(default_factory=tuple)
    # ── #330 §5.3 (W6): how this module is switched on ──────────────────────
    #
    # ``gate_kind`` is GATE_MODULE_TOGGLE (the default, and what every
    # client_optional_functions.csv module is) or GATE_PLAN_FLAG.
    #
    # ``gate_ref`` is None for a module toggle -- the key is the toggle -- and
    # the ``(section, subsection, label)`` triple naming the plan row for a
    # plan flag. It is the exact argument list the frontend's
    # ``sectionFlagEnabled()`` takes, so the JS gate resolves from the
    # declaration instead of a hand-written ``if``.
    #
    # ``gate_enable_label`` is that row's DISPLAY name, which is not derivable
    # from its CSV label (``heloc_enabled`` renders as "Enable HELOC
    # Strategy"). It exists so the "where do I turn this on" note can name the
    # click-path the user will actually see; without it the note would either
    # hand-type the path again in JS -- the twin this field removes -- or show
    # a raw CSV label.
    gate_kind: str = GATE_MODULE_TOGGLE
    gate_ref: Optional[Tuple[str, str, str]] = None
    gate_enable_label: Optional[str] = None
    # ── #330 §3.4 follow-up (deferred by W9, confirmed by W12; landed here) ──
    #
    # ``gate_config_key`` names the literal key a plan flag's enable row is
    # parsed into on ``c`` at runtime -- which is NOT derivable from
    # ``gate_ref``. ``gate_ref``'s third element is the CSV cell's label
    # (``"enabled"`` for Hybrid LTC), and data_io.py's own parsing is not a
    # mechanical function of that label: Hybrid LTC's ``enabled`` cell loads
    # into ``c['ltc_enabled']``, not ``c['hybrid_ltc_policy_enabled']`` or
    # ``c['enabled']``. Without this field, a direct read of that key (e.g.
    # ``c.get('ltc_enabled', False)``) has no way to be tied back to the
    # module it gates, so the call-site enforcement sweep
    # (tests/test_module_toggle_call_site_enforcement.py) could not recognize
    # it as a plan-flag read at all -- only ``module_enabled(`` and raw
    # ``c['opt']`` reads were spellings it knew.
    #
    # WP1.2: every plan flag declares it, and validate() requires that,
    # because :func:`feature_enabled` (via ``_read_switch``) now reads every
    # plan flag through this one field. Before WP1.2 it was populated only
    # where a reader existed (Hybrid LTC, then DAF/QCD for Charitable
    # Giving); HELOC's was added when the unified accessor became its reader.
    gate_config_key: Optional[str] = None
    # ── #330 §3.3 (W8b): one switch, several modules ───────────────────────
    #
    # ``gated_by`` names the module whose toggle decides this one. Everything
    # else about the member stays normal -- it keeps its own key, its own
    # sheet, its own `module_key` in SHEET_REGISTRY, and its own entry in
    # OPTIONAL_MODULE_SHEETS -- so the build gate, the prerequisite resolver
    # and the catalog-to-registry join need no special case at all. The single
    # place that knows about bundles is :func:`_base_enabled`, which reads the
    # PARENT's toggle when a member is asked about. That is deliberate and it
    # is the W7 lesson applied in advance: put the resolution inside the
    # accessor every call site already goes through, and no call site can
    # forget it.
    #
    # It exists because #330 §3.3 resolves Spending Tracker / YTD,
    # `spending_summary` and `account_reconciliation` to ONE switch: all three
    # are YTD-dependent, "a household not tracking transactions has no use for
    # either and neither can compute without the other's data". Two toggles
    # that must always agree are not two features; they are one feature with a
    # way to get into an incoherent state.
    #
    # A member carries NO client_optional_functions.csv row of its own -- the
    # parent's row is its switch, and a second row would be the same double
    # gate #330 Q2 removed from DAF, arriving from the data side.
    # `test_every_optional_module_has_a_toggle_row` enforces both halves.
    #
    # Bundles are one level deep by construction: `validate()` rejects a
    # `gated_by` pointing at a module that is itself `gated_by` something, so
    # the accessor's one-hop resolution is always the whole answer.
    gated_by: Optional[str] = None
    # ``gated_by_any_flag`` -- the plan-flag counterpart of ``gated_by``: this
    # module has no switch of its own and is ON exactly when at least one of
    # the named PLAN-FLAG modules is on (Charitable Giving = DAF or QCD). It
    # carries no client_optional_functions.csv row, for the same reason a
    # ``gated_by`` member does. Resolved in :func:`_base_enabled`.
    gated_by_any_flag: Tuple[str, ...] = field(default_factory=tuple)
    # ── WP1.2 (design 2026-10-04 §3-§5): profile metadata ───────────────────
    #
    # ``tier`` -- the smallest tier (TIERS) whose preset includes this feature,
    # per the design's §4 table. Every entry sets it explicitly; the default
    # only exists so the field can follow the other keyword fields.
    #
    # ``nav_group`` -- the left-nav / Plan Features group this feature lists
    # under, in the DOMAINS vocabulary (WP1.1 renamed the domains to the nav
    # group names). None means "same as ``domain``", filled in by
    # ``__post_init__``; a module overrides it only if its nav home differs
    # from its life-area domain.
    #
    # ``default_on`` -- what :func:`feature_enabled` returns when the switch's
    # storage holds no value for this key. True for every module toggle
    # (``_base_enabled`` has always read an absent ``c['opt']`` entry as on)
    # and False for every plan flag (``plan_flag_enabled`` has always read an
    # absent config key as off). Declared here so the default lives on the
    # feature instead of in two hard-coded branches of the accessor.
    tier: str = ADVANCED
    nav_group: Optional[str] = None
    default_on: bool = True
    # WP1.3: False for a switchable feature that owns NO client_optional_
    # functions.csv row (new features get ``default_on`` in this registry and
    # no CSV row/backfill; WP4 moves the switch into plan_rows). The switch
    # reads ``default_on`` until something writes ``c['opt'][key]``.
    csv_row: bool = True
    # WP1.3: further nav steps this module's switch also hides (a hub page that
    # fronts the module, beside its own ``dashboard_step``).
    extra_steps: Tuple[str, ...] = ()
    # Item #330 (data-conditional auto-off): True when this feature switches itself
    # off at a build while the plan holds no data for it. Only features whose data
    # has one place it can be counted take part (``feature_entry_counts.entered_rows``
    # answers a number for them; validate() checks the catalog half). The rule is a
    # write to the stored switch, made once per build by ``feature_auto_off``, and not
    # a new read-time precedence rule: ``feature_enabled``'s ladder is unchanged.
    # While such a feature is off, no screen but Plan Features mentions it.
    auto_off_without_data: bool = False

    def __post_init__(self):
        if self.nav_group is None:
            object.__setattr__(self, "nav_group", self.domain)


def _in(module: str, *elements: str) -> RequiredInput:
    return (module, tuple(elements))


def _soft(module: str, loses: str) -> SoftDependency:
    """A soft dependency and, in the same breath, what it costs.

    ``loses`` is the noun phrase that completes the reverse-direction warning
    on ``module``'s switch: "Turning Monte Carlo off also removes *the
    success-probability headline* from Executive Summary". Written here, next
    to the dependency itself, so the relation and its consequence cannot drift
    apart into two tables.
    """
    return (module, loses)


# The deterministic base projection every optimization/stress output re-runs or
# reads. Referenced as a prerequisite by name so the resolver can pull it in.
BASE_PROJECTION: Tuple[str, ...] = ("net_worth", "cash_flow")


_OUTPUTS: List[OutputModule] = [
    # ── Projection ──────────────────────────────────────────────────────────
    OutputModule(
        "net_worth", "Net Worth", PROJECTION, HIGH,
        "Year-by-year total net worth; the plan's headline trajectory.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="5. Net Worth Projection", tab="1B. Net Worth",
        requires_inputs=(_in("household", "ages", "timing"), _in("assets", "balances"),
                         _in("liabilities", "balances"), _in("holdings", "balances"),
                         _in("assumptions", "growth", "cma")),
    ),
    OutputModule(
        "cash_flow", "Cash Flow", PROJECTION, HIGH,
        "Annual inflows/outflows, funding gaps, and withdrawal need.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="6. Cash Flow Projection", tab="1C. Cash Flow",
        requires_inputs=(_in("income", "all_streams"), _in("spending", "all"),
                         _in("liabilities", "payments"), _in("household", "ss", "timing")),
        # spending_tracker.py's budget index lets an Auto policy's real premium
        # supersede the hand-maintained auto_insurance budget line, but only
        # when Existing Life Insurance is on (that module is the gate on every
        # Insurance In Force row). Off, the budget silently falls back to the
        # typed figure -- less accurate, still a cash flow.
        degrades_without=(_soft("existing_life_insurance",
                              "the real auto-policy premium behind the auto-insurance budget line"),),
    ),
    OutputModule(
        "balance_sheet", "Balance Sheet", PROJECTION, HIGH,
        "Point-in-time assets/liabilities by account and tax type.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="3. Balance Sheet", tab="1D. Balance Sheet",
        requires_inputs=(_in("assets"), _in("liabilities"), _in("holdings")),
    ),
    OutputModule(
        "executive_summary", "Executive Summary", PROJECTION, HIGH,
        "One-page KPI roll-up of the whole plan.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="1. Executive Summary", tab="1A. Executive Summary",
        requires_outputs=("net_worth", "cash_flow", "balance_sheet"),
        # Two headline blocks are suppressed rather than zeroed when their
        # module is off: the Monte Carlo rows (worst-case ending wealth, model
        # risk rating) and the Social Security claim-age line.
        degrades_without=(_soft("market_luck_stress_test", "the success-probability headline"),
                          _soft("social_security_timing", "the optimal claim-age line")),
    ),
    OutputModule(
        "lifetime_tax_projection", "Lifetime Taxes", PROJECTION, HIGH,
        "Cumulative federal/state/NIIT/IRMAA/payroll/cap-gains over the plan.",
        domain=TAXES, tier=SIMPLE,
        optional=True, sheet="7. Lifetime Tax", tab="1E. Lifetime Taxes",
        requires_inputs=(_in("income"), _in("spending"), _in("holdings"),
                         _in("assumptions", "tax_law")),
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        # #221: merged into spending_summary below -- Spending Summary already
        # contained every Core Expenses number this sheet showed (same
        # underlying spending_summary_taxonomy() call), so the "Model core
        # spending assumption" comparison (the one thing unique to this sheet)
        # moved there instead of duplicating a whole sheet.
        #
        # #330 §3.3 retracted the "must stay core" verdict on this module and
        # W8b implements the retraction: reading the builder shows the sheet is
        # the *YTD spending tracker's* summary (its title renders as
        # "SPENDING SUMMARY — {year} YTD ({days} days elapsed)" and its body
        # comes from transaction tracking types), so the #221 reconciliation it
        # carries is tracker output, not a plan-wide correctness check. It is
        # near-empty without YTD data, which is the same condition that made
        # `account_reconciliation` optional -- hence one switch over both,
        # `gated_by` the tracker rather than a toggle of its own.
        "spending_summary", "Spending Summary", PROJECTION, MEDIUM_HIGH,
        "Category roll-up of spend, including a Core Expenses vs. modeled-assumption reconciliation.",
        domain=SPENDING, tier=ADVANCED,
        optional=True, gated_by="spending_tracker_ytd",
        sheet="29. Spending Summary", tab="1G. Spending Summary",
        requires_inputs=(_in("spending"),),
    ),
    OutputModule(
        # ── #330 §3.3 (W8b): the bundle parent ───────────────────────────────
        #
        # Registry gap closed. The Spending Tracker / YTD workflow behaves like
        # a feature and was never catalogued: `spending_tracker.py`, the YTD
        # input pages, and `ytd_blend_enabled` -- #330 §2.3 files it as "a
        # modeling option gating a whole workflow -- the one genuine borderline
        # case in §2.1's taxonomy", and §3.2 gives it the largest off-surface
        # of the twelve newly-optional candidates.
        #
        # It owns NO workbook sheet of its own. What it owns is the two sheets
        # that are its output (`spending_summary`, `account_reconciliation`,
        # both `gated_by` this key) and the current-year blend in
        # `ytd_projection_blend.py`. That is why it is the parent rather than a
        # third peer: the other two are things the tracker produces, not
        # features a household would want independently of it.
        #
        # `kind` is PROJECTION, and that was a judgment call (recorded in W8b's
        # notes doc). The tracker is an *ingest* workflow, which no kind names;
        # of the eight, PROJECTION's question -- "What happens to the plan as-is
        # over time?" -- is the one its switch actually answers, because what
        # the toggle changes is whether real YTD actuals are blended into the
        # current year's projection. DIAGNOSTICS ("Is the model itself
        # trustworthy?") describes `account_reconciliation`, which is one of
        # its outputs, not the tracker. Kind is unconstrained here in practice:
        # validate()'s letter-group invariant only binds modules that own a
        # registry sheet, and this one does not.
        "spending_tracker_ytd", "Spending Tracker / YTD", PROJECTION, MEDIUM_HIGH,
        "Tracks this year's real income and spending transactions and blends them "
        "into the current-year projection; the switch behind Spending Summary and "
        "Account Reconciliation.",
        domain=SPENDING, tier=ADVANCED,
        optional=True,
        requires_inputs=(_in("ytd", "transactions", "setup"), _in("spending")),
        auto_off_without_data=True,
        # Item #330: both tabs of Actual Spending (This year, Analysis) are this module's, so
        # the step hides while it is off, like every auto-off feature's screens.
        extra_steps=("actual_spending",),
        # The toggle moves the projection, not merely which sheets are written:
        # `ytd_projection_blend.py` blends real current-year flows into the
        # current year when this is on. Flagged so #330 §3.1's F3 stays
        # checkable, and so the UI gives the switch its stronger confirmation.
        engine_participation=True,
    ),
    OutputModule(
        "charts_dashboard", "Charts", PROJECTION, MEDIUM_HIGH,
        "Visual consolidation of the projection series.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        optional=True, sheet="8. Charts Dashboard", tab="1F. Charts",
        requires_outputs=("net_worth", "cash_flow", "asset_allocation"),
        # The percentile-band ("fan") chart is embedded only when Monte Carlo
        # ran; the rest of the dashboard is unaffected.
        degrades_without=(_soft("market_luck_stress_test", "the fan chart"),),
    ),

    # ── Optimization: decision levers ─────────────────────────────────────────
    OutputModule(
        "roth_conversion_plan", "Roth Conversion", OPTIMIZATION, HIGH,
        "Conversion amounts / bracket-fill; quantifies lifetime tax savings.",
        domain=TAXES, tier=SIMPLE,
        optional=True, sheet="11. Roth Conversion", tab="2A. Roth Conversion",
        requires_inputs=(_in("planning_levers", "roth_policy", "forced_conversions"),
                         _in("income"), _in("assumptions", "brackets", "irmaa")),
        requires_outputs=BASE_PROJECTION,
        # W8b: Sheet 11 carries one sentence pointing the reader at the HSA
        # drawdown schedule's own tab (rendered only in `optimize` mode). With
        # `hsa_drawdown` newly toggleable that tab can be absent while the mode
        # still says `optimize`, so the pointer is suppressed rather than left
        # naming a sheet the workbook does not contain. Soft, not hard: Sheet
        # 11's own analysis is identical either way.
        degrades_without=(_soft("hsa_drawdown",
                                "the pointer to the HSA drawdown schedule's own tab"),),
        dashboard_step="roth_conversion",
    ),
    OutputModule(
        # Registry gap closed (#329 §2.1): a textbook plan optimizer — it
        # enumerates drawdown orders, scores them and ranks — that had a sheet
        # and a builder but no catalog record, so nothing could reason about
        # it. W8b (#330 P6b) makes it toggleable.
        #
        # The toggle stops at the sheet, deliberately. #330 §3.2's off-column
        # reads "Sheet not built; `hsa_withdrawal_mode` stops being honored",
        # and only the first half is implemented here. `hsa_withdrawal_mode`
        # is a *planning lever* the household sets on Planning Levers, read by
        # `planning_engines.withdraw_hsa_window` and by
        # `workbook_builder._ensure_hsa_schedule_file`; letting a feature
        # switch suppress it would put a second, invisible gate on a
        # calculation lever -- the same double-gate shape #330 Q2 removed from
        # DAF -- and would leave `mode == 'optimize'` matching no engine
        # branch at all rather than falling back to a named mode. So
        # `engine_participation` stays False and stays true: turning this
        # module off removes the analysis sheet, not the drawdown the plan
        # models. (Recorded in W8b's notes doc, not decided silently.)
        "hsa_drawdown", "HSA Drawdown", OPTIMIZATION, MEDIUM,
        "Drawdown order for HSA dollars; self-gates on hsa_withdrawal_mode == 'optimize'.",
        domain=TAXES, tier=ADVANCED,
        optional=True,
        sheet="11C. HSA Drawdown", tab="2B. HSA Drawdown",
        extra_steps=("hsa_drawdown",),  # WP1.4: gates its Optimize section
        requires_inputs=(_in("planning_levers", "hsa_withdrawal_mode"),
                         _in("assets"), _in("assumptions", "brackets")),
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        # Registry gap closed (#329 §2.1). Filed under Optimizers, but by its
        # own docstring it "derives nothing new" — every column reads a value
        # the engine or another sheet already computed.
        #
        # Kind is REFERENCE, not WORKSHEET, though it computes nothing new
        # like `current_vs_proposed` does: placement, not shape, decided this.
        # W0/V3 first read Reports; overridden by explicit direction to file
        # it in System instead, alongside Plan Data/Assumptions/Methodology/
        # Glossary. WORKSHEET's letter group (kind_letter_prefix, below) is
        # Reports; REFERENCE's is System, so the kind carries the placement
        # rather than a hand-typed section field duplicating it. `domain`
        # (Taxes, #330 §4.2) is unaffected -- that axis is independent of
        # which workbook group the sheet letters into.
        "tax_capacity", "Tax Capacity", REFERENCE, MEDIUM,
        "Consolidated per-year bracket, IRMAA and ACA headroom, assembled from four other sheets.",
        domain=TAXES, tier=ADVANCED,
        optional=True,
        sheet="11B. Tax Capacity", tab="5H. Tax Capacity",
        requires_inputs=(_in("income"), _in("assumptions", "brackets", "irmaa")),
        requires_outputs=BASE_PROJECTION + ("lifetime_tax_projection",),
    ),
    OutputModule(
        "asset_allocation", "Asset Allocation", OPTIMIZATION, HIGH,
        "Target vs actual mix, drift, and rebalancing guidance.",
        domain=INVESTMENTS, tier=STANDARD,
        sheet="4. Asset Allocation", tab="2C. Asset Allocation",
        requires_inputs=(_in("planning_levers", "targets", "controls"), _in("holdings"),
                         _in("assumptions", "cma")),
    ),
    OutputModule(
        "social_security_timing", "Social Security", OPTIMIZATION, HIGH,
        "Optimal claiming age; lifetime-benefit comparison.",
        domain=INCOME_BENEFITS, tier=STANDARD,
        optional=True, sheet="10. Social Security", tab="2D. Social Security",
        extra_steps=("social_security",),  # WP1.4: gates its Optimize section
        requires_inputs=(_in("household", "ss_policy", "dob", "earnings"),
                         _in("planning_levers", "claiming_age")),
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        "retirement_strategy", "Withdrawal Sequencing", OPTIMIZATION, MEDIUM_HIGH,
        "Draw order across account tax types.",
        domain=INVESTMENTS, tier=ADVANCED,
        optional=True, sheet="9. Retirement Strategy", tab="9. Retirement Strategy",
        extra_steps=("withdrawal_sequencing",),  # WP1.4: gates its Optimize section
        requires_inputs=(_in("planning_levers", "sequencing"), _in("assets"), _in("holdings")),
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        "asset_location", "Asset Location", OPTIMIZATION, MEDIUM_HIGH,
        "Which assets to hold in which tax bucket.",
        domain=INVESTMENTS, tier=ADVANCED,
        optional=True,
        sheet="24. Asset Location", tab="24. Asset Location",
        requires_inputs=(_in("holdings", "lots"), _in("planning_levers", "location_policy"),
                         _in("assumptions", "tax_rates")),
    ),
    OutputModule(
        "what_if_analysis", "What-If / Scenario", COMPARISON, MEDIUM_HIGH,
        "Side-by-side of 2-3 saved lever bundles with deltas (comparison mode).",
        domain=WHOLE_PLAN, tier=ADVANCED,
        optional=True, sheet="16. Scenario Analysis", tab="3C. Scenario Analysis",
        mode=MODE_COMPARISON,
        requires_inputs=(_in("planning_levers", "bundled_positions"),),
        requires_outputs=BASE_PROJECTION,
        dashboard_step="scenarios", extra_steps=("strategy_scenarios",),
    ),
    OutputModule(
        "tax_loss_harvesting", "Tax-Loss Harvesting", OPTIMIZATION, MEDIUM,
        "Harvestable losses given current lots.",
        domain=TAXES, tier=ADVANCED,
        optional=True, sheet="12B. Tax-Loss Harvesting", tab="2H. Tax-Loss Harvesting",
        requires_inputs=(_in("holdings", "lots", "basis"), _in("pricing")),
    ),
    OutputModule(
        "gain_harvesting", "Gain Harvesting", OPTIMIZATION, MEDIUM,
        "0%-bracket long-term gains harvestable given current lots.",
        domain=TAXES, tier=ADVANCED,
        optional=True, sheet="12C. Gain Harvesting", tab="2I. Gain Harvesting",
        requires_inputs=(_in("holdings", "lots", "basis"), _in("pricing")),
    ),
    OutputModule(
        "charitable_giving", "Charitable Giving", OPTIMIZATION, MEDIUM,
        "Bunching / QCD / DAF strategy and tax effect.",
        domain=TAXES, tier=ADVANCED,
        optional=True, sheet="12. Charitable Giving", tab="2E. Charitable Giving",
        # No toggle of its own: the sheet and the nav page exist iff DAF or
        # QCD is on (2026-10-03). Each is its own on/off feature below.
        gated_by_any_flag=("daf_giving", "qcd_giving"),
        # QCD (item 4.1) and DAF-appreciated-securities (item 4.2) fields
        # landed in Wave 4, after this entry was first authored — added here
        # as the Wave 3.5a rework the review's own §9.1 called for ("new
        # modules should be authored against the reframed registry, not
        # retrofitted into it").
        requires_inputs=(_in("assets", "daf", "daf_appreciated_securities"),
                         _in("spending", "qcd"), _in("income"),
                         _in("household", "age"), _in("assumptions", "brackets")),
        # #330 Q2 (W6): `csv_sections=("DAF",)` was dropped here. DAF was
        # double-gated -- by this module's toggle AND by its own plan flag --
        # and QCD, which is the same feature from the other side, was gated by
        # its plan flag alone. QCD *cannot* have a section gate: its rows live
        # in the shared `Cashflow` section, which section gating would take out
        # wholesale. So DAF was the anomaly, and the plan flag owns it now, as
        # the `daf_giving` entry below declares. No user-set row is deleted by
        # the change; DAF rows simply stop disappearing when this module is off.
        dashboard_step="entity_charitable",
    ),
    OutputModule(
        "state_residency", "State Residency", COMPARISON, MEDIUM,
        "Tax impact of relocating.",
        domain=HOUSING_PROPERTY, tier=ADVANCED,
        optional=True, sheet="13. State Residency", tab="3A. State Residency",
        requires_inputs=(_in("planning_levers", "residency_choice"), _in("income"),
                         _in("assumptions", "state_tax")),
        # Design 2026-09-24 §6: the state-over-time schedule is a Next Housing
        # Move input, blanked by the loader when that switch is off.
        degrades_without=(_soft("housing_location_search",
                                "the planned mid-plan state moves"),),
    ),
    OutputModule(
        # Slice 4 (2026-09-09 housing-estimate design, §4, §7.0 H9-H11):
        # a three-axis coordinate-descent sweep of the household's whole
        # future housing trajectory -- current-home sale year, Step 1 and
        # Step 2 type x year -- run from two axis orderings with the better
        # kept, then refined with real Monte Carlo. Upgrades Slice 3's
        # 2-candidate v0 in place, same sheet, same toggle.
        "housing_trajectory_comparison", "Housing Comparison", OPTIMIZATION, LOW,
        "Sweeps the current-home sale year and both future housing steps (buy vs. rent x year) "
        "by coordinate descent, ranked on the same LCV basis as the Social Security sweep. "
        "It has no Convert entry: to keep your home and rent it out, use Convert my home on "
        "Rental Properties (or the Next Housing Move search, which can offer rent-out).",
        domain=HOUSING_PROPERTY, tier=ADVANCED,
        optional=True, sheet="38. Housing Comparison", tab="2G. Housing Comparison",
        requires_inputs=(_in("household", "next_housing_steps"), _in("assumptions", "growth")),
        requires_outputs=BASE_PROJECTION,
        # The baseline trajectory it sweeps from (sale year, next steps) is a
        # Next Housing Move input; off, the sweep starts from "stay put".
        degrades_without=(_soft("housing_location_search",
                                "the saved sale year and next housing steps as the baseline"),),
    ),
    OutputModule(
        # ── Registry gap closed: the OTHER housing engine ────────────────────
        #
        # #329 §1.4 named the pair honestly -- "Where to live" (this one,
        # `src/housing/`, the UI panel) and "When to move"
        # (`housing_comparison.py`, Sheet 38, `housing_trajectory_comparison`
        # above) -- and #330 §3.2 listed "Where to live" among the twelve
        # newly-optional candidates. Neither ever got a CATALOG record, so
        # #330's off-semantics for it ("The UI panel is hidden; `src/housing/`
        # is not invoked") described a behavior nothing could express: with no
        # module there was no switch, and with no switch the panel and both
        # endpoints were unconditionally live. W8b found this and W9 confirmed
        # it was out of its own scope; this entry is the W1-shaped addition
        # both notes asked for.
        #
        # `kind` is OPTIMIZATION, from the code rather than from the name.
        # `optimizer.py`'s own contract is "generate -> filter -> score ->
        # rank": the ZIP screen enumerates candidate locations inside the
        # anchors' radii, `candidates`/`search` sweep the original home's sale
        # year and each move's acquisition year across them, and
        # `rank_candidates` orders the survivors on one of three objectives
        # (`net_worth`, `lifetime_cost`, `mc_success_rate`). Where and when to
        # move are levers the household controls, which is OPTIMIZATION's
        # question verbatim. COMPARISON was the live alternative and is wrong
        # on the axis #329 §3.1 drew: a COMPARISON scores *the alternatives the
        # user named*, and the v2 request body carries no candidate list at all
        # -- `api.validate_request` REJECTS one ("Manual candidate locations
        # are no longer supported"). What the user supplies is a search region
        # (2-5 anchor ZIPs plus a radius per move); the candidates are
        # generated. Its sibling `housing_trajectory_comparison` is likewise
        # OPTIMIZATION despite carrying "Comparison" in its display name.
        #
        # `domain` is HOUSING_PROPERTY, the same as that sibling: the two
        # engines answer two halves of one housing decision, and #330 §4.1's
        # axes are independent, so sharing a domain while differing in nothing
        # else is exactly right.
        #
        # `sheet=None`, and unlike Divorce/QDRO's pre-W9 `sheet=None` this one
        # is not a gap waiting to be closed. A workbook sheet is built from the
        # saved plan; this search's inputs (anchor ZIPs, radii, quality floor,
        # budget bounds, per-move windows, objective) exist only as browser-
        # local form state -- `HOUSING_OPT_STORAGE_KEY` in
        # dashboard_decomp_housing_optimizer.js -- and there is no plan CSV
        # behind them to build from. That is precisely why Sheet 38 exists and
        # reads `next_housing_steps` instead. Giving this module a sheet would
        # mean first inventing a plan-input surface for the search parameters,
        # which is a feature, not a catalog record.
        #
        # `engine_participation=True` (design 2026-09-24 §6 [C]): the switch
        # now owns the household's whole housing plan -- home sale, next
        # housing steps 1 & 2, state residency over time. Off, the loader
        # (`data_io.parse_client`) treats all of them as blank, so the plan
        # stays in the current home and state; the rows themselves persist.
        # The search's own candidate runs still deep-copy (`run_scenario`), so
        # it is the gating, not the search, that moves the projection.
        #
        # No `degrades_without`: the `mc_success_rate` objective calls
        # `planning_engines.monte_carlo` directly (optimizer.py), NOT through
        # `market_luck_stress_test`'s gate, so turning Monte Carlo off does not
        # make this module say less. Checked rather than assumed -- W5's rule
        # is that a declaration nothing can observe is worse than none.
        "housing_location_search", "Next Housing Move", OPTIMIZATION, LOW,
        "\"Where to live\": screens ZIP codes inside your chosen anchors and radius, "
        "then sweeps each move's location and year against the plan to rank places to go. "
        "The workbook's Housing Comparison answers the other half, \"when to move\".",
        domain=HOUSING_PROPERTY, tier=ADVANCED,
        optional=True,
        requires_inputs=(_in("household", "state", "next_housing_steps"),
                         _in("assets", "home_value"), _in("liabilities", "mortgage"),
                         _in("assumptions", "growth", "home_appreciation", "inflation")),
        requires_outputs=BASE_PROJECTION,
        engine_participation=True,
        # The Optimize screen's "Next Housing Move" section. A section, not a
        # nav step -- see the `dashboard_step` field note above for why one map
        # still serves both readers.
        dashboard_step="housing_location_search",
    ),
    OutputModule(
        "estate_legacy_plan", "Estate & Legacy", OPTIMIZATION, MEDIUM,
        "Estate-tax exposure, legacy/bequest structure, beneficiary/titling audit, "
        "gifting schedule, and per-beneficiary 10-year drawdown sensitivity.",
        domain=ESTATE_LEGACY, tier=STANDARD,
        optional=True, sheet="14. Estate Plan", tab="2F. Estate & Legacy Planning",
        dashboard_step="estate",
        # Account titling (4.7), gifting schedule (4.8), and the per-beneficiary
        # drawdown (4.9) all shipped in Wave 4, after this entry was first
        # authored, and landed as new sections on this same sheet rather than
        # new catalog entries of their own (edit-only CSV sections, no
        # dedicated dashboard step yet) - added here as the Wave 3.5a rework
        # the review's own §9.1 called for.
        requires_inputs=(_in("insurance_estate", "estate_inputs", "account_titling", "gifting_schedule"),
                         _in("assets"), _in("household", "ages"),
                         _in("assumptions", "estate_constants")),
        # Deliberately NOT degrades_without=("business_succession",): with that
        # module off, after_tax.business_taxable_estate_value() returns 0.0 and
        # this sheet's estate-tax base is smaller, but nothing is *removed* --
        # every section still renders. A figure changing is engine
        # participation (declared on business_succession itself), not soft
        # degradation, and conflating the two would make the off-impact warning
        # cry wolf about a number the user cannot see change.
    ),
    OutputModule(
        "education_funding_529", "Education Funding 529", OPTIMIZATION, LOW,
        "529 sizing vs education goals.",
        domain=FAMILY_BUSINESS, tier=STANDARD,
        optional=True, sheet="30. Education Funding", tab="2J. Education Funding",
        requires_inputs=(_in("insurance_estate", "529_accounts", "goals"),
                         _in("assumptions", "growth")),
        csv_sections=("Education Funding",),
        auto_off_without_data=True,
    ),
    OutputModule(
        "equity_compensation", "Equity Compensation", OPTIMIZATION, LOW,
        "RSU / ISO / NSO / ESPP tax and timing.",
        domain=FAMILY_BUSINESS, tier=EXPERT,
        optional=True, sheet="35. Equity Compensation", tab="2K. Equity Compensation",
        requires_inputs=(_in("insurance_estate", "grants"), _in("assumptions", "tax")),
        csv_sections=("Equity Compensation",),
        auto_off_without_data=True,
        # deterministic_engine.py models grant vest/exercise income and the ISO
        # minimum-tax credit carry only when this is on: the toggle moves the
        # projection's rows, not just whether sheet 35 is written.
        engine_participation=True,
    ),
    OutputModule(
        "scorp_vs_llc", "S-Corp vs LLC", COMPARISON, LOW,
        "Entity-structure tax comparison for the self-employed.",
        domain=FAMILY_BUSINESS, tier=EXPERT,
        optional=True,
        sheet="S-Corp vs LLC", tab="3B. S-Corp vs LLC",
        requires_inputs=(_in("income", "self_employment"), _in("business"),
                         _in("assumptions", "tax")),
    ),
    OutputModule(
        "business_succession", "Business Succession", OPTIMIZATION, LOW,
        "Buy-sell / key-person / valuation planning.",
        domain=FAMILY_BUSINESS, tier=EXPERT,
        optional=True, sheet="34. Business Succession", tab="2M. Business Succession",
        requires_inputs=(_in("business", "entity", "valuation", "funding"),),
        # after_tax.business_taxable_estate_value() adds the owner's projected
        # business interest to the taxable estate only when this is on, so the
        # toggle changes computed estate tax, not just sheet 34's existence.
        engine_participation=True,
    ),
    OutputModule(
        "special_needs_planning", "Special-Needs Planning", OPTIMIZATION, NICHE,
        "SNT / ABLE structure for a dependent.",
        domain=FAMILY_BUSINESS, tier=EXPERT,
        optional=True, sheet="36. Special-Needs Planning", tab="2L. Special-Needs Planning",
        requires_inputs=(_in("household", "dependents"), _in("insurance_estate")),
    ),

    # ── Optimization: protection decisions (each requires a Stress result) ────
    OutputModule(
        "life_insurance_need", "Life Insurance Need", PROTECTION, MEDIUM,
        "Coverage to buy vs survivor shortfall — a decision that reads a stress.",
        domain=INSURANCE_CARE, tier=STANDARD,
        optional=True, sheet="19. Life Insurance", tab="4D. Life Insurance Need",
        requires_inputs=(_in("insurance_estate", "policies"), _in("income")),
        requires_outputs=("survivor_stress_test",),
        # Sheet 19's Section D (Hybrid Life/LTC vs Term vs GUL comparison)
        # names this plan's actual policy -- "$500K face, start 2027,
        # ~$18,500/yr" -- in the verdict cell and the closing paragraph only
        # while Hybrid LTC is on; off, both fall back to generic boilerplate
        # ("Not currently configured -- see Section C..."). Section C's
        # coverage-option table itself is unaffected either way -- it is an
        # illustrative comparison, not this household's data.
        #
        # NOT declared on `long_term_care_stress` (Sheet 17, "LTC Stress
        # Test"): that sheet's own Hybrid LTC recommendation line is static
        # text, unconditional on the plan flag, verified by reading
        # build_sheet_ltc_stress directly rather than assumed from the sheet's name.
        degrades_without=(_soft("hybrid_ltc_policy",
                              "the configured Hybrid LTC policy's own figures in the "
                              "coverage-comparison verdict and closing summary"),),
    ),
    OutputModule(
        "existing_life_insurance", "Existing Life Insurance", PROTECTION, LOW,
        "Adequacy of in-force policies.",
        domain=INSURANCE_CARE, tier=STANDARD,
        optional=True, sheet="31. Existing Life Insurance", tab="4E. Existing Life Insurance",
        requires_inputs=(_in("insurance_estate", "life_policies"),),
        requires_outputs=("survivor_stress_test",),
        # Not auto_off_without_data: its data location, Insurance In Force, also holds the
        # disability, long-term-care, umbrella, auto and home policies it has nothing to do
        # with, so hiding it while off would hide those policies' only input screen.
        # W4-04: with the toggle on, in-force death benefits are paid into the
        # survivor or estate in the projection, so it changes projection output.
        engine_participation=True,
        # Pre-existing dashboard.js behavior (ROW_MODULE_GATES), preserved as-is:
        # ALL "Insurance In Force" rows are gated by this module's toggle alone,
        # even a row whose own policy_type is Disability/LTC/Umbrella. Not
        # fixed here — out of scope for this refactor, which preserves
        # existing behavior exactly.
        csv_sections=("Insurance In Force",),
    ),
    OutputModule(
        "disability_income_insurance", "Disability Income", PROTECTION, LOW,
        "DI coverage vs income-replacement need.",
        domain=INSURANCE_CARE, tier=STANDARD,
        optional=True, sheet="32. Disability Income", tab="4F. Disability Income",
        requires_inputs=(_in("insurance_estate", "di_policies"), _in("income")),
        requires_outputs=("cash_flow",),
        # deterministic_engine.py models the DI benefit stream from this toggle.
        engine_participation=True,
    ),
    OutputModule(
        "property_casualty_umbrella", "P&C / Umbrella", PROTECTION, NICHE,
        "Liability coverage adequacy vs net worth.",
        domain=INSURANCE_CARE, tier=EXPERT,
        optional=True, sheet="33. P&C Umbrella", tab="4G. P&C Umbrella",
        requires_inputs=(_in("insurance_estate", "pc_policies"),),
        requires_outputs=("net_worth",),
    ),

    # ── Stress test (exogenous events) ────────────────────────────────────────
    OutputModule(
        "market_luck_stress_test", "Monte Carlo", STRESS_TEST, HIGH,
        "Probability of success across market-return paths.",
        domain=INVESTMENTS, tier=SIMPLE,
        optional=True, sheet="15. Market-Luck Stress Test", tab="4A. Monte Carlo",
        requires_inputs=(_in("assumptions", "cma", "correlations"),
                         _in("planning_levers", "mc_settings")),
        requires_outputs=BASE_PROJECTION,
        dashboard_step="monte_carlo_options",
    ),
    OutputModule(
        "survivor_stress_test", "Survivor / Early Death", STRESS_TEST, MEDIUM,
        "Plan solvency after one spouse's early death.",
        domain=INSURANCE_CARE, tier=STANDARD,
        optional=True, sheet="18. Survivor Stress Test", tab="4B. Survivor",
        requires_inputs=(_in("household", "survivor_state"),
                         _in("income", "survivor_continuation"), _in("insurance_estate")),
        requires_outputs=BASE_PROJECTION,
        dashboard_step="survivor_stress",
    ),
    OutputModule(
        "long_term_care_stress", "LTC Stress", STRESS_TEST, MEDIUM,
        "Impact of a long-term-care event.",
        domain=INSURANCE_CARE, tier=ADVANCED,
        optional=True, sheet="17. LTC Stress Test", tab="4C. LTC Stress Test",
        requires_inputs=(_in("insurance_estate", "ltc_policy"), _in("assets", "liquidity"),
                         _in("assumptions", "ltc_cost")),
        requires_outputs=BASE_PROJECTION,
        dashboard_step="ltc_stress",
    ),
    OutputModule(
        # #329 §1.2/§3.3 (W9): gained a workbook sheet -- "a UI-only stress
        # test with no workbook counterpart... the mirror image of the
        # workbook-only optimizers." The sheet reuses the exact re-projection
        # Sheet 16 (Scenario Analysis)'s own "Divorce/QDRO Asset Split" row
        # already computes; see build_sheet_divorce_qdro_stress (sheets_stress.py).
        "divorce_qdro", "Divorce / QDRO", STRESS_TEST, NICHE,
        "Plan under an imposed asset split (exogenous life event).",
        domain=FAMILY_BUSINESS, tier=EXPERT,
        optional=True, sheet="39. Divorce QDRO Stress Test", tab="4D. Divorce QDRO",
        requires_inputs=(_in("household", "divorce_assumptions"), _in("assets"), _in("holdings")),
        requires_outputs=BASE_PROJECTION,
        dashboard_step="divorce_options",
    ),

    # ── Diagnostics ──────────────────────────────────────────────────────────
    OutputModule(
        "quality_control", "Quality Control", DIAGNOSTICS, MEDIUM,
        "Pass/fail checks on the projection's internal consistency.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="21. Quality Control", tab="5D. Quality Control",
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        "rmd_audit", "RMD Audit", DIAGNOSTICS, MEDIUM,
        "Verifies RMD amounts/timing against tax rules.",
        domain=TAXES, tier=EXPERT,
        optional=True, sheet="20. RMD Audit", tab="5E. RMD Audit",
        requires_inputs=(_in("household", "ages"), _in("assumptions", "rmd_tables")),
        requires_outputs=("net_worth",),
    ),
    OutputModule(
        # W8b: the other half of #330 §3.3's one-switch bundle. This module
        # already declared `ytd` as a required input -- the only module in the
        # catalog that did -- which is what makes "reconciliation auto-off"
        # (§3.2's off-column) a consequence of the tracker's switch rather than
        # a rule of its own. #330 Q4 refused data-conditional auto-off as a
        # fifth precedence rule on `module_enabled`; `gated_by` gets the same
        # outcome for this pair without touching the precedence ladder at all.
        "account_reconciliation", "Account Reconciliation", DIAGNOSTICS, MEDIUM,
        "Reconciles modeled balances against YTD actuals.",
        domain=WHOLE_PLAN, tier=EXPERT,
        optional=True, gated_by="spending_tracker_ytd",
        sheet="25. Account Reconciliation", tab="5C. Account Reconciliation",
        requires_inputs=(_in("holdings"), _in("ytd", "transactions", "setup")),
    ),

    # ── Reference / Documentation ─────────────────────────────────────────────
    OutputModule(
        # W11 (2026-09-22) found this catalogued as REFERENCE/"echo" while
        # `build_sheet_planning_levers()` itself is, by its own docstring,
        # "an interactive planning levers / sensitivity dashboard... a
        # screening worksheet, not a replacement for rebuilding the model":
        # hardcoded, client-independent lever rows with an editable test-
        # amount cell each, and formulas that *estimate* directional TNW/
        # Monte Carlo impact and rank the levers against each other. It reads
        # none of the `planning_levers` input files despite the dependency
        # declared below -- it restates nothing chosen, it screens
        # hypotheticals. User decision (2026-09-22, recorded in
        # `documentation/archive/superpowers/plans/2026-09-22-w11-planning-levers-retirement-
        # notes.md`): keep the sheet, fix the classification. Kind is
        # WORKSHEET, matching `current_vs_proposed` (also WHOLE_PLAN,
        # also computes a delta from figures produced elsewhere) rather than
        # REFERENCE/System, which is for sheets that restate or consolidate
        # without computing anything new (`tax_capacity`, Plan Data,
        # Assumptions). WORKSHEET's letter group is Comparisons (it was Reports
        # until 2026-10-03), so this also moves the sheet from System to
        # Comparisons -- see the SHEET_REGISTRY entry below.
        "planning_levers_echo", "Planning Levers", WORKSHEET, MEDIUM,
        "Interactive lever-screening worksheet: hardcoded test levers with "
        "editable amounts and formulas estimating directional impact on "
        "terminal net worth and Monte Carlo success, ranked against each other.",
        domain=WHOLE_PLAN, tier=ADVANCED,
        sheet="27. Planning Levers", tab="3E. Planning Levers",
        requires_inputs=(_in("planning_levers"),),
        # The "Current model anchor" block keeps its Monte Carlo success row
        # (the lever formulas below it reference fixed anchor cells, so the row
        # must not move) but shows "Not run (module off)" in place of a figure.
        degrades_without=(_soft("market_luck_stress_test",
                              "the Monte Carlo success figure in the model anchor"),),
    ),
    OutputModule(
        "assumptions_ref", "Assumptions", REFERENCE, MEDIUM,
        "Echoes the economic/tax assumptions used, for auditability.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="2. Assumptions", tab="5B. Assumptions",
        requires_inputs=(_in("assumptions"),),
    ),
    OutputModule(
        "plan_data_ref", "Plan Data", REFERENCE, MEDIUM,
        "Snapshot of all inputs behind the run.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        sheet="Plan Data", tab="5A. Plan Data",
        requires_inputs=tuple(_in(m) for m in ALL_INPUTS),
    ),
    OutputModule(
        "methodology_rerun", "Methodology & Re-Run", REFERENCE, LOW,
        "Explains the model and how to reproduce the run.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        optional=True, sheet="23. Methodology", tab="5F. Methodology",
    ),
    OutputModule(
        # Registry gap closed (#330 §7.1). Restates recommendations modeled on
        # other sheets, so it is a WORKSHEET rather than a COMPARISON: the
        # alternatives are not two things the user named, they are this plan
        # before and after the recommendations it already tracks.
        "current_vs_proposed", "Current vs Proposed", WORKSHEET, MEDIUM,
        "Every tracked recommendation, active or proposed, with its cash-flow delta.",
        domain=WHOLE_PLAN, tier=ADVANCED,
        optional=True,
        sheet="37. Current vs Proposed", tab="3D. Current vs. Proposed",
        requires_outputs=BASE_PROJECTION,
    ),
    OutputModule(
        "glossary", "Glossary", REFERENCE, LOW,
        "Defines terms used across the workbook.",
        domain=WHOLE_PLAN, tier=SIMPLE,
        optional=True, sheet="22. Glossary", tab="5G. Glossary",
    ),

    # ── Plan-flag features (#330 §5.3, W6) ──────────────────────────────────
    # Catalogued for the same reason every other feature is: so the nav gate,
    # the "where do I turn this on" note and the Plan Features census read one
    # declaration instead of a hand-written branch each. They are NOT
    # ``optional=True``: that field means "carries a client_optional_functions
    # .csv toggle", which these deliberately do not -- their switch is a plan
    # row that travels with the household's data. They own no workbook sheet
    # either, so they never reach the SHEET_REGISTRY join.
    OutputModule(
        "heloc", "HELOC", OPTIMIZATION, LOW,
        "Draw from a home-equity line for large discretionary spending "
        "instead of liquidating portfolio assets.",
        domain=HOUSING_PROPERTY, tier=ADVANCED,
        dashboard_step="heloc_strategy",
        gate_kind=GATE_PLAN_FLAG,
        gate_ref=("HELOC", "Setup", "heloc_enabled"),
        gate_enable_label="Enable HELOC Strategy",
        # WP1.2: feature_enabled() reads every plan flag through this field,
        # so HELOC declares it too (data_io.py parses the cell into
        # c['heloc_enabled']).
        gate_config_key="heloc_enabled",
        default_on=False,
    ),
    OutputModule(
        # No dashboard_step, no csv_sections -- unlike HELOC, this flag gates
        # a row GROUP inside Other Assets rather than a page or a shared
        # workbook-input section, via optionalModuleState()'s own
        # `sec === "Hybrid LTC"` branch (dashboard.js). That branch is a
        # THIRD hand-written gate, of the same kind W6 deliberately left
        # alone on HELOC's side (rowsForStep()'s "heloc_strategy" branch, see
        # the notes doc) -- not one of the two the scope line names for
        # removal. Catalogued here so the feature is visible to the taxonomy
        # and the double-gate guard below, without inventing a third gate map
        # this workstream has no consumer for.
        "hybrid_ltc_policy", "LTC/Life Policy", PROTECTION, LOW,
        "A hybrid long-term-care / life policy: premiums, face value and the "
        "benefit it pays against a care event.",
        domain=INSURANCE_CARE, tier=STANDARD,
        gate_kind=GATE_PLAN_FLAG,
        gate_ref=("Hybrid LTC", "Settings", "enabled"),
        gate_enable_label="Enabled",
        # data_io.py parses this cell into c['ltc_enabled'], not a mechanical
        # function of gate_ref[2] ("enabled") -- see gate_config_key's own
        # comment on OutputModule.
        gate_config_key="ltc_enabled",
        default_on=False,
    ),
    OutputModule(
        # DAF and QCD are one feature seen from two sides -- bunch giving for
        # the deduction, or give straight from the IRA -- so they share a
        # domain and differ only in where their rows live. #330 Q2 resolves
        # them identically, and QCD is the one that was already right.
        "daf_giving", "DAF Giving", OPTIMIZATION, LOW,
        "Contribute to a donor-advised fund in a high-income year and grant "
        "from it over later years.",
        domain=TAXES, tier=ADVANCED,
        # Deliberately no csv_sections. The DAF flag's own row lives in the
        # section it would gate, so a section gate here would hide the switch
        # that turns it back on. `entityCharitableGatedRows()` already gates
        # these rows the right way -- showing the enable row and hiding the
        # rest -- which is precisely what QCD has always done.
        gate_kind=GATE_PLAN_FLAG,
        gate_ref=("DAF", "Settings", "enabled"),
        gate_enable_label="Enabled",
        gate_config_key="daf_enabled",
        default_on=False,
    ),
    OutputModule(
        "qcd_giving", "QCD Giving", OPTIMIZATION, LOW,
        "Give directly from an IRA at 70.5+, satisfying required distributions "
        "without the amount landing in taxable income.",
        domain=TAXES, tier=ADVANCED,
        gate_kind=GATE_PLAN_FLAG,
        gate_ref=("Cashflow", "Charitable Giving", "qcd_enabled"),
        gate_enable_label="Enabled",
        gate_config_key="qcd_enabled",
        default_on=False,
    ),
    OutputModule(
        # Ticket 370: the Member QLAC sections on SS, Pensions & Annuities show only when this is on.
        # The switch is Member 1's qlac_enabled row; Member 2's own row is still set on the page, and a
        # plan where either member already has QLAC enabled keeps showing the sections (frontend gate).
        "qlac", "QLAC", OPTIMIZATION, LOW,
        "Qualified Longevity Annuity Contract: a deferred-income annuity bought with pre-tax "
        "retirement dollars and excluded from required distributions until it pays.",
        domain=INCOME_BENEFITS, tier=ADVANCED,
        gate_kind=GATE_PLAN_FLAG,
        gate_ref=("Income Streams", "Member 1 QLAC", "qlac_enabled"),
        gate_enable_label="Enable QLAC",
        gate_config_key="qlac_enabled",
        default_on=False,
    ),
    # ── WP1.3: page-level switches for pages that used to be always on. ──
    # Default-on, no workbook sheet, no CSV row (see ``csv_row``): existing
    # plans see no change; the switch becomes writable with plan_rows (WP4).
    OutputModule(
        "insurance_inputs", "Insurance", WORKSHEET, MEDIUM_HIGH,
        "Insurance policies and annuity/special-income illustrations the "
        "survivor, estate and life-insurance sections read.",
        domain=INSURANCE_CARE, tier=STANDARD,
        optional=True, csv_row=False, dashboard_step="annuity_death_benefits",
    ),
    OutputModule(
        "reserve_requirements", "Reserve Requirements", WORKSHEET, MEDIUM_HIGH,
        "The cash reserve floor the plan protects before drawing investments.",
        domain=INVESTMENTS, tier=STANDARD,
        optional=True, csv_row=False, dashboard_step="assets_home_cash",
    ),
    # Portfolio Draw Forecast (design 2026-12-02 §13): turns the engine's annual per-account
    # draws into a rolling monthly schedule of what to sell. It changes no projected number.
    # Hard dependency: the draw trigger is the cash floor Reserve Requirements owns, so the
    # resolver keeps that switch on while this one is on. Soft: account_import fills the
    # year-to-date ledger and qcd_giving adds the QCD-before-RMD rule. Asset Allocation is NOT
    # a dependency: it is a core module with no switch, and the target allocation the
    # rebalancing choice reads is plan data (the planning_levers targets input below).
    # tax_loss_harvesting / gain_harvesting are not dependencies either: their toggles gate
    # only their sheets; the engine follows tlh_policy / gain_harvest_policy.
    OutputModule(
        "draw_forecast", "Draw Forecast", PROJECTION, MEDIUM,
        "A rolling monthly schedule of which account and which holdings or tax lots to sell, "
        "built from the projection's annual draws.",
        domain=INVESTMENTS, tier=STANDARD,
        optional=True, csv_row=False, default_on=True,
        sheet="41. Draw Forecast", tab="1H. Draw Forecast",
        dashboard_step="draw_forecast",
        requires_inputs=(_in("holdings", "lots", "basis"), _in("pricing"),
                         _in("assets", "cash"), _in("household", "dob"),
                         _in("planning_levers", "targets")),
        requires_outputs=("reserve_requirements",),
        degrades_without=(
            _soft("account_import",
                  "the year-to-date withdrawn and remaining amounts for the current year"),
            _soft("qcd_giving", "the rule that schedules a QCD before an RMD draw"),
        ),
        engine_participation=False,
    ),
    # Owner draw selection (design 2026-12-03): which member's account of a tax type the
    # withdrawal cascade draws. The switch changes the projection itself, not a sheet:
    # off, or mode pro_rata, the split between accounts is the historical balance-weighted
    # one. Default off, no CSV row (WP1.3 rule for new features).
    OutputModule(
        "owner_draw_selection", "Owner Draw Selection", PROJECTION, MEDIUM,
        "Choose which member's account of a tax type is drawn first, by a named rule or by "
        "scoring the rules against the plan.",
        domain=WHOLE_PLAN, tier=EXPERT,
        optional=True, csv_row=False, default_on=False,
        requires_inputs=(_in("household", "dob"), _in("assets")),
        # optimize mode only (planning_engines.optimize_owner_draw_policy).
        degrades_without=(
            _soft("market_luck_stress_test",
                  "the feasibility check on the chosen owner policy; the choice is labelled unchecked"),
            _soft("roth_conversion_plan",
                  "the re-check of the Roth strategy under the chosen owner policy"),
        ),
        engine_participation=True,
    ),
    # ── WP12.2: Rental Properties (design 2026-10-05 §5). ──
    # The projection reads c['rental_properties'] only while this is on
    # (src/projection_stages/rental_property.py). The Rental Properties page
    # (WP12.6, step ``rental_properties`` under Investments & Property) owns
    # the data; no workbook sheet yet (WP12.7); default off, no CSV row (WP1.3
    # rule for new features). The nav step hides while off unless properties
    # are stored (the page then shows its off state, see the frontend gate).
    OutputModule(
        "rental_property_income", "Rental Properties", PROJECTION, MEDIUM,
        "Rental real estate: rent, expenses, mortgage, depreciation, passive-loss "
        "limits, cash flow, equity and sale with depreciation recapture.",
        domain=HOUSING_PROPERTY, tier=ADVANCED,
        optional=True, csv_row=False, default_on=False,
        engine_participation=True, dashboard_step="rental_properties",
        auto_off_without_data=True,
        # WP12.7: the workbook sheet exists only while the feature is on (design section 7).
        sheet="40. Rental Properties", tab="1E. Rental Properties",
    ),
    # Item 359: the account reconciliation page and the daily import panel are
    # generic -- some other process populates the data. Default on, no CSV row.
    OutputModule(
        "account_import", "Third-party transaction and account balance auto-import",
        WORKSHEET, MEDIUM,
        "Import transactions and account balances that another process drops in a "
        "folder, and reconcile the app's account numbers against them.",
        domain=WHOLE_PLAN, tier=STANDARD,
        optional=True, csv_row=False, dashboard_step="monarch_reconciliation",
    ),
    OutputModule(
        "planning_workbench", "Planning Workbench", WORKSHEET, LOW,
        "Compare the baseline, named change sets and stress-suite results in "
        "one place, then decide what to adopt.",
        domain=WHOLE_PLAN, tier=EXPERT,
        optional=True, csv_row=False, dashboard_step="strategy_workbench",
    ),
]

CATALOG: Dict[str, OutputModule] = {m.key: m for m in _OUTPUTS}


# ─────────────────────────────────────────────────────────────────────────────
# Query / resolver API
# ─────────────────────────────────────────────────────────────────────────────
def get(key: str) -> OutputModule:
    """Return the spec for ``key`` (raises KeyError if unknown)."""
    return CATALOG[key]


def by_kind(kind: str) -> List[OutputModule]:
    """Outputs of ``kind``, ordered by descending demand then name."""
    if kind not in KINDS:
        raise ValueError(f"unknown kind: {kind!r}")
    return sorted((m for m in _OUTPUTS if m.kind == kind),
                  key=lambda m: (DEMAND_RANK[m.demand], m.name))


def step_gate_map() -> Dict[str, str]:
    """{dashboard_step_id: optional_module_key} for every module that owns a
    nav step outright (§7.4). The frontend hides that step whenever the
    module is off, replacing a hand-maintained if/else chain
    (``stepGatedByOptionalModule``) with this single source of truth.
    """
    out = {m.dashboard_step: m.key for m in _OUTPUTS
           if m.dashboard_step and m.gate_kind == GATE_MODULE_TOGGLE}
    for m in _OUTPUTS:
        if m.gate_kind == GATE_MODULE_TOGGLE:
            for step in m.extra_steps:
                out[step] = m.key
    return out


def rowless_defaults() -> Dict[str, bool]:
    """{module_key: default_on} for switchable features with no CSV row
    (``csv_row=False``). The frontend reads an absent row as off for every
    other toggle; for these it must read the registry default instead."""
    return {m.key: m.default_on for m in _OUTPUTS
            if m.optional and m.gate_kind == GATE_MODULE_TOGGLE and not m.csv_row}


def flag_gate_map() -> Dict[str, Dict[str, object]]:
    """{dashboard_step_id: {...}} for every step gated by a PLAN FLAG (§5.3).

    The sibling of :func:`step_gate_map`, and deliberately a separate map
    rather than more rows in that one: the two are read with different
    predicates on the frontend (``optionalFunctionEnabled(key)`` vs
    ``sectionFlagEnabled(section, subsection, label)``), so merging them would
    only force the caller to re-derive which kind it was holding.

    Each value carries what the frontend needs to both *evaluate* the gate and
    *explain* it:

      * ``key`` / ``name``  — the module's identity and display name.
      * ``ref``             — ``[section, subsection, label]``, exactly the
                              arguments ``sectionFlagEnabled()`` takes.
      * ``enable_label``    — the flag row's display name, for the click-path
                              in the "where do I turn this on" note.

    >>> flag_gate_map()["heloc_strategy"]["ref"]
    ['HELOC', 'Setup', 'heloc_enabled']
    """
    return {
        m.dashboard_step: {
            "key": m.key,
            "name": m.name,
            "ref": list(m.gate_ref or ()),
            "enable_label": m.gate_enable_label,
        }
        for m in _OUTPUTS
        if m.dashboard_step and m.gate_kind == GATE_PLAN_FLAG
    }


def section_gate_map() -> Dict[str, str]:
    """{csv_section: optional_module_key} for every input-CSV section a
    module gates within a step that stays visible regardless (§7.4).
    Replaces the hand-maintained ``ROW_MODULE_GATES`` object in dashboard.js.
    """
    # No plan flag declares csv_sections today (see the hybrid_ltc_policy
    # entry above), so no filter is needed here the way step_gate_map() needs
    # one for flag-gated steps -- but if a future entry adds one, this walks
    # ALL of ``_OUTPUTS`` including plan flags, which would silently report
    # that section permanently off via optionalFunctionEnabled(). Filtering
    # here preemptively, at zero cost while the case doesn't exist, is cheaper
    # than re-discovering the bug step_gate_map() had.
    out: Dict[str, str] = {}
    for m in _OUTPUTS:
        if m.gate_kind != GATE_MODULE_TOGGLE:
            continue
        for section in m.csv_sections:
            out[section] = m.key
    return out


def optional_keys() -> List[str]:
    """Keys of modules that carry a client_optional_functions.csv toggle."""
    return [m.key for m in _OUTPUTS if m.optional]


def core_keys() -> List[str]:
    """Keys of always-on core modules (no switch of any kind).

    W6 narrowed this: a plan-flag module is not optional (it carries no
    client_optional_functions.csv toggle) but it is emphatically not always-on
    either -- HELOC defaults to NO. Reading "not optional" as "core" would
    have quietly promoted every plan flag into the always-on set.
    """
    return [m.key for m in _OUTPUTS
            if not m.optional and m.gate_kind == GATE_MODULE_TOGGLE]


def plan_flag_keys() -> List[str]:
    """Keys of modules switched by a plan-data flag rather than a toggle."""
    return [m.key for m in _OUTPUTS if m.gate_kind == GATE_PLAN_FLAG]


def plan_flag_enabled(c, key: str) -> bool:
    """True when the plan flag ``key`` is on, read from its own config key.

    The plan-flag analogue of :func:`module_enabled` -- a dedicated accessor
    with the same ``(c, '<literal key>')`` shape, so a call site reads a plan
    flag the same recognizable way a call site reads a CSV toggle. It exists
    because a plan flag's state is not stored in ``c['opt']`` at all (that
    mapping is client_optional_functions.csv toggles only); it is parsed
    straight off the plan CSV into its own key by data_io.py, named here by
    :attr:`OutputModule.gate_config_key` rather than re-derived from
    ``gate_ref`` (which names the CSV cell, not the runtime key it loads
    into -- see that field's own comment).

    Routing a call site through this accessor, instead of the raw
    ``c.get('<config key>', False)`` it replaces, is what lets
    tests/test_module_toggle_call_site_enforcement.py's sweep recognize the
    site as a plan-flag read at all: unlike ``module_enabled(`` and
    ``c['opt']``, a raw literal config-key read is syntactically
    indistinguishable from any other typed input field, so the sweep matches
    calls to this accessor by name instead of guessing at literals.

    WP1.2: a thin wrapper over :func:`feature_enabled`, which owns the read.
    """
    assert CATALOG[key].gate_kind == GATE_PLAN_FLAG, (
        f"{key}: plan_flag_enabled() is for plan flags; use feature_enabled()")
    return feature_enabled(c, key)


def prerequisite_outputs(key: str, transitive: bool = True) -> List[str]:
    """Prerequisite output keys for ``key`` (transitive by default, excludes self).

    Order is deterministic: direct prerequisites first, then their prerequisites,
    depth-first, de-duplicated.
    """
    if key not in CATALOG:
        raise KeyError(key)
    ordered: List[str] = []
    stack = list(CATALOG[key].requires_outputs)
    while stack:
        dep = stack.pop(0)
        if dep in ordered or dep == key:
            continue
        ordered.append(dep)
        if transitive:
            stack.extend(CATALOG[dep].requires_outputs)
    return ordered


def auto_off_keys() -> List[str]:
    """Features that switch themselves off at a build while the plan holds no data for
    them (``OutputModule.auto_off_without_data``), in catalog order."""
    return [m.key for m in _OUTPUTS if m.auto_off_without_data]


# The one sentence every screen that turns such a feature on shows (Plan Features, the
# nav Features popover, a page's "Turn on" button). Served to the UI in the config
# payload so the wording lives here, beside the rule it describes.
AUTO_OFF_WARNING = ("{name} turns itself off at the next build if no data has been "
                    "entered for it. Enter its data before you build.")


def soft_dependents(key: str) -> List[SoftDependency]:
    """``(module, what it loses)`` for everything that degrades without ``key``.

    This is the direction the UI actually asks about. ``degrades_without`` is
    written on the *dependent* ("Exec Summary shows less without Monte Carlo"),
    but the question a user has is at the switch they are about to flip
    ("what does turning Monte Carlo off cost me?"). Inverting it here keeps the
    declaration in the one place a reader of that module will look, and keeps
    the two directions from being hand-maintained separately -- the
    hand-typed-twin problem #329 exists to end.

    Unlike :func:`prerequisite_outputs` this is deliberately NOT transitive:
    soft degradation does not compose (Exec Summary saying less does not make
    whatever reads Exec Summary say less), and it never auto-enables anything.

    Returns catalog-declaration order, so the sentence built from it is stable
    across runs. Empty for a module nothing degrades without -- which is most
    of them.

    >>> soft_dependents("market_luck_stress_test")[0]
    ('executive_summary', 'the success-probability headline')
    """
    if key not in CATALOG:
        raise KeyError(key)
    return [(m.key, loses) for m in _OUTPUTS
            for dep, loses in m.degrades_without if dep == key]


def engine_participants() -> List[str]:
    """Keys whose toggle changes the projection itself (``engine_participation``).

    #330 §3.1's F3 asks whether the engine and the sheets agree about which
    modules are on. This is the list that question is asked *about*; without it
    F3 can only be asserted, not checked.
    """
    return [m.key for m in _OUTPUTS if m.engine_participation]


# ─────────────────────────────────────────────────────────────────────────────
# Sheet registry (system review 2026-08-04, architect finding
# `sheet-identity-scattered-across-five-tables`)
# ─────────────────────────────────────────────────────────────────────────────
# Sheet identity used to be hand-typed across five places: this module's
# OPTIONAL_MODULE_SHEETS, plus workbook_common.py's V5_LAYOUT,
# WORKBOOK_SECTION_LAYOUT, SHEET_LETTER_ORDER, and SHEET_DISPLAY_TITLES. Adding
# a sheet meant editing all five and hoping none drifted. SHEET_REGISTRY is now
# the one place a sheet's identity is declared; every one of those five tables
# is derived from it (OPTIONAL_MODULE_SHEETS immediately below; the other four
# in workbook_common.py). tests/test_sheet_table_consistency.py is the safety
# net that pins the derived shape against the pre-registry hand-typed one.
#
# Lives here (not workbook_common.py) for the same reason OPTIONAL_MODULE_SHEETS
# always has: config_service and other API callers need per-module gating
# status (module_status, below) without importing the openpyxl-backed
# reporting package — workbook_common imports these back from here.
#
# Fields:
#   v5_code       -- section code used by the legacy build-time V5_LAYOUT list,
#                    or None for sheets created by a dedicated code path
#                    instead of the main creation loop ('Plan Data', 'S-Corp
#                    vs LLC').
#   section       -- physical tab-group code in WORKBOOK_SECTION_LAYOUT, or
#                    None for sheets absent from the visible nav (hidden
#                    helpers, plus a few reports intentionally excluded).
#   section_rank  -- display order within `section`, independent of
#                    letter_rank. The two ranks order a sheet within its group
#                    and may differ; the two *groups* may not. `section` and
#                    `letter_prefix` naming different groups is the `2I` /
#                    `3D`-`3F` contradiction (#329 §3.1) -- '27. Planning
#                    Levers' used to sit in section '4' while lettered into
#                    '2' -- and validate() now rejects it at import.
#   letter_prefix -- number-prefix group in SHEET_LETTER_ORDER, or None.
#   letter_rank   -- display order within `letter_prefix`.
#   display       -- title after "1A. " in the final sheet name, or None if
#                    the sheet never appears in the final numbered/lettered
#                    nav.
#   module_key    -- OPTIONAL_MODULE_SHEETS gating key, or None if always-on.
#   slug          -- #329 P2 (W2): the letter-independent stable identity.
#                    Unlike the dict key above (a legacy build-time name that
#                    still carries old V5 numbering, e.g. '11C. HSA
#                    Drawdown') and unlike the final display name (whose
#                    letter shifts with every other toggle, #1.1's
#                    shifting-letters defect), `slug` never changes: not when
#                    a module is added/removed/reordered, not when `display`
#                    is reworded. It is the identity an external ticket,
#                    design doc, or support note should reference instead of
#                    a letter. Required (no default) so a new sheet cannot be
#                    added without picking one; validate() asserts every slug
#                    is unique. workbook_common.compute_final_sheet_renames
#                    dual-keys FINAL_SHEET_RENAMES by both the dict key and
#                    the slug, so `FINAL_SHEET_RENAMES[slug]` always resolves
#                    -- but the in-cell text substitution pass
#                    (_replace_text_refs) still searches for the dict-key
#                    string, not the slug: slugs are short snake_case
#                    fragments ('tax_capacity', 'pc_umbrella') that could
#                    collide with an unrelated internal identifier already
#                    sitting inside existing cell prose, where the long,
#                    punctuated dict-key strings ('11B. Tax Capacity') can't.
SheetSpec = namedtuple(
    'SheetSpec',
    'v5_code section section_rank letter_prefix letter_rank display module_key slug',
)


# The kind -> letter-group map validate() enforces below. #329 §3.1: a sheet's
# workbook group is a CONSEQUENCE of its module's kind, not a second fact typed
# beside it. `_visible()` (below) derives every sheet's `section`/
# `letter_prefix` from this table -- there is no hand-typed twin left for
# validate() to check against; the invariant is now structural.
#
# COMPARISON has its own group ('3. Comparisons'), and PROTECTION joins
# STRESS_TEST under '4. Risks' -- #329 §3.2's regrouping. DIAGNOSTICS and
# REFERENCE take '5' ('5. Reference' -- #332 renamed the old '5. System'):
# group '4' is claimed by Risks, and #329 never named that section in its own
# numbering (it is outside its scope; see
# documentation/archive/superpowers/plans/2026-09-21-w3-workbook-regrouping-notes.md).
#
# WORKSHEET shares '1' with PROJECTION deliberately: a worksheet restates
# figures computed elsewhere, which is what a report does (`current_vs_
# proposed`). REFERENCE also restates figures computed elsewhere but files
# in Reference instead (`tax_capacity`, alongside Plan Data/Assumptions/
# Methodology/Glossary) -- the two kinds exist because the same shape of
# module can be placed in either group, and `domain` (independent of both)
# is what a future UI groups by regardless of which one a sheet lands in.
#
# Derived from KIND_ANSWER_TYPE / ANSWER_TYPES (#332 §1.2) -- the letter is
# just that answer type's 1-based position, never hand-typed.
KIND_LETTER_PREFIX: Dict[str, str] = {
    k: str(ANSWER_TYPES.index(at) + 1) for k, at in KIND_ANSWER_TYPE.items()
}

# Reverse of CATALOG: stable sheet name -> its module's `kind`. Every sheet
# that reaches the visible nav is guaranteed an entry here by validate()'s
# guard (3) below -- a KeyError out of `_group_for` means that guard would
# already have failed.
_SHEET_KIND: Dict[str, str] = {m.sheet: m.kind for m in CATALOG.values() if m.sheet}


def _group_for(sheet_name: str) -> str:
    return KIND_LETTER_PREFIX[_SHEET_KIND[sheet_name]]


def _visible(name, v5_code=None, section_rank=None, letter_rank=None,
             display=None, module_key=None, *, slug):
    """A sheet that appears in the numbered/lettered nav. `section` and
    `letter_prefix` are DERIVED from the sheet's module's `kind` via
    KIND_LETTER_PREFIX -- never hand-typed (#329 F7). `section_rank` and
    `letter_rank` still take an explicit ordering key each; the two may
    differ (see the field doc above) so both stay explicit. `slug` is the
    letter-independent stable identity (#329 P2 / W2) -- required, like the
    original `_spec`.
    """
    group = _group_for(name)
    return name, SheetSpec(v5_code, group, section_rank, group, letter_rank,
                            display, module_key, slug)


def _hidden(name, v5_code=None, module_key=None, *, slug):
    """A sheet that is created and dispatched but deliberately absent from
    the visible nav (merged into another sheet, or not yet restored)."""
    return name, SheetSpec(v5_code, None, None, None, None, None, module_key, slug)


SHEET_REGISTRY = dict([
    _visible('1. Executive Summary', '1', 0, 0, 'Executive Summary', slug='executive_summary'),
    _visible('Plan Data', None, 0, 0, 'Plan Data', slug='plan_data'),
    _visible('2. Assumptions', '4', 1, 1, 'Assumptions', slug='assumptions'),
    _visible('3. Balance Sheet', '1', 3, 3, 'Balance Sheet', slug='balance_sheet'),
    _visible('4. Asset Allocation', '2', 1, 1, 'Asset Allocation', slug='asset_allocation'),
    _visible('5. Net Worth Projection', '1', 1, 1, 'Net Worth', slug='net_worth'),
    _visible('6. Cash Flow Projection', '1', 2, 2, 'Cash Flow', slug='cash_flow'),
    _visible('7. Lifetime Tax', '1', 4, 4, 'Lifetime Taxes', 'lifetime_tax_projection', slug='lifetime_taxes'),
    _visible('8. Charts Dashboard', '1', 5, 5, 'Charts', 'charts_dashboard', slug='charts'),
    # #329 §1.2/§3.3 (W9): restored from hidden -- built and gated
    # identically before and after, only the lettered nav visibility changes.
    # letter_rank 2 sits it between Asset Allocation (1) and Social Security
    # (3), matching #329 §3.3's UI ordering (Roth · HSA · Asset Allocation ·
    # Withdrawal Sequencing · Social Security · ...).
    _visible('9. Retirement Strategy', '1', 2, 2, 'Withdrawal Sequencing', 'retirement_strategy', slug='retirement_strategy'),
    _visible('S-Corp vs LLC', None, 0, 1, 'S-Corp vs LLC', 'scorp_vs_llc', slug='s_corp_vs_llc'),
    _visible('10. Social Security', '2', 3, 3, 'Social Security', 'social_security_timing', slug='social_security'),
    _visible('11. Roth Conversion', '2', 0, 0, 'Roth Conversion', 'roth_conversion_plan', slug='roth_conversion'),
    # section_rank/letter_rank are sort keys, not slots -- 0.5 sits it right
    # after Roth Conversion (rank 0) without renumbering anything else.
    #
    # W8b set `module_key`. The sheet still self-gates its *content* on
    # `hsa_withdrawal_mode == 'optimize'` (it renders a "not applicable" note
    # in every other mode); that is a planning lever, not a feature switch,
    # and both now apply. The toggle decides whether the sheet exists at all;
    # the mode decides what it says when it does. See the `hsa_drawdown`
    # CATALOG entry for why the toggle stops at the sheet and deliberately
    # does not reach the engine's `optimize` branch.
    _visible('11C. HSA Drawdown', '2', 0.5, 0.5, 'HSA Drawdown', 'hsa_drawdown', slug='hsa_drawdown'),
    _visible('12. Charitable Giving', '2', 5, 5, 'Charitable Giving', 'charitable_giving', slug='charitable_giving'),
    # section_rank AND letter_rank 18/19 (above the highest plan-optimizer
    # rank, 17/15 on Housing Comparison, in BOTH dimensions) puts Tax-Loss
    # Harvesting and Gain Harvesting last and adjacent within '2. Optimizers'
    # -- densely, in both physical tab order (section_rank drives
    # WORKBOOK_SECTION_LAYOUT's sheet order, hence the divider tab's listed
    # rows and the real tab strip) and lettering (letter_rank). Moving only
    # one of the two ranks leaves them agreeing on the letter but not the
    # physical position, or vice versa -- W3's "This year's actions" divider
    # (build_workbook_section_divider) renders right before whichever of the
    # two survives module gating and appears first in that physical order.
    _visible('12B. Tax-Loss Harvesting', '2', 18, 18, 'Tax-Loss Harvesting', 'tax_loss_harvesting', slug='tax_loss_harvesting'),
    _visible('12C. Gain Harvesting', '2', 19, 19, 'Gain Harvesting', 'gain_harvesting', slug='gain_harvesting'),
    _visible('13. State Residency', '2', 0, 0, 'State Residency', 'state_residency', slug='state_residency'),
    _visible('14. Estate Plan', '2', 6, 6, 'Estate & Legacy Planning', 'estate_legacy_plan', slug='estate_legacy_planning'),
    _visible('15. Market-Luck Stress Test', '3', 0, 0, 'Monte Carlo', 'market_luck_stress_test', slug='monte_carlo'),
    # #329 §1.2/§3.3 (W9): restored from hidden. rank 2 lands it as '3C'
    # (State Residency=A, S-Corp vs LLC=B) -- matching the catalog entry's
    # own `tab="3C. Scenario Analysis"`, set in anticipation of this.
    _visible('16. Scenario Analysis', '3', 2, 2, 'Scenario Analysis', 'what_if_analysis', slug='scenario_analysis'),
    # W3 (#329 O10): LTC Stress Test is no longer merged into Life Insurance
    # -- it gets its own tab under '4. Risks' (4.1 stress tests), letter_rank
    # 2 so it sits between Survivor (1) and the protection decisions (3+).
    # Same slug W2 assigned it while it was still hidden -- its identity
    # didn't change, only its visibility.
    _visible('17. LTC Stress Test', '3', 2, 2, 'LTC Stress Test', 'long_term_care_stress', slug='ltc_stress_test'),
    _visible('18. Survivor Stress Test', '3', 1, 1, 'Survivor', 'survivor_stress_test', slug='survivor_stress_test'),
    # #329 §1.2/§3.3 (W9): new sheet, rank 2.5 -- the fourth "4.1 stress
    # test", after LTC Stress Test (2) and before the "4.2 protection
    # decisions" that follow (Life Insurance Need at 3, etc).
    # display avoids "/" -- illegal in an openpyxl/Excel worksheet title,
    # unlike the catalog's own "Divorce / QDRO" module name, which only ever
    # appears in cell text, never as a sheet title.
    _visible('39. Divorce QDRO Stress Test', '3', 2.5, 2.5, 'Divorce-QDRO', 'divorce_qdro', slug='divorce_qdro_stress_test'),
    # letter_rank 3 (was 2): LTC Stress Test's split-out tab now sits at 2.
    # slug renamed from W2's 'ltc_life_insurance' -- that name matched the
    # merged concept (#329 O10 unmerges it here); 'life_insurance_need'
    # matches this sheet's module key and its now-standalone identity.
    _visible('19. Life Insurance', '3', 3, 3, 'Life Insurance Need', 'life_insurance_need', slug='life_insurance_need'),
    _visible('20. RMD Audit', '4', 5, 4, 'RMD Audit', 'rmd_audit', slug='rmd_audit'),
    _visible('21. Quality Control', '4', 4, 3, 'Quality Control', slug='quality_control'),
    _visible('22. Glossary', '4', 7, 6, 'Glossary', 'glossary', slug='glossary'),
    _visible('23. Methodology', '4', 6, 5, 'Methodology', 'methodology_rerun', slug='methodology'),
    # #329 §1.2 (W9): restored from hidden. Not in #329 §3.3's UI list (only
    # Asset Allocation is), so this is workbook-only -- no dashboard_step.
    # rank 4 sits after Social Security (3), before Charitable Giving (5).
    _visible('24. Asset Location', '2', 4, 4, 'Asset Location', 'asset_location', slug='asset_location'),
    # W8b: `module_key` set on both YTD sheets. Each names its OWN module key,
    # not the bundle parent's -- the bundle is resolved inside
    # `_base_enabled`, so OPTIONAL_MODULE_SHEETS keeps its one-key-one-sheet
    # shape and the build gate needs no special case. Before W8b both were
    # always-on; per W8a's finding, `optional=True` on the CATALOG entry alone
    # would not have stopped either sheet being built.
    _visible('25. Account Reconciliation', '4', 3, 2, 'Account Reconciliation', 'account_reconciliation', slug='account_reconciliation'),
    _hidden('26. Workbook Warnings', 'H', slug='workbook_warnings'),
    # W11 addendum (2026-09-22): recatalogued WORKSHEET (was REFERENCE).
    # 2026-10-03: WORKSHEET now files under Comparisons, so rank 4/4 lands it
    # right after Current vs Proposed (3/3), which follows Scenario Analysis (2/2).
    _visible('27. Planning Levers', '4', 4, 4, 'Planning Levers', slug='planning_levers'),
    _visible('11B. Tax Capacity', '2', 8, 8, 'Tax Capacity', 'tax_capacity', slug='tax_capacity'),
    _visible('29. Spending Summary', '1', 6, 6, 'Spending Summary', 'spending_summary', slug='spending_summary'),
    _visible('30. Education Funding', '2', 9, 9, 'Education Funding', 'education_funding_529', slug='education_funding'),
    # letter_rank 4-6 (was 3-5): the protection decisions now sit after LTC
    # Stress Test's own tab (2) and Life Insurance Need (3) in '4. Risks'.
    _visible('31. Existing Life Insurance', '3', 4, 4, 'Existing Life Insurance', 'existing_life_insurance', slug='existing_life_insurance'),
    _visible('32. Disability Income', '3', 5, 5, 'Disability Income', 'disability_income_insurance', slug='disability_income'),
    _visible('33. P&C Umbrella', '3', 6, 6, 'P&C Umbrella', 'property_casualty_umbrella', slug='pc_umbrella'),
    _visible('34. Business Succession', '2', 12, 12, 'Business Succession', 'business_succession', slug='business_succession'),
    _visible('35. Equity Compensation', '2', 10, 10, 'Equity Compensation', 'equity_compensation', slug='equity_compensation'),
    _visible('36. Special-Needs Planning', '2', 11, 11, 'Special-Needs Planning', 'special_needs_planning', slug='special_needs_planning'),
    _visible('37. Current vs Proposed', '1', 3, 3, 'Current vs. Proposed', 'current_vs_proposed', slug='current_vs_proposed'),
    # 2026-09-09 housing-estimate design, §7.0 H7: the three-axis housing
    # trajectory sweep -- see src/housing_comparison.py.
    # section_rank/letter_rank 17/15 sit right
    # after '11B. Tax Capacity' (16/14), the highest currently used in
    # section '2'/letter_prefix '2', without renumbering anything else.
    # Kept short ("Comparison", not "Trajectory Comparison") because a
    # build-time sheet TITLE is a real openpyxl worksheet name, capped at 31
    # characters -- "38. Housing Trajectory Comparison" (33 chars) tripped
    # that limit.
    _visible('38. Housing Comparison', '2', 17, 15, 'Housing Comparison', 'housing_trajectory_comparison', slug='housing_comparison'),
    # WP12.7 (design 2026-10-05 section 7, owner decision 2026-10-13): Rental Properties,
    # section 1 (Reports) after Balance Sheet (rank 3), before Lifetime Taxes (4), present
    # only while the rental_property_income feature is on (module_key gates it).
    _visible('40. Rental Properties', '1', 3.5, 3.5, 'Rental Properties', 'rental_property_income', slug='rental_properties'),
    # Draw Forecast (plan 2026-12-02 Phase 8): the page's result as a sheet, the last report so
    # no other sheet's letter moves; present only while draw_forecast is on.
    _visible('41. Draw Forecast', '1', 7, 7, 'Draw Forecast', 'draw_forecast', slug='draw_forecast'),
])

# OPTIONAL_MODULE_SHEETS maps each client_optional_functions.csv toggle key to
# the legacy build-time sheet name(s) it owns, derived from SHEET_REGISTRY.
# workbook_builder skips both the computation and the build_sheetN() call when
# a module is disabled, and prunes the final workbook layout so section
# dividers never link to a removed sheet. Keys with module_key=None are
# always-on core sheets (Executive Summary, Balance Sheet, Cash Flow, Asset
# Allocation, Planning Levers, QC, Plan Data, …) and are never dropped.
OPTIONAL_MODULE_SHEETS: Dict[str, List[str]] = {}
for _sheet_name, _sheet_spec in SHEET_REGISTRY.items():
    if _sheet_spec.module_key:
        OPTIONAL_MODULE_SHEETS.setdefault(_sheet_spec.module_key, []).append(_sheet_name)
del _sheet_name, _sheet_spec


def _prereq_switch_keys() -> set:
    """Switchable keys that take part in prerequisite auto-selection.

    Every key that owns a workbook sheet (``OPTIONAL_MODULE_SHEETS``), plus the optional
    modules with NO sheet that stand in a hard-prerequisite relation with another optional
    module, on either side. Without this a sheetless feature (``draw_forecast`` and the
    ``reserve_requirements`` it needs) is invisible to ``effective_enabled_modules`` and
    ``module_status``, so its hard dependency would silently never be enforced.
    Sheetless modules with no such relation stay out, so nothing else changes.
    """
    keys = set(OPTIONAL_MODULE_SHEETS)
    for m in _OUTPUTS:
        if not m.optional:
            continue
        deps = [d for d in prerequisite_outputs(m.key) if CATALOG[d].optional]
        if deps:
            keys.add(m.key)
            keys.update(deps)
    return keys


PREREQ_SWITCH_KEYS = frozenset(_prereq_switch_keys())


def _force_disabled(key):
    """True iff ``key`` is explicitly named in RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES."""
    forced_off = os.environ.get('RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES', '')
    if not forced_off:
        return False
    k = str(key).strip().lower()
    return k in {m.strip().lower() for m in forced_off.split(',') if m.strip()}


def force_override(key) -> Optional[Tuple[str, str]]:
    """``(state, env_var)`` when an env override decides ``key``, else ``None``.

    #330 Q7: the three ``RETIREMENT_SYSTEM_FORCE_*`` variables are already an
    out-of-band admin tier (tests use them). The ticket asked whether the UI
    should grow a writable equivalent; the answer was no -- a second precedence
    rule layered on :func:`_base_enabled`'s existing four is exactly what #329
    exists to stop. What the UI *should* do is **disclose** an active override,
    read-only, so the switch page cannot silently disagree with what the build
    did.

    The precedence here mirrors :func:`_base_enabled` step for step, and must
    keep mirroring it: a disclosure that reports a different winner than the
    gate actually used would be worse than no disclosure at all.
    ``state`` is ``"enabled"`` or ``"disabled"``; ``env_var`` is the variable
    that decided it, so the UI can name it rather than say "something".
    """
    if _force_disabled(key):
        return ("disabled", "RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES")
    k = str(key).strip().lower()
    forced_on = os.environ.get('RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES', '')
    if forced_on and k in {m.strip().lower() for m in forced_on.split(',') if m.strip()}:
        return ("enabled", "RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES")
    if os.environ.get('RETIREMENT_SYSTEM_FORCE_ALL_MODULES') == '1':
        return ("enabled", "RETIREMENT_SYSTEM_FORCE_ALL_MODULES")
    return None


def _base_enabled(c, key):
    """Raw toggle state for ``key`` from env overrides + saved ``c['opt']``.

    This is the pre-Phase-2 gating logic, WITHOUT prerequisite auto-selection.
    Absent keys read the module's ``default_on`` (True for every module
    toggle, and for unknown keys) so always-on core sheets are never dropped.
    Only reached for module toggles: :func:`feature_enabled` answers plan
    flags before it gets here.
    """
    k = str(key).strip().lower()
    if _force_disabled(key):
        return False
    forced_on = os.environ.get('RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES', '')
    if forced_on:
        if k in {m.strip().lower() for m in forced_on.split(',') if m.strip()}:
            return True
    if os.environ.get('RETIREMENT_SYSTEM_FORCE_ALL_MODULES') == '1':
        return True
    # #330 §3.3 (W8b): a bundled module's switch is its parent's row. Resolved
    # HERE, below the env tier and above the saved-toggle read, which puts it
    # in exactly one place: every consumer -- the build gate's generic loop
    # over OPTIONAL_MODULE_SHEETS, effective_enabled_modules(), module_status()
    # and module_enabled() itself -- goes through this function, so none of
    # them can forget the bundle the way `deterministic_engine.py` forgot the
    # accessor before W7.
    #
    # Below the env tier on purpose: the RETIREMENT_SYSTEM_FORCE_* variables
    # are a per-key admin tier (the gating tests name individual modules), and
    # a member named there must still win for itself. The parent's own force
    # state is not skipped either -- the recursive call runs it through this
    # same ladder from the top.
    # The case-insensitive catalog lookup (`_catalog_entry`) mirrors the
    # case-insensitive `opt` scan in `_read_switch`: every catalog key is
    # lowercase snake_case, so a caller spelling one differently would
    # otherwise skip the bundle and fall through to the member's own
    # (never-set) toggle, silently reading default-on.
    m = _catalog_entry(key)
    if m is not None and m.gated_by:
        return _base_enabled(c, m.gated_by)
    # A module gated by plan flags is on iff any of them is (Charitable Giving
    # = DAF or QCD). Same spot as the bundle rule, for the same reason.
    if m is not None and m.gated_by_any_flag:
        states = [_read_switch(c, f) for f in m.gated_by_any_flag]
        # With no flag stored in `c` (no plan parsed) fall through to the
        # ordinary toggle read below, which defaults an absent key to on.
        # A flag that is absent while a sibling is stored reads off, exactly
        # as plan_flag_enabled() always read an absent config key.
        if any(s is not None for s in states):
            return any(bool(s) for s in states)
    stored = _read_switch(c, key)
    if stored is not None:
        return stored
    return m.default_on if m is not None else True


# ── WP1.2 / WP4.5: the switch's storage, read and written in exactly one place each ──
#
# A switch lives in a plan row (``feature_row_key``): a module toggle in ``Optional Functions``,
# a plan flag in its ``gate_ref`` row. The engine reads them off the in-memory config ``c`` that
# ``parse_client`` builds from those rows (``c['opt'][key]`` for a toggle, ``c[gate_config_key]``
# for a flag). ``c`` may also BE an open ``PlanStore`` (anything with ``find_rows`` / ``rows``
# and ``set_value``): then the switch is read from and written to the plan rows themselves
# (WP4.5). Only ``_read_switch`` and ``_write_switch`` know either shape. Everything above
# them -- env overrides, bundles, prerequisite auto-selection, defaults -- is resolution,
# not storage.

def _is_plan_store(c) -> bool:
    """True for an open ``PlanStore``-like object (the rows themselves, not a parsed config)."""
    return not isinstance(c, dict) and hasattr(c, "find_rows") and hasattr(c, "set_value")


def _truthy(text) -> bool:
    """The plan's boolean cell rule (``data_io._b``): TRUE, YES and 1 read as on."""
    return str(text).strip().upper() in ("TRUE", "YES", "1")


def _catalog_entry(key) -> Optional[OutputModule]:
    """``CATALOG[key]``, tolerating case/whitespace; None for unknown keys."""
    return CATALOG.get(key) or CATALOG.get(str(key).strip().lower())


def _read_switch(c, key) -> Optional[bool]:
    """The stored value of ``key``'s own switch, or None when nothing is stored.

    No defaults, no env tier, no bundles: a raw read of the storage only.
    A key the catalog does not know is read as a module toggle, which is how
    :func:`module_enabled` has always treated one. ``c`` is the parsed config or an open
    ``PlanStore`` (the row named by :func:`feature_row_key`; the last row of a repeated key
    wins, as in ``PlanStore.sectioned_data``).
    """
    m = _catalog_entry(key)
    if _is_plan_store(c):
        if m is not None and m.gate_kind == GATE_PLAN_FLAG:
            rows = c.find_rows(*m.gate_ref)
            return _truthy(rows[-1]["value"]) if rows else None
        k = str(key).strip().lower()
        stored: Optional[bool] = None
        for row in c.rows(MODULE_TOGGLE_SECTION):
            if not row["subsection"].strip() and row["label"].strip().lower() == k:
                stored = _truthy(row["value"])
        return stored
    cfg = c or {}
    if m is not None and m.gate_kind == GATE_PLAN_FLAG:
        name = m.gate_config_key
        return bool(cfg[name]) if name in cfg else None
    opt = cfg.get('opt') or {}
    if key in opt:
        return bool(opt[key])
    k = str(key).strip().lower()
    for kk, vv in opt.items():
        if str(kk).strip().lower() == k:
            return bool(vv)
    return None


def _write_switch(c, m: OutputModule, on: bool) -> None:
    """Store ``on`` as ``m``'s own switch.

    The single write path behind :func:`set_feature`. For an open ``PlanStore`` it sets the
    row named by :func:`feature_row_key` (``TRUE`` / ``FALSE``) in one transaction of its own
    (a savepoint inside the caller's); for a parsed config it sets the in-memory value and
    touches no file -- persisting the plan is then the caller's business.
    """
    if _is_plan_store(c):
        with c.transaction():
            c.set_value(*feature_row_key(m.key), SWITCH_ON if on else SWITCH_OFF)
        return
    if m.gate_kind == GATE_PLAN_FLAG:
        c[m.gate_config_key] = bool(on)
        return
    opt = c.setdefault('opt', {})
    if not isinstance(opt, dict):
        opt = {}
        c['opt'] = opt
    opt[m.key] = bool(on)


def effective_enabled_modules(c):
    """Optional module keys that should be treated as ON, after Phase-2
    prerequisite auto-selection.

    The set is: every *directly* enabled optional module (per :func:`_base_enabled`)
    PLUS the transitive prerequisite *outputs* each one needs — restricted to
    keys the build-time gate actually knows (:data:`OPTIONAL_MODULE_SHEETS`).

    Rationale: a user who enables a dependent output (e.g. ``life_insurance_need``)
    but forgets its prerequisite (``survivor_stress_test``) would otherwise get a
    broken/empty sheet. Auto-selecting the prerequisite closes that gap.

    Only optional prerequisites need action here — core prerequisites
    (``net_worth``, ``cash_flow``, ``asset_allocation``, …) carry no toggle and
    are always on. A prerequisite that is itself optional gets force-enabled,
    UNLESS it is explicitly named in RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES,
    which always wins (see :func:`module_enabled` precedence).
    """
    enabled = {k for k in PREREQ_SWITCH_KEYS if _base_enabled(c, k)}
    auto = set()
    for key in enabled:
        if key not in CATALOG:
            continue
        for dep in prerequisite_outputs(key):
            # Only auto-enable keys the gate knows and that aren't explicitly
            # force-disabled. Core prerequisites aren't in OPTIONAL_MODULE_SHEETS
            # and need no action (they're always on).
            if dep in PREREQ_SWITCH_KEYS and not _force_disabled(dep):
                auto.add(dep)
    return enabled | auto


def module_status(c):
    """Per-module gating status for the Plan Features settings UI.

    Returns ``{key: {"enabled": bool, "auto_enabled": bool, "required_by": [str, ...]}}``
    for every key in :data:`OPTIONAL_MODULE_SHEETS`. This is UI-facing: a settings
    page can show a toggle that reads OFF in ``client_optional_functions.csv`` but
    is still building because Phase-2 prerequisite auto-selection (see
    :func:`effective_enabled_modules`) pulled it in as a dependency of some other
    directly-enabled module — this function is how the UI explains "why is this on
    when I turned it off?" instead of leaving that invisible.

      * ``enabled`` — the final build-time state (delegates to :func:`feature_enabled`,
        so precedence/env-override logic lives in exactly one place).
      * ``auto_enabled`` — True only when the module is on *solely* because it's a
        prerequisite of something else, i.e. its own toggle is not directly on.
      * ``required_by`` — the directly-enabled optional module key(s) whose
        prerequisite chain (per :func:`prerequisite_outputs`) includes this key.
        Empty when nothing depends on it.
      * ``forced`` / ``forced_by`` — #330 Q7's read-only disclosure. Non-None
        when a ``RETIREMENT_SYSTEM_FORCE_*`` env override, not the saved
        toggle, is what decided ``enabled``; ``forced_by`` names the variable.
        See :func:`force_override`.
    """
    eff = effective_enabled_modules(c)
    direct = {k for k in PREREQ_SWITCH_KEYS if _base_enabled(c, k)}

    # Reverse lookup: for each directly-enabled module, find which of its
    # prerequisite outputs is `key`.
    required_by_map: dict = {k: [] for k in PREREQ_SWITCH_KEYS}
    for enabled_key in direct:
        try:
            deps = prerequisite_outputs(enabled_key)
        except Exception:
            continue
        for dep in deps:
            if dep in required_by_map:
                required_by_map[dep].append(enabled_key)

    status = {}
    for key in PREREQ_SWITCH_KEYS:
        auto = (key in eff) and (key not in direct)
        # #330 Q7. Read-only disclosure, never a new precedence rule: the
        # override already decided `enabled` above, via the same helper the
        # build uses. This only says so out loud.
        forced = force_override(key)
        status[key] = {
            "enabled": feature_enabled(c, key),
            "auto_enabled": bool(auto),
            "required_by": required_by_map.get(key, []),
            "forced": forced[0] if forced else None,
            "forced_by": forced[1] if forced else None,
        }
    return status


def module_enabled(c, key):
    """True unless the optional-module toggle ``key`` is disabled AND unneeded.

    Reads the ``_b``-normalized booleans loaded into ``c['opt']`` from
    client_optional_functions.csv.  Absent keys default to enabled so always-on
    core sheets are never dropped.

    Env overrides make module gating deterministic for tests (a module named in
    FORCE_DISABLE always wins, so an explicit "off" beats any force-on):
      * RETIREMENT_SYSTEM_FORCE_DISABLE_MODULES="a,b,c" forces the listed module
        keys off regardless of the saved toggles (used by the gating test).
      * RETIREMENT_SYSTEM_FORCE_ENABLE_MODULES="a,b,c" forces the listed module
        keys on. The canonical structural-test fixture lists the classic
        sheet-owning modules here so its "all sheets present" assertions stay
        stable regardless of saved toggles, without force-enabling newer
        default-off modules whose sheets those tests don't expect.
      * RETIREMENT_SYSTEM_FORCE_ALL_MODULES=1 forces every module on.

    Phase-2 prerequisite auto-selection: a disabled optional module that is a
    prerequisite output of an *enabled* optional module is treated as enabled
    anyway, so its dependent module isn't left with a broken/empty sheet (e.g.
    enabling ``life_insurance_need`` pulls in ``survivor_stress_test``).

    Precedence (highest first):
      1. FORCE_DISABLE on the directly-named ``key`` — always off, even if some
         enabled module lists it as a prerequisite.
      2. Directly enabled (FORCE_ENABLE / FORCE_ALL / saved toggle / default-on).
      3. Auto-selected as a prerequisite of an enabled optional module.
      4. Otherwise off.

    WP1.2: a thin wrapper over :func:`feature_enabled`, which owns this ladder.
    """
    return feature_enabled(c, key)


def feature_enabled(c, key) -> bool:
    """Is feature ``key`` on? The single resolution of every feature switch.

    Replaces the three read paths that grew up separately -- the module toggle
    row (``c['opt']``), the plan flag (``c[gate_config_key]``) and the
    ``gated_by`` / ``gated_by_any_flag`` bundles -- with one entry point.
    :func:`module_enabled` and :func:`plan_flag_enabled` now delegate here.

    Resolution, by the feature's ``gate_kind``:

    * **Plan flag** -- the stored flag, or ``default_on`` (False) when ``c``
      holds none. The ``RETIREMENT_SYSTEM_FORCE_*`` env tier does not apply to
      plan flags, and never has; nor does prerequisite auto-selection (no
      plan flag owns a sheet or appears in ``requires_outputs``).
    * **Module toggle** (and any key the catalog does not know) -- the ladder
      documented on :func:`module_enabled`, unchanged:
        1. FORCE_DISABLE naming ``key`` -- off, whatever else is true;
        2. directly on (FORCE_ENABLE / FORCE_ALL / the bundle rule /
           the stored toggle / ``default_on`` when absent) -- on;
        3. auto-selected as a prerequisite of an enabled module -- on;
        4. otherwise off.
    """
    m = _catalog_entry(key)
    if m is not None and m.gate_kind == GATE_PLAN_FLAG:
        stored = _read_switch(c, key)
        return m.default_on if stored is None else stored
    # (1) A directly-named FORCE_DISABLE always wins, even over auto-selection.
    if _force_disabled(key):
        return False
    # (2) Direct enablement (env force-on, saved toggle, or default-on).
    if _base_enabled(c, key):
        return True
    # (3) Prerequisite auto-selection: force-enable a disabled optional module
    # that an enabled optional module depends on.
    eff = effective_enabled_modules(c)
    if key in eff:
        return True
    k = str(key).strip().lower()
    if any(str(e).strip().lower() == k for e in eff):
        return True
    # (4) Explicitly disabled and needed by nothing enabled.
    return False


def set_feature(c, key: str, on: bool) -> None:
    """Switch feature ``key`` on or off.

    The write-side twin of :func:`feature_enabled`: it stores the switch in the same place
    that accessor reads it from, through the one private writer, ``_write_switch``:

    * ``c`` an open ``PlanStore`` (WP4.5, the product path: the plan tier / Plan Features
      endpoints pass the store of their edit transaction): the plan row
      ``feature_row_key(key)`` is set to ``TRUE`` / ``FALSE`` (a plan flag writes its own
      ``gate_ref`` row), in one transaction;
    * ``c`` the parsed config dict: ``c['opt']`` for a module toggle, ``c[gate_config_key]``
      for a plan flag, in memory only (what the engine and the tests use).

    It sets the *stored* switch only. Reading back can still differ when a
    higher tier decides: a ``RETIREMENT_SYSTEM_FORCE_*`` override, or
    prerequisite auto-selection keeping an off module on because an enabled
    module needs it (see :func:`module_status`'s ``auto_enabled``).

    Raises ``KeyError`` for an unknown key and ``ValueError`` for a feature
    with no switch of its own: an always-on core module, a ``gated_by`` bundle
    member (its switch is the parent's) or a ``gated_by_any_flag`` module (it
    follows its flags). Writing a row nothing reads would only make the
    stored state lie.
    """
    _write_switch(c, _own_switch_entry(key), on)


def _own_switch_entry(key) -> OutputModule:
    """The catalog entry of a feature that has a switch of its own (see :func:`set_feature`)."""
    m = _catalog_entry(key)
    if m is None:
        raise KeyError(key)
    if m.gated_by:
        raise ValueError(f"{key} has no switch of its own; it follows {m.gated_by!r}")
    if m.gated_by_any_flag:
        raise ValueError(f"{key} has no switch of its own; it is on when any of "
                         f"{list(m.gated_by_any_flag)} is on")
    if m.gate_kind == GATE_MODULE_TOGGLE and not m.optional:
        raise ValueError(f"{key} is an always-on core module; it has no switch")
    return m


# ── WP4.1: the switch and the tier as ordinary plan_rows settings ───────────
#
# Where each stored switch lives in ``plan_rows`` (documentation/DESIGN.md
# Part A section 4.6). They are the rows the plan CSV set already carried, so the
# importer and conversion step C3 need no backfill. ``_read_switch`` / ``_write_switch``
# read and write these keys when handed a ``PlanStore`` (WP4.5).
MODULE_TOGGLE_SECTION = "Optional Functions"   # subsection "", label = feature key
SWITCH_ON, SWITCH_OFF = "TRUE", "FALSE"        # written values; reads accept TRUE/YES/1
# The plan's tier (one of TIERS). No row = no tier chosen yet, read as EXPERT: every
# field shown and every switch as stored, i.e. today's behaviour. WP5.1 writes it;
# "customized" is derived (stored switches differ from the tier's preset), never stored.
PLAN_TIER_ROW = ("Plan Settings", "Profile", "plan_tier")
DEFAULT_PLAN_TIER = EXPERT


def feature_row_key(key) -> Tuple[str, str, str]:
    """The ``(section, subsection, label)`` plan row holding ``key``'s own switch.

    A module toggle lives in ``("Optional Functions", "", key)`` (a missing row reads as
    ``default_on``, which is how the rowless WP1.3 features get a row only once flipped);
    a plan flag lives in its ``gate_ref`` row (e.g. ``("HELOC", "Setup", "heloc_enabled")``).
    Raises like :func:`set_feature` for a feature with no switch of its own.
    """
    m = _own_switch_entry(key)
    if m.gate_kind == GATE_PLAN_FLAG:
        return tuple(m.gate_ref)
    return (MODULE_TOGGLE_SECTION, "", m.key)


# ── WP5.1: tier presets and the plan profile (design 2026-10-04 §2-§4, P4) ──
#
# A tier is a starting set of switches: the switchable features whose catalog ``tier`` is
# at or below it (cumulative, so each preset holds the previous one). The plan stores the
# chosen tier in ``PLAN_TIER_ROW`` and each switch in its own row, exactly as before; picking
# a tier (:func:`apply_tier`) writes both, and every switch stays individually overridable
# through :func:`set_feature`. "Customized" is derived -- the stored switches differ from
# the tier's preset -- and never stored. A plan with no tier row reads as EXPERT and nothing
# is written until the user picks a tier, so an existing plan's switches (and numbers) do not
# move.
TIER_LABELS = {SIMPLE: "Simple", STANDARD: "Standard", ADVANCED: "Advanced", EXPERT: "Expert"}
# One plain-language line per tier for the picker (the §4 table, in a reader's words).
TIER_DESCRIPTIONS = {
    SIMPLE: "The essentials: income, spending, savings, Roth conversions, Monte Carlo odds and lifetime taxes.",
    STANDARD: "Adds estate, insurance, cash reserves, Social Security timing, survivor stress, 529s and hybrid LTC.",
    ADVANCED: "Adds giving, withdrawal order, harvesting, housing moves, scenarios, actual spending and HELOC.",
    EXPERT: "Everything, including equity compensation, business succession, special needs, divorce and the workbench.",
}
PLAN_TIER_UNITS = "choice"


def switchable_keys() -> List[str]:
    """Keys of every feature with a switch of its own, in catalog order.

    An optional module toggle or a plan flag; never an always-on core module, a ``gated_by``
    bundle member (its switch is the parent's) or a ``gated_by_any_flag`` module (it follows
    its flags) -- the same rule :func:`set_feature` enforces.
    """
    return [m.key for m in _OUTPUTS
            if not m.gated_by and not m.gated_by_any_flag
            and (m.optional or m.gate_kind == GATE_PLAN_FLAG)]


def _check_tier(tier) -> str:
    t = str(tier or "").strip().lower()
    if t not in TIER_RANK:
        raise ValueError(f"unknown tier {tier!r}; expected one of {list(TIERS)}")
    return t


def tier_preset(tier) -> FrozenSet[str]:
    """The switchable features ``tier`` turns on: every own-switch key whose catalog tier
    ranks at or below it. Cumulative by construction (each preset contains the previous one).
    Raises ``ValueError`` for an unknown tier."""
    rank = TIER_RANK[_check_tier(tier)]
    return frozenset(k for k in switchable_keys() if TIER_RANK[CATALOG[k].tier] <= rank)


def _stored_tier(c) -> Optional[str]:
    """The tier the plan stores, or None (no row, or a value that is not a tier).

    ``c`` is an open ``PlanStore`` (the row itself) or a dict: the sectioned plan data
    (``{section: {subsection: {label: value}}}``) or a config carrying ``plan_tier``.
    """
    section, subsection, label = PLAN_TIER_ROW
    if _is_plan_store(c):
        rows = c.find_rows(section, subsection, label)
        raw = rows[-1]["value"] if rows else None
    else:
        cfg = c or {}
        raw = cfg.get("plan_tier")
        if raw is None:
            sub = (cfg.get(section) or {}).get(subsection) if isinstance(cfg.get(section), dict) else None
            raw = sub.get(label) if isinstance(sub, dict) else None
    t = str(raw or "").strip().lower()
    return t if t in TIER_RANK else None


def plan_tier(c) -> str:
    """The plan's tier: its ``PLAN_TIER_ROW`` value, or ``DEFAULT_PLAN_TIER`` (EXPERT, today's
    behaviour) when it holds none or a value that is not a tier."""
    return _stored_tier(c) or DEFAULT_PLAN_TIER


def stored_switch(c, key) -> bool:
    """Feature ``key``'s own switch as the plan stores it, or its ``default_on`` when nothing is
    stored: what the user (or a preset) set, before the env tier and prerequisite
    auto-selection. This is what a tier preset is compared with."""
    stored = _read_switch(c, key)
    return _own_switch_entry(key).default_on if stored is None else stored


def tier_changes(c, tier) -> Dict[str, List[str]]:
    """What picking ``tier`` would change in the stored switches of ``c``:
    ``{"turn_on": [...], "turn_off": [...]}``, each in catalog order."""
    preset = tier_preset(tier)
    on: List[str] = []
    off: List[str] = []
    for key in switchable_keys():
        want, have = key in preset, stored_switch(c, key)
        if want and not have:
            on.append(key)
        elif have and not want:
            off.append(key)
    return {"turn_on": on, "turn_off": off}


def plan_profile(c) -> Dict[str, object]:
    """The plan's profile for Plan Features: its tier and whether the switches still match it.

    ``{"tier", "tier_stored", "customized", "label", "differing"}`` -- ``tier_stored`` is False
    when no tier was picked yet (read as EXPERT); ``differing`` lists the own-switch keys whose
    stored state differs from the tier's preset (catalog order); ``label`` is
    ``"Advanced"`` or ``"Advanced (customized)"``. The product reads it from an open
    ``PlanStore``; a parsed config works too (switches from ``c``), but ``parse_client`` does
    not carry the tier row (the engine ignores it), so there the tier reads as
    :func:`plan_tier` finds it -- EXPERT unless ``c`` holds ``plan_tier``.
    """
    tier = plan_tier(c)
    preset = tier_preset(tier)
    differing = [k for k in switchable_keys() if stored_switch(c, k) != (k in preset)]
    customized = bool(differing)
    return {
        "tier": tier,
        "tier_stored": _stored_tier(c) is not None,
        "customized": customized,
        "label": TIER_LABELS[tier] + (" (customized)" if customized else ""),
        "differing": differing,
    }


def apply_tier(store, tier) -> Dict[str, List[str]]:
    """Pick ``tier`` for the open plan ``store``: write ``PLAN_TIER_ROW`` and set every switch
    that differs from the preset through :func:`set_feature`, in one transaction (a savepoint
    inside the caller's edit). A switch already at its preset state is left as stored, so the
    result reads exactly as the preset either way. Returns :func:`tier_changes` as applied.
    Raises ``ValueError`` for an unknown tier, ``TypeError`` when ``store`` is not a plan store.
    """
    tier = _check_tier(tier)
    if not _is_plan_store(store):
        raise TypeError("apply_tier() writes plan rows; pass an open PlanStore")
    changes = tier_changes(store, tier)
    with store.transaction():
        store.set_value(*PLAN_TIER_ROW, tier, units=PLAN_TIER_UNITS)
        for key in changes["turn_on"]:
            set_feature(store, key, True)
        for key in changes["turn_off"]:
            set_feature(store, key, False)
    return changes


def resolve_selection(selected: List[str]) -> Dict[str, object]:
    """Expand a user selection of outputs into everything needed to run them.

    Returns a dict with:

    * ``outputs`` — the selected keys plus every transitive prerequisite output
      (the auto-selection the UI should apply), demand-ordered.
    * ``input_modules`` — the set of input-module ids those outputs require.
    * ``input_elements`` — {input_module_id: sorted list of specific elements}
      aggregated across the resolved outputs, so the UI can reveal exactly the
      input fields that matter.

    Raises KeyError if any selected key is unknown.
    """
    resolved: List[str] = []
    for key in selected:
        if key not in CATALOG:
            raise KeyError(key)
        for k in (*prerequisite_outputs(key), key):
            if k not in resolved:
                resolved.append(k)

    input_modules: set = set()
    input_elements: Dict[str, set] = {}
    for k in resolved:
        for module_id, elements in CATALOG[k].requires_inputs:
            input_modules.add(module_id)
            if elements:
                input_elements.setdefault(module_id, set()).update(elements)

    resolved.sort(key=lambda k: (DEMAND_RANK[CATALOG[k].demand], CATALOG[k].name))
    return {
        "outputs": resolved,
        "input_modules": sorted(input_modules),
        "input_elements": {m: sorted(v) for m, v in input_elements.items()},
    }


def validate() -> None:
    """Assert the catalog is internally consistent. Called at import time.

    Guards: valid kinds/demands, resolvable & acyclic prerequisites, known input
    ids, unique legacy sheet names, comparison-mode only on Optimization, and
    (#330 §3.4) well-formed soft dependencies / engine-participation flags.
    """
    # (0) #332 §1.2: KIND_ANSWER_TYPE must cover every kind in KINDS, or a
    # new kind added to KINDS without a matching answer-type mapping would
    # not fail here -- it would instead throw a bare KeyError deep inside
    # _module_taxonomy()'s `KIND_ANSWER_TYPE[m.kind]` lookup, surfacing as a
    # 500 on /api/config/rows rather than at import time.
    assert set(KIND_ANSWER_TYPE) == set(KINDS), (
        f"KIND_ANSWER_TYPE {sorted(KIND_ANSWER_TYPE)} does not match KINDS "
        f"{sorted(KINDS)} -- every kind needs an answer_type mapping.")
    for key, m in CATALOG.items():
        assert m.key == key, f"catalog key mismatch: {key} != {m.key}"
        assert m.kind in KINDS, f"{key}: bad kind {m.kind!r}"
        assert m.demand in DEMAND_BANDS, f"{key}: bad demand {m.demand!r}"
        assert m.mode in (None, MODE_COMPARISON), f"{key}: bad mode {m.mode!r}"
        if m.mode == MODE_COMPARISON:
            assert m.kind == COMPARISON, f"{key}: comparison mode requires comparison kind"
        for dep in m.requires_outputs:
            assert dep in CATALOG, f"{key}: requires unknown output {dep!r}"
            assert dep != key, f"{key}: requires itself"
        for module_id, _elements in m.requires_inputs:
            assert module_id in INPUT_MODULES, f"{key}: requires unknown input {module_id!r}"
        # (4a) Both axes declared, always. `domain` carries a default only so
        # it can be passed by keyword; omitting it is an error, not a shrug.
        assert m.domain in DOMAINS, (
            f"{key}: domain is {m.domain!r}; every module must declare one of "
            f"{DOMAINS}. kind and domain are independent axes (#330 §4.1) -- "
            f"neither may be derived from the other.")
        # (4b) #330 §3.4. A soft dependency must name a real module, must not
        # name itself, and must not duplicate a hard prerequisite: anything in
        # `requires_outputs` is auto-enabled by effective_enabled_modules(), so
        # it can never be observed off, and a "shows less without it" note for
        # it would be unreachable text. Declaring both is a modelling error,
        # not a belt-and-braces.
        for dep, loses in m.degrades_without:
            assert dep in CATALOG, f"{key}: degrades_without unknown module {dep!r}"
            assert dep != key, f"{key}: degrades_without itself"
            # The phrase is half the field's value -- it is what makes the
            # reverse warning say something instead of just naming modules.
            assert loses and loses.strip(), (
                f"{key}: degrades_without {dep!r} with no description of what "
                f"is lost; the warning on {dep}'s switch has nothing to say.")
            assert dep not in m.requires_outputs, (
                f"{key}: {dep!r} is declared as both a hard prerequisite and a "
                f"soft dependency. requires_outputs auto-enables it, so it can "
                f"never be off -- pick one.")
            # A core module has no toggle, so it is never off and nothing can
            # degrade without it. A plan flag (GATE_PLAN_FLAG) also has a
            # real switch -- a plan-data row, not a client_optional_functions
            # .csv toggle -- so it is an equally valid target even though
            # `optional` is (and must be, per the guard below) False for it.
            assert CATALOG[dep].optional or CATALOG[dep].gate_kind == GATE_PLAN_FLAG, (
                f"{key}: degrades_without {dep!r}, which is a core always-on "
                f"module -- there is no switch for the warning to attach to.")
        # (4d) #330 §5.3 (W6). A gate declaration must be complete and must
        # match its kind: a plan flag names the row that switches it and how
        # that row reads on screen; a module toggle names nothing, because the
        # key is the toggle. A half-declared gate is worse than none -- the
        # frontend would look the step up, find an entry, and evaluate an
        # undefined reference.
        assert m.gate_kind in GATE_KINDS, (
            f"{key}: bad gate_kind {m.gate_kind!r}; expected one of {GATE_KINDS}")
        if m.gate_kind == GATE_PLAN_FLAG:
            assert not m.optional, (
                f"{key}: gate_kind={GATE_PLAN_FLAG!r} with optional=True. The two "
                f"mechanisms are alternatives, not layers -- a feature gated by "
                f"both is the DAF double-gate #330 Q2 exists to end.")
            assert m.gate_ref and len(m.gate_ref) == 3 and all(m.gate_ref), (
                f"{key}: gate_kind={GATE_PLAN_FLAG!r} needs a complete "
                f"(section, subsection, label) gate_ref; got {m.gate_ref!r}")
            assert m.gate_enable_label, (
                f"{key}: gate_kind={GATE_PLAN_FLAG!r} needs gate_enable_label -- "
                f"the flag row's display name, which its CSV label "
                f"({m.gate_ref[2]!r}) does not give. Without it the enable-note "
                f"has no click-path to name.")
            assert not m.sheet, (
                f"{key}: a plan flag owns no workbook sheet, but names "
                f"{m.sheet!r}; the catalog-to-registry join expects a module "
                f"behind every sheet and a toggle behind every module.")
        else:
            assert m.gate_ref is None and m.gate_enable_label is None, (
                f"{key}: gate_ref/gate_enable_label are plan-flag fields, but "
                f"gate_kind is {m.gate_kind!r}; the module key is the toggle.")
        # `gate_config_key` is meaningful only alongside gate_ref/
        # gate_enable_label -- it names the same plan flag's runtime key, so
        # it inherits their gate_kind requirement rather than getting a
        # third copy of it.
        if m.gate_config_key is not None:
            assert m.gate_kind == GATE_PLAN_FLAG, (
                f"{key}: gate_config_key is a plan-flag field, but gate_kind "
                f"is {m.gate_kind!r}.")
        # (4e) #330 §3.3 (W8b). A bundle must be well-formed before anything
        # resolves through it: `_base_enabled` follows `gated_by` exactly one
        # hop and treats the answer as final, so a dangling, self-referential
        # or chained parent would silently mis-gate rather than fail.
        if m.gated_by is not None:
            assert m.gated_by != key, f"{key}: gated_by itself"
            assert m.gated_by in CATALOG, (
                f"{key}: gated_by {m.gated_by!r}, which is not a catalogued "
                f"module -- _base_enabled would resolve it to the default-on "
                f"branch and the bundle would read as permanently ON.")
            parent = CATALOG[m.gated_by]
            assert m.optional, (
                f"{key}: gated_by {m.gated_by!r} but optional=False. A bundled "
                f"module IS switched -- by its parent's row -- so calling it "
                f"core would put it in core_keys(), which means always-on.")
            assert parent.optional, (
                f"{key}: gated_by {m.gated_by!r}, which is not optional. The "
                f"parent's toggle is this module's switch; a core parent has "
                f"no toggle to be one.")
            assert parent.gate_kind == GATE_MODULE_TOGGLE, (
                f"{key}: gated_by {m.gated_by!r}, whose gate_kind is "
                f"{parent.gate_kind!r}. A bundle parent's switch must be a "
                f"client_optional_functions.csv row, because that is what the "
                f"member inherits.")
            assert parent.gated_by is None, (
                f"{key}: gated_by {m.gated_by!r}, which is itself gated_by "
                f"{parent.gated_by!r}. Bundles are one level deep -- "
                f"_base_enabled resolves a single hop, so a chain would stop "
                f"at the middle module's own (never-set) toggle.")
        # (4f) gated_by_any_flag: every named gate must be a catalogued plan
        # flag with a runtime key, and the member must be switchable (it is
        # in OPTIONAL_MODULE_SHEETS) without also being a bundle member.
        if m.gated_by_any_flag:
            assert m.optional and m.gated_by is None, (
                f"{key}: gated_by_any_flag needs optional=True and no gated_by")
            for flag in m.gated_by_any_flag:
                assert flag in CATALOG and CATALOG[flag].gate_kind == GATE_PLAN_FLAG, (
                    f"{key}: gated_by_any_flag names {flag!r}, which is not a "
                    f"catalogued plan flag")
                assert CATALOG[flag].gate_config_key, (
                    f"{key}: gated_by_any_flag names {flag!r}, which declares "
                    f"no gate_config_key for plan_flag_enabled() to read")
        # (4g) WP1.2 profile metadata. A tier outside TIERS would drop the
        # feature from every preset; a nav_group outside DOMAINS would list it
        # under a heading the nav does not have.
        assert m.tier in TIERS, f"{key}: bad tier {m.tier!r}; expected one of {TIERS}"
        assert m.nav_group in DOMAINS, (
            f"{key}: nav_group {m.nav_group!r} is not one of {DOMAINS}")
        assert isinstance(m.default_on, bool), (
            f"{key}: default_on must be a bool, got {m.default_on!r}")
        # Convention (read side relies on it): module toggles default on when
        # no row is stored, plan flags default off. A rowless toggle
        # (csv_row=False) may default off instead: the frontend reads its
        # default from rowless_defaults(), not from the absent-row rule
        # (WP12.2: rental_property_income, design 2026-10-05 §5).
        if not m.csv_row:
            assert m.optional and m.gate_kind == GATE_MODULE_TOGGLE, (
                f"{key}: csv_row=False needs an optional module toggle")
        else:
            assert m.default_on == (m.gate_kind == GATE_MODULE_TOGGLE), (
                f"{key}: default_on={m.default_on} disagrees with gate_kind={m.gate_kind}")
        # feature_enabled() reads every plan flag through gate_config_key.
        if m.gate_kind == GATE_PLAN_FLAG:
            assert m.gate_config_key, (
                f"{key}: a plan flag needs gate_config_key -- feature_enabled() "
                f"has no other way to find its stored value")
        # A tier preset that enables this module must not need a switchable
        # prerequisite from a higher tier: auto-selection would quietly turn
        # on a feature the tier does not include.
        for dep in m.requires_outputs:
            d = CATALOG.get(dep)
            if d is not None and d.optional:
                assert TIER_RANK[d.tier] <= TIER_RANK[m.tier], (
                    f"{key} (tier {m.tier!r}) requires {dep!r} from the higher "
                    f"tier {d.tier!r}")
        # (4c) engine_participation describes what a *toggle* does to the
        # projection. A core module has no toggle.
        if m.engine_participation:
            assert m.optional, (
                f"{key}: engine_participation=True on a core always-on module; "
                f"the flag describes a toggle's effect on the projection and "
                f"there is no toggle here.")

    # No prerequisite cycles (prerequisite_outputs terminates & excludes self).
    for key in CATALOG:
        deps = prerequisite_outputs(key)
        assert key not in deps, f"{key}: participates in a prerequisite cycle"

    # Legacy sheet names are the stable identity — they must be unique.
    sheets: Dict[str, str] = {}
    for key, m in CATALOG.items():
        if m.sheet is None:
            continue
        assert m.sheet not in sheets, (
            f"duplicate legacy sheet {m.sheet!r} on {key} and {sheets[m.sheet]}")
        # (2) Every catalogued sheet is a registry key. A module naming a sheet
        # the registry has never heard of joins to nothing, and every consumer
        # that walks the join -- gating, sectioning, the switch nav -- silently
        # skips it instead of failing.
        assert m.sheet in SHEET_REGISTRY, (
            f"{key}: sheet {m.sheet!r} is not a SHEET_REGISTRY key, so the "
            f"catalog-to-registry join drops this module silently")
        sheets[m.sheet] = key

    # (3) ...and the reverse: every sheet that reaches the visible nav has a
    # module behind it. A sheet with a `display` and no catalog record cannot
    # be classified, gated, or placed by kind -- which is exactly how HSA
    # Drawdown, Tax Capacity and Current vs Proposed went unrecorded.
    for _name, _spec_ in SHEET_REGISTRY.items():
        if _spec_.display is None:
            continue
        assert _name in sheets, (
            f"sheet {_name!r} appears in the workbook nav but no CATALOG "
            f"module declares it; it cannot be classified or gated")

    # #329 P2 (W2): slugs are the letter-independent stable identity every
    # cross-reference resolves through (FINAL_SHEET_RENAMES[slug]); a blank or
    # colliding slug would silently make that lookup ambiguous or fail.
    _slugs: Dict[str, str] = {}
    for _name, _spec_ in SHEET_REGISTRY.items():
        assert _spec_.slug, f"sheet {_name!r} has no slug"
        assert _spec_.slug not in _slugs, (
            f"duplicate slug {_spec_.slug!r} on {_name!r} and {_slugs[_spec_.slug]!r}")
        _slugs[_spec_.slug] = _name

    # (1) The classification invariant (#329 §3.1). A sheet's letter group is
    # implied by its module's kind, and its section must agree with its letter
    # group. Catches the `2I` and `3D`-`3F` contradictions and every future
    # recurrence, at import time, before anything can be built from them.
    for _name, _spec_ in SHEET_REGISTRY.items():
        if _spec_.letter_prefix is None:
            continue  # hidden/helper sheets are deliberately outside the nav
        _kind = CATALOG[sheets[_name]].kind
        _want = KIND_LETTER_PREFIX[_kind]
        assert _spec_.letter_prefix == _want, (
            f"sheet {_name!r} is kind {_kind!r}, which belongs to letter group "
            f"{_want!r}, but is lettered {_spec_.letter_prefix!r}")
        assert str(_spec_.section) == str(_spec_.letter_prefix), (
            f"sheet {_name!r} sits in section {_spec_.section!r} but is "
            f"lettered {_spec_.letter_prefix!r}; the tab strip and the section "
            f"summary would disagree about where it lives")

    # §7.4: dashboard_step/csv_sections only make sense on a toggleable
    # module, and each step/section must be owned by exactly one module —
    # otherwise step_gate_map()/section_gate_map() would silently drop one.
    steps: Dict[str, str] = {}
    sections: Dict[str, str] = {}
    for key, m in CATALOG.items():
        if m.dashboard_step or m.csv_sections:
            # W6 widened this from `optional` to "has a gate of some kind": a
            # plan flag gates a step exactly as a toggle does, it just reads
            # the switch from plan data. What is still an error is gating a
            # step from a module that has no switch at all.
            assert m.optional or m.gate_kind == GATE_PLAN_FLAG, (
                f"{key}: dashboard_step/csv_sections require a switch -- either "
                f"optional=True or gate_kind={GATE_PLAN_FLAG!r}")
        if m.dashboard_step:
            # Uniqueness spans BOTH gate maps: step_gate_map() and
            # flag_gate_map() are read by one frontend lookup chain, so a step
            # claimed twice would resolve to whichever map is consulted first.
            assert m.dashboard_step not in steps, (
                f"dashboard_step {m.dashboard_step!r} claimed by both {key} and {steps[m.dashboard_step]}")
            steps[m.dashboard_step] = key
        for section in m.csv_sections:
            assert section not in sections, (
                f"csv_section {section!r} claimed by both {key} and {sections[section]}")
            sections[section] = key


    # Item #330 auto-off: only a feature with a switch of its own can be switched off
    # by a write, and only one nothing else needs: a hard prerequisite would be turned
    # straight back on by prerequisite auto-selection, so the write would change nothing.
    needed = {d for m in CATALOG.values() for d in prerequisite_outputs(m.key)}
    for key in auto_off_keys():
        m = CATALOG[key]
        assert m.optional and m.gate_kind == GATE_MODULE_TOGGLE, (
            f"{key}: auto_off_without_data needs a module toggle")
        assert not m.gated_by and not m.gated_by_any_flag, (
            f"{key}: auto_off_without_data needs a switch of its own")
        assert key not in needed, (
            f"{key}: auto_off_without_data on a hard prerequisite of another module")
        assert m.csv_sections or key in _AUTO_OFF_DATASETS, (
            f"{key}: auto_off_without_data needs a data location (csv_sections or "
            f"_AUTO_OFF_DATASETS)")


# Auto-off features whose data is not plan rows: the store table that holds it, as
# ``feature_entry_counts.entered_rows`` counts it. Declared here so validate() can
# require a data location for every auto-off feature without importing the store.
_AUTO_OFF_DATASETS: Dict[str, str] = {
    "rental_property_income": "rental",          # store.rental (typed tables, WP12.4)
    "spending_tracker_ytd": "ytd_transactions",  # store.dataset("ytd_transactions")
}


def summary() -> str:
    """Human-readable one-line-per-kind census (handy for `python -c`)."""
    lines = []
    for kind in KINDS:
        mods = by_kind(kind)
        opt = sum(1 for m in mods if m.optional)
        lines.append(f"{kind:12s} {len(mods):2d} outputs ({opt} optional)  — {KIND_QUESTION[kind]}")
    return "\n".join(lines)


# Fail fast if the catalog is edited into an inconsistent state.
validate()

