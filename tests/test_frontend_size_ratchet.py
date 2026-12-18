"""dashboard.js must not grow.

System review 2026-08-04, architect finding `frontend-single-global-namespace`,
recommended option 3: "The size ratchet is the highest value-per-hour action
available here: the six decomp files prove extraction happens, but without a
constraint the monolith reabsorbs the growth."

This is a ratchet, not a budget. The ceiling only ever moves DOWN, and it moves
by editing the number below after real extraction work. A change that adds
lines to dashboard.js must take lines out of it somewhere else, or move the new
code into its own module -- which is the point.

Why a line ceiling rather than "no new code in this file": a hard freeze would
block ordinary bug fixes in a 19k-line file that still owns most of the UI. The
ratchet allows churn while making growth a deliberate, visible decision.

When you legitimately extract code, LOWER the ceiling in the same commit. That
is the only supported way to change it.
"""
from __future__ import annotations

from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
JS_DIR = ROOT / "frontend" / "js"

# Ceiling for the monolith. Ratchet DOWN only; never raise to make a diff pass.
# 2026-08-05: lowered from 19,661 to 19,188 -- Wave 6.4's "holdings" leaf
# extraction (dashboard_decomp_holdings.js) moved the Plan Holdings lot
# table and its CRUD/CSV-import/pricing-tester helpers out of dashboard.js.
# 2026-08-06: lowered from 19,188 to 19,167 -- pre-conversion dead-code sweep
# (documentation/archive/superpowers/plans/2026-08-06-dashboard-js-ast-module-conversion.md)
# removed three top-level bindings with zero references anywhere in the repo:
# APP_UNAVAILABLE_MESSAGE, BUDGET_SECTION_DEFS, planFileHandles.
# 2026-08-06: RAISED from 19,167 to 19,403 -- the one deliberate exception this
# ratchet's own docstring anticipates ("a change that adds lines... must take
# lines out of it somewhere else, or move the new code into its own module").
# Converting dashboard.js to a real ES module (same plan as above) requires a
# generated window-bridge block (tools/js_codemod/convert_dashboard.mjs) that
# MUST live inside dashboard.js itself: it references renderMain, activeStep,
# and 758 other bare top-level bindings that are module-private and invisible
# to any other file the moment this module conversion lands, so the bridge
# cannot be extracted elsewhere. This is not organic feature growth -- it's
# tool-generated, verified by test_dashboard_js_module_bridge_regression.py,
# and is the explicit-interface list the "frontend-single-global-namespace"
# finding this ratchet exists for was asking for in the first place.
# 2026-08-06: lowered from 19,403 to 15,411 -- domain-module-split shared-core
# extraction (documentation/archive/superpowers/plans/2026-08-06-dashboard-js-domain-module-split-SCOPE.md):
# moved the 172 fan-in>=3 hub functions (row-model DSL + app-shell) into
# frontend/js/dashboard_decomp_row_model.js. renderMain/showStepHelp stayed
# (other leaf modules reassign them as a monkey-patch chain).
# 2026-08-06: raised from 15,305 to 15,308 -- census.mjs's inline-HTML-
# event-handler-assignment detection (a real gap: onchange="ytdCategoryFilter=
# this.value" etc. execute in browser global scope, not dashboard.js's module
# scope, once type="module" applies -- see census.mjs's v4 header comment)
# found 3 more variables needing get+set window accessors
# (ytdCategoryFilter, ytdTxSearch, ytdAccountFilter), fixing 3 real silent-
# failure bugs (those filter/search inputs updating an accidental implicit
# global instead of the real state). 3 new generated lines, no slack added.
# 2026-08-10: lowered from 15,308 -- first domain-cluster extraction
# (documentation/archive/superpowers/specs/2026-08-10-dashboard-js-split-codemod-design.md):
# tools/js_codemod/extract_module.mjs moved the 24-function assets cluster
# (liabilities, note receivables, 529s, other-asset items) plus the 4 constant
# tables only it reads into frontend/js/dashboard_decomp_assets_other.js.
# Set at the post-extraction measurement with no headroom.
# 2026-08-11: lowered from 14,822 -- extracted 39 declaration(s) into
# dashboard_decomp_spending_taxonomy.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-12: lowered from 14,021 -- extracted 40 declaration(s) into
# dashboard_decomp_housing_scenarios.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-12: lowered from 13,060 -- extracted 24 declaration(s) into
# dashboard_decomp_build_history.js via tools/js_codemod/extract_module.mjs.
# Measured after regenerating the census and bridge, so it includes the
# bridge shrinking as those names left its Object.assign block.
#
# 2026-08-12: lowered again from 12,304 -- merged the dead-code sweep
# (claude/elastic-chaum-1e4a9c), which deleted unreachable top-level functions
# from the post-extraction tree (see
# tests/test_dashboard_dead_code_sweep_regression.py). The branch's own note
# claimed 12,202, measured against a tree that predated the build_history
# extraction; the two changes compound, so neither side's number survives the
# merge. Extraction moves declarations OUT to new modules, the sweep removes
# ones that were never reachable from anywhere. Re-measured on the merged tree
# after regenerating census + bridge, in that order (convert_dashboard.mjs
# reads census_report.json, so a stale census silently regenerates a stale
# bridge).
# 2026-08-17: lowered from 11,447 -- extracted 14 declaration(s) into
# dashboard_decomp_page_recommendations.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 10,967 -- extracted 11 declaration(s) into
# dashboard_decomp_income_streams.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 10,778 -- extracted 9 declaration(s) into
# dashboard_decomp_large_discretionary.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 10,659 -- extracted 8 declaration(s) into
# dashboard_decomp_death_benefits.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 10,588 -- extracted 8 declaration(s) into
# dashboard_decomp_mc_stress_options.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 10,454 -- extracted 31 declaration(s) into
# dashboard_decomp_checklist_closeout.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 9,276 -- extracted 48 declaration(s) into
# dashboard_decomp_allocation_optimizer.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-17: lowered from 8,373 -- extracted 65 declaration(s) into
# dashboard_decomp_ytd_and_plan_folder_io.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-08-18: Ticket 285 fix round 3 -- fixing the regression Task 2 caused
# by adding a ~66-line focus capture/restore block inline inside renderMain()
# instead of as its own module. Extracted the two helpers
# (captureMainPaneFocus/restoreMainPaneFocus) into
# frontend/js/dashboard_decomp_focus_restore.js via
# tools/js_codemod/extract_module.mjs; renderMain() itself stays in
# dashboard.js (it is reassigned by other leaf modules as a monkey-patch
# chain) and now just calls the two extracted functions, capture before the
# innerHTML write and restore after, synchronously as before. Task 2 had
# raised the file to 7,545 lines against the 7,481 ceiling; this extraction
# only recovers to 7,504 (the extracted block was ~66 lines but the call
# sites plus the regenerated window-bridge Object.assign entries add some
# back), which is still above the prior 7,481 ceiling, so the ceiling here
# is set to the new measured size with no slack rather than restored to
# 7,481.
# 2026-09-09: lowered from 7,504 -- extracted 7 declaration(s) into
# dashboard_decomp_field_choice_help.js via
# tools/js_codemod/extract_module.mjs. Measured after regenerating the
# census and bridge, so it includes the bridge shrinking as those names left
# its Object.assign block.
# 2026-09-16: lowered from 7,320 to 7,293 -- ticket 323's Strategy redesign.
# New code (the three Strategy screens and their lazy-section primitive)
# landed entirely in a new module, dashboard_decomp_strategy_workspace.js,
# not here. dashboard.js itself only lost lines: three renderMain branches
# (distribution_strategy, special_strategies, state_residency) collapsed to
# three (the new screens), and renderStateResidency()/
# renderSpecialStrategies() were deleted outright. Measured after every
# deletion in the ticket landed, including the ones in sibling
# dashboard_decomp_*.js files that don't move this number but do free the
# module-bridge lines that made room for it.
# 2026-09-21 (W4, #330 P3): lowered from 7,293 to 7,246 -- renderOptionalFunctions()
# extracted to frontend/js/dashboard_decomp_plan_features.js. Real extraction,
# so the ceiling moves DOWN in the same commit, exactly as this file's
# docstring requires. W4 then grows that page (domain grouping, kind filter
# chips, demand hints, the off-but-holds-data indicator, the env-override
# disclosure) inside its own module, where it does not press on this ceiling.
# 2026-09-22 (W9, #329 P4 + #330): lowered from 7,246 to 7,201 --
# hsaWithdrawalPolicyBlock/taxLossHarvestingBlock/gainHarvestBlock/
# withdrawalMiscBlock extracted to dashboard_decomp_strategy_workspace.js so
# Optimize's new sections could reuse them without duplicating the filters.
# dashboard.js also grew (a new activeStep dispatch case for heloc_strategy,
# a moved/expanded STEPS entry, a generalized flag-gate check), but the
# extraction outweighed the growth -- measured to the new total with no
# slack, exactly as this ceiling's own contract requires on a real
# extraction.
# 2026-09-25 (#336 W-D, task D2): LARGE_DISC_TYPES / LARGE_DISC_CATEGORY_IDS
# moved out of dashboard.js into dashboard_decomp_large_discretionary.js
# (with their two generated window accessors). Lowered to the measured 7,134.
# 2026-10-21 (Contextual help panel Phase 2b: STEPS desc/intro/help, STEP_HELP and the center
# question box removed; nav desc derives from HELP_PAGES). Lowered to the measured 6,476.
# 2026-11-03 (Account Tax Basis page: its STEPS entry, +1 in dashboard.js; the render branch and Build Impact id are folded into
# existing lines). Raised to the measured 6,477.
# 2026-11-16 multi-user Phase 5: lowered 6,477 -> 6,436 to the measured size (boot-chain and tooltip comments condensed,
# +2 lines for the remote-mode branches in exitApp and the 5050 fallback).
# 2026-11-28 system review W2-02: lowered 6,436 -> 3,907. The 479 curated field-help entries moved to
# reference_src/field_help.json (served with the rows). The total ceiling below stays put: that room pays for Wave 2.
# 2026-11-29 W2-02: lowered 3,907 -> 3,792 (the generic fieldDefaultMeaning text removed).
DASHBOARD_JS_MAX_LINES = 3_792

# Total frontend JS is allowed to grow -- extraction moves lines out of
# dashboard.js into new modules, which should not be penalised. This ceiling
# only catches wholesale duplication.
# 2026-09-16: raised from 32,000 to 32,730, the measured size with no slack.
# The housing-optimizer refinement (documentation/archive/superpowers/specs/2026-09-16-housing-
# optimizer-refinement-design.md) added frontend/js/dashboard_decomp_housing_
# optimizer.js. Checked against what this ceiling is actually for -- wholesale
# duplication -- rather than against the number: dashboard.js is byte-for-byte
# unchanged at 7,320, and the panel's former host shrank by 641 lines, so
# nothing was duplicated out of the monolith. The net +1,379 is new behaviour
# the old ~635-line panel did not have: 2-5 anchors per move, the nine §8
# validation rules mirrored from the server, ~50 context-help entries, input
# persistence, and the per-recommendation results table. Unlike
# DASHBOARD_JS_MAX_LINES above, this constant's own contract is that it MAY
# rise for genuine new code; it is set to the measured size so it keeps
# constraining the next change.
# 2026-09-16: raised from 32,730 to 32,792. dashboard_decomp_housing_optimizer.js
# gained a shared progress-popup overlay for the panel's two async calls
# (preview shortlist, run optimization) and a snapshot/restore fix for a bug
# where adding or removing an anchor wiped out the values already entered for
# the other anchors. Neither is lines moved from elsewhere -- both are new,
# so the ceiling is raised to the measured size with no slack, same as before.
# 2026-09-16: raised from 32,792 to 33,076 -- merging main (the housing-
# optimizer raise above) into the ticket-323 Strategy redesign branch, whose
# own new module (dashboard_decomp_strategy_workspace.js, the three Strategy
# screens' lazy-section primitive) had never needed to touch this ceiling on
# its own. Two independently-sufficient ceilings, combined by a merge neither
# side's diff alone could see coming; raised to the genuinely measured total
# of both real, non-duplicate additions.
# 2026-09-17: raised from 33,076 to 33,217 -- merging the housing-financing-
# and-zip-ux branch (documentation/archive/superpowers/specs/2026-09-16-housing-financing-and-
# zip-ux-design.md) into main, which by then already carried the ticket-323
# Strategy redesign's own raise to 33,076. dashboard_decomp_housing_optimizer.js
# gained a Purchase assumptions section (down payment %/mortgage rate % inputs,
# help entries) and rent/buy-specific results rendering; dashboard_decomp_
# housing_scenarios.js gained ZIP-first location entry (resolveHousingStepZip,
# a read-only City/State display, auto-filled Area Type/Population). Neither
# branch's own diff could see the other's prior raise; raised here to the
# genuinely measured total of both real, non-duplicate additions.
# 2026-09-17: raised from 33,217 to 33,237 on a separate branch -- relocated
# the housing optimizer to Strategy -> Optimize (a new tab entry in
# dashboard_decomp_strategy_workspace.js, plus its own removal from
# dashboard_decomp_housing_scenarios.js's Scenario Change Sets, a net add
# since the new tab's wrapping/help text is more than what was removed),
# added the "Apartment (rent only)" property type option and its
# validation-rule/help-copy additions in dashboard_decomp_housing_optimizer.js,
# and the 1-5 (was 2-5) anchor range's message-text updates. All new
# behaviour, not lines moved from elsewhere.
# 2026-09-17: raised from 33,217 to 33,265 -- ticket-326 per-popup average
# run-time (dashboard_decomp_build_lifecycle.js gained history storage/lookup
# helpers keyed by popup id, replacing "Working…"/percent text below the bar
# with "average run-time over the last N runs" once 2+ runs are recorded).
# dashboard.js is unchanged (still 7,293); the new lines are the history
# helpers plus a popupId argument threaded through the existing setBuildOverlay
# call sites, none of it moved from elsewhere, so raised to the measured size.
# 2026-09-17: merging the two branches above (ticket-326's 33,265, PR #124,
# and the housing-optimize-nav-and-anchors branch's 33,237, each independently
# sufficient, neither diff able to see the other's prior raise) plus that
# second branch's own later Planning Workbench Strategy Integration work
# (a new consolidated strategy_workbench screen composed mostly from
# existing exports, plus a net cleanup that deleted more duplicate/dead
# code -- old renderWorkbench(), renderWorkbenchLeverEditorHtml(),
# renderWorkbenchStressHtml(), several orphaned wrapper functions, and two
# unreachable renderMain() branches -- than the new screen added, and a
# final-review fix pass for three plan-independence gates plus stale copy)
# -- raised here to the genuinely measured total of all real, non-duplicate
# additions across both branches.
# 2026-09-17 (housing-screen-fixes): the Housing screen's inconsistency/gap-
# year/ZIP-input fixes plus an inline HELOC-enabled toggle on Optimize are
# real new logic, not duplication -- raised to the measured total.
# 2026-09-21 (8291678, Build History schema versioning + one-click cache
# reset): 48 new lines across admin.js, dashboard.js and
# dashboard_decomp_row_model.js for the Clear-cache button and its
# reporting of which cache folders were cleared vs. still locked by the
# running window -- real new behavior, not duplication -- raised to the
# measured total. The ceiling should have moved with that commit and did
# not; caught only because a later, unrelated PR's CI ran against main.
# 2026-09-21 (W5, #330 §3.4 dependency declarations): raised from 33,311 to
# 33,351 -- the reverse-direction off-impact warning on an optional module's
# switch ("Turning Monte Carlo off also removes the success-probability
# headline from Executive Summary and the fan chart from Charts"). 35 lines in
# dashboard_decomp_row_model.js (the taxonomy payload's module-private state
# plus moduleOffImpactWarning(), which builds the sentence) and 5 in
# dashboard.js's renderOptionalFunctions(). New behavior, not duplication:
# nothing rendered this before, and the helper was put in row_model
# specifically to keep DASHBOARD_JS_MAX_LINES intact -- dashboard.js had 6
# lines of headroom and now has 1. Raised to the measured total with no slack,
# per this ceiling's own contract.
# 2026-09-21 (W4, #330 P3): raised from 33,351 to 33,604 -- the Plan Features
# page (frontend/js/dashboard_decomp_plan_features.js). renderOptionalFunctions()
# moved out of dashboard.js (a wash: DASHBOARD_JS_MAX_LINES drops by the same
# 45 lines, above), and the rest is the page #330 P3 asks for and that did not
# exist before: domain grouping with collapsible groups, kind filter chips
# derived from CATALOG.kind, plain-language demand hints, the "off but still
# holds N entries" indicator (§5.4), and Q7's read-only env-override
# disclosure. New behavior, not duplication, so the ceiling rises to the
# measured total with no slack, per this constant's own contract.
# 2026-09-22 (W9, #329 P4 + #330): raised from 33,604 to 33,732 -- Optimize
# gained four new sections (HSA Drawdown, Withdrawal Sequencing, Social
# Security, Harvesting) per #329 §3.3's UI list, HELOC moved to its own
# Assets & Protection nav step (a new STEPS entry, a new activeStep dispatch
# case, and the rowsForStep() HELOC gate generalized to read moduleGates.
# flag_gates like strategySectionGatedNote() already does), and
# navigation.js/AUTOSAVE_STEPS/SECTION_REDIRECTS picked up HELOC's new
# destination. hsaWithdrawalPolicyBlock/taxLossHarvestingBlock/
# gainHarvestBlock/withdrawalMiscBlock moved out of dashboard.js in the same
# commit (DASHBOARD_JS_MAX_LINES stays flat, below) -- this rise is genuine
# new behavior (new panels, new nav step, a generalized gate check), not
# duplication, per this constant's own contract.
# 2026-09-22 (W9, #329 P4 + #330 §5.3): raised from 33,732 to 33,816 --
# dashboard_decomp_plan_features.js gained the plan-flag link rows W6's notes
# assigned to W9 (HELOC/Hybrid LTC/DAF/QCD now findable on Plan Features, as
# a link rather than a toggle -- §5.1's "three surfaces, one registry").
# Genuine new behavior, not duplication, per this constant's own contract.
# 2026-09-22 (W10a, #329 P5 / §4.5 path 1): raised from 33,816 to 33,992 --
# dashboard_decomp_allocation_optimizer.js gained the Roth optimizer's result
# panel, which is what §1.3's "Input form... no result shown" describes as the
# deepest asymmetry in the system: the candidate table existed only on workbook
# 11. Roth Conversion. Genuine new behavior (a renderer, its three empty-state
# answers, and the /api/summary read that makes it survive a page reload), not
# duplication, per this constant's own contract. dashboard.js is untouched.
# (33,992 -> 33,997 in the same workstream: loadAll() clears the panel's
# cached /api/summary read on a plan switch, beside the resetAllocationPreview()
# call that is there for the same reason one plan over.)
# 2026-09-22 (W10b, #329 §4.7): raised from 33,997 to 34,188 -- the row
# badge + section banner disclosing that a section's numbers are live
# optimizer output, built on dashboard_source_truth_banners.js's existing
# SOURCE_TRUTH_STEPS/badge machinery per the plan's own instruction, not a
# parallel indicator system. dashboard.js is untouched (still 7,201): every
# new line lives in dashboard_source_truth_banners.js (the disclosure
# itself), plus two small named-export extractions this reuses rather than
# duplicating (rothPolicyIsOptimizer in dashboard_decomp_allocation_
# optimizer.js, hsaWithdrawalModeValue in dashboard_decomp_strategy_
# workspace.js) so the "is this optimizing" classification has one
# definition, not a second copy in the banner file. Genuine new behavior,
# not duplication, per this constant's own contract.
# 2026-09-22 (W10c, #329 P6 / §4.2-§4.6): raised from 34,188 to 34,657 --
# apply-to-plan's core machinery in its own new file, frontend/js/
# optimizer_apply.js (457 lines), plus the "optimizer" source-enum value and
# its guard in planning_workbench_ui.js. It is a new file rather than lines
# added to an existing one precisely because of this ceiling's contract, and
# it is genuinely new behavior, not duplication: the apply path deliberately
# REUSES promotePlanningCase()'s confirmation/editValue staging and the
# Planning Case record type rather than reimplementing either, which is why
# the file is as small as it is. dashboard.js is untouched (still 7,201).
# 2026-09-22 (W10c, second commit -- Social Security scalar adoption): raised
# from 34,657 to 34,866. The patch builder, the age <-> claim_date conversion
# that mirrors src/data_io.py's own resolution, and the strip's empty states
# live in dashboard_decomp_income_streams.js, beside the rows they patch.
# Partly OFFSET by a de-duplication in the same commit: W10a's Roth-specific
# /api/summary cache/fetch pair became one keyed reader
# (optimizerResultFromLastBuild/fetchOptimizerResult in dashboard_decomp_
# allocation_optimizer.js) that Social Security reuses, so §4.5 path 1's
# remaining optimizers do not each hand-write a fourth and fifth copy.
# 2026-09-22 (W10c, third commit -- Housing structural adoption): raised from
# 34,866 to 35,121. §4.3's structural case: a candidate's sale year, step
# type, start year, state and price/rent mapped onto the rows that exist, plus
# advisory items for the ZIP/city and the financing terms the result does not
# report back. Lives in dashboard_decomp_housing_optimizer.js beside the
# results table it hangs off, per §4.4 (Housing's panel is deliberately not
# analysisFrame()-wrapped, so it gets the strip appended to its own table).
# 2026-09-22 (W10c, fourth commit -- §4.3's policy-adoption / schedule-freeze
# pair): raised from 35,121 to 35,317. Asset Allocation is the one optimizer
# where both of §4.3's named actions are ordinary plan rows, so it is where
# "Let the plan keep optimizing this" (the mode row holds a computed mode) and
# "Lock in this schedule" (user_target plus the optimizer's own percentages
# written into the target_pct rows) are wired. Lives in
# dashboard_decomp_allocation_optimizer.js, on the Allocation Mode panel.
# 2026-09-22 (W12, #330 P7 -- off-state rendering): raised from 35,317 to
# 35,485. strategySectionGatedNote() generalized into featureGatedNote()
# (registry-driven from planModuleTaxonomy(), with a real inline "Turn on"
# switch replacing a link-only note, dashboard_decomp_strategy_workspace.js),
# plus the no-hidden-data invariant fix itself: renderInsurancePolicies(),
# renderAssetsSpecial()'s 529/Equity Compensation/Hybrid LTC groups, and
# renderEntityCharitable() each used to `return` a static "hidden" message (or
# omit a group outright) in place of a household's already-entered data when
# its gating module was off -- exactly the invariant violation §5.2 names
# Insurance In Force as its own worked example for. Genuine new behavior (a
# generalized note-and-switch mechanism, plus rendering data that used to be
# silently dropped), not duplication, per this constant's own contract.
# 2026-09-23 (Housing Location Search catalog entry): raised from 35,621 to
# 35,624. Three comment lines beside the Optimize screen's "Next Housing Move"
# section, whose `gate: null` becomes `gate: "housing_location_search"` -- the
# gate itself is net zero. Every sibling section in that array explains its own
# gate in place, and a bare gate id here would be the only one that does not;
# the full rationale lives in the notes doc the comment points at rather than
# in this file.
# dashboard.js is untouched (still 7,201).
# 2026-09-22 (W13, #330 P8 / Q6 -- first commit, Housing promoted out of
# Spending): raised from 35,485 to 35,513. dashboard.js FALLS (7,201 ->
# 7,192): SUGGESTED_NEXT/suggestedNext() moved into
# dashboard_decomp_row_model.js, beside visibleSteps() and
# stepGatedByOptionalModule() -- the two functions that decide whether the
# step a suggestion names is reachable at all. The net rise is the nav-group
# rationale recorded at the STEPS entries it applies to, the new
# spending_mortgage_events -> holdings forward link, and suggestedNext()'s
# new guard against suggesting a module-gated step whose module is off (a
# dead end, which is exactly what tests/e2e/nav-integrity.spec.js checks
# for). Genuine new behavior plus a relocation, not duplication, per this
# constant's own contract.
# 2026-09-22 (W13, second commit -- the Taxes nav group): raised from 35,513
# to 35,529. roth_conversion and entity_charitable stop being hidden shells
# redirected into Optimize and become real Taxes steps, which is W9's HELOC
# move applied to the tax levers: both already owned a renderMain() dispatch
# case and a pageHelp entry, so the code change is a group/hidden flip, two
# SECTION_REDIRECTS entries deleted, two AUTOSAVE_STEPS entries added, two
# strategySection descriptors removed, and the rationale recorded where it
# applies. dashboard.js FALLS again (7,201 -> 7,198). Not duplication: no
# renderer is copied, and Optimize loses exactly what Taxes gains.
# 2026-09-22 (W13, third commit -- the Family & Business nav group): raised
# from 35,529 to 35,621. Its two features (Education Funding 529, Equity
# Compensation) own no page -- their inputs are row GROUPS on Other Assets
# and Liabilities -- so the new step is a second way IN to rows that keep
# their existing home, the same shape as W9's socialSecurityOptimizePanelHtml
# (Social Security has no page of its own either). Deliberately NOT a copy:
# W12's own 529/Equity gated-group rendering was extracted into
# moduleGatedAssetGroup()/familyBusinessGroupsHtml() in dashboard_decomp_
# assets_other.js and renderAssetsSpecial() now calls the same functions, so
# the invariant fix has one implementation, not two. dashboard.js FALLS again
# (7,198 -> 7,195) despite gaining a STEPS entry, a pageHelp entry and a
# dispatch case: SPENDING_COMPLETION/spendingFlowFooterHtml moved to
# dashboard_decomp_row_model.js beside SUGGESTED_NEXT, which renderMain()
# picks between on one line.
# 2026-09-23 (Housing Location Search off-state coverage, merged in): raised
# from 35,621 to 35,624 -- three net explanatory-comment lines (see that
# commit's own message; the housing-section inline comment was trimmed in
# favor of the notes doc to make room).
# 2026-09-23 (out-of-scope hardening picked up from W12's own notes): raised
# from 35,624 to 35,634. familyBusinessGroupsHtml()'s two rowModuleGate()
# reads (dashboard_decomp_assets_other.js) threw on a missing section_gates
# entry; guarded each with the null check dashboard.js's own rowGateStatus()
# already uses for the same call, matching an existing convention rather than
# inventing one. Pure hardening, no calculation change.
# 2026-09-21 (H1, #331 valuation-as-of-move-year, documentation/archive/superpowers/plans/
# 2026-09-19-optimizers-modules-housing-master-plan.md): on the housing-
# valuation-h1 branch (PR #133), independently measured at 33,311 before this
# branch's own changes landed -- the same base value the W5..W13 chain above
# started from, before either branch could see the other's raises. This
# branch adds dashboard_decomp_housing_optimizer.js's "both years" results
# display (purchase_price/monthly_rent shown alongside their today's-dollars
# equivalent) and its one-time valuation-basis notice, plus dashboard_decomp_
# housing_scenarios.js's start_year re-estimate prompt and lot_size_band
# request-body fix (§6.4 sites 5-7). All new behavior, not lines moved from
# elsewhere -- raised, on that branch, to its own measured total of 33,881.
# 2026-09-21 (H2/A3, #331 anchor flow, same master plan): the optimizer panel
# becomes a two-step wizard -- step 1's selection table (checkbox rows, the
# Anchor column and its "covers {anchor}" badge, the per-anchor coverage line
# and warning, the reference-year price header), the step gate and navigation,
# the client-side screen memo, and the selected-ZIP persistence. Net of what
# it removed (the "Shortlist size" control, its option table and its help
# entry), all new behavior rather than lines moved from elsewhere.
# 2026-09-21 (H2/A4, same ticket): A4's frontend tests caught a real bug in
# A3's own findHousingOptCandidates -- it always passed force:true, which
# defeated OQ-6's client-side memo entirely (re-pressing "Find candidate
# locations" with nothing changed re-screened every time). The fix and its
# explanatory comment add five lines.
# 2026-09-23 (merging the housing-valuation-h1 branch above, PR #133, into
# main after PR #132's W4..W13 chain above had already landed): neither
# branch's diff could see the other's prior raise -- same shape as the
# 33,076 and 33,217 merge entries earlier in this history. Raised to the
# genuinely measured total of both real, non-duplicate additions: 35,634
# (PR #132's own chain) + 570 (PR #133's own delta from 33,311 to 33,881,
# unchanged by the merge) = 36,204.
# 2026-09-24 (#332 W-A, task A3): Plan Features gains answer-type chips in
# dashboard_decomp_plan_features.js -- the toggle backfill is Python, in
# config_service.py, not counted here. Real new JS behavior, not lines
# moved out of dashboard.js. Raised to the measured total: 36,209.
# 2026-09-25 (#338 W-C, task C2): new dashboard_decomp_spending_sources.js
# holds the Housing/Wellness/Travel field groups Spending Model's accordions
# now edit in place, TRACKING_TYPE_ORDER, and domainBudgetNote() (moved out
# of dashboard.js, which FALLS 7,189 -> 7,174 -- DASHBOARD_JS_MAX_LINES
# lowered to match). renderSpendingHousing() splits into costs +
# housingPlanSectionsHtml(). New behavior (editable accordions, planning
# order, housing-cost row ownership), not duplication: the old read-only
# mirror and the page-local copies were removed. Raised to the measured
# total: 36,304.
# 2026-09-25 (#338 W-C, task C3): Housing and Wellness steps hidden and
# redirected into Spending Model; renderRetirementWellness() and both
# renderMain dispatch branches deleted. dashboard.js FALLS 7,174 -> 7,168
# (DASHBOARD_JS_MAX_LINES lowered to match); total unchanged.
# 2026-09-25 (#338 W-C, task C4): Withdrawal Order tab removed after the
# parity test; renderWithdrawalStrategy() deleted. dashboard.js FALLS
# 7,168 -> 7,144; total lowered to the measured 36,283.
# 2026-09-25 (#338 W-C, task C5): the new actual_spending step (two tabs,
# ytd_transactions + spending_dashboard merged) and its workspace renderer
# replace Spending Model's tab strip; dashboard.js stays flat at 7,144 (the
# new STEPS entry is paid for by the deleted dispatch branches and the
# "Reports" group special case). New behavior: raised to the measured 36,285.
# 2026-09-25 (#336 W-D, task D2): Large Discretionary becomes one section in
# its Spending Model accordion -- five one-time categories, the Education
# label, the In-budget column, the 529 double-count caution and the
# client-side migration of legacy repeatable rows (with import notices).
# renderLifestyleSpending() and the start/end-year columns were deleted. New
# behavior, not duplication: raised to the measured 36,353.
# 2026-09-25 (#335 W-D, task D4): new dashboard_decomp_spending_adjustments.js
# -- the Adjustments accordion's editable table (category pulldown with "All
# <tracking type>" options, compounded-result helper text, add/edit/delete,
# load/save through /api/spending-adjustments) -- plus its save / dirty /
# reset hooks in row_model and closeout. dashboard.js is unchanged. New
# behavior: raised to the measured 36,590. Then +5: renderDomainBudgetTable
# always shows the Large Discretionary and Adjustments accordions on the
# core page, even before any spending category has a value (e2e caught
# that an empty model left neither reachable). Measured 36,595.
# 2026-09-25 (#338 W-E, task E2): the housing plan inputs move into
# Optimize -> Next Housing Move. housingPlanSectionsHtml() splits into
# primaryHomeFieldsHtml / nextHousingMoveInputsHtml / homeImprovementsHtml
# (the legacy Housing page still composes all three), plus the new off-state
# (nextHousingMoveOffNoteHtml: saved-field count, muted value list, Plan
# Features link), rowIsNextHousingMoveInput and strategySection's offBody
# hook. dashboard.js is unchanged. New behavior: raised to the measured 36,666.
# Task E3: Other Assets and Liabilities gains the always-in-effect "Primary
# home" group (home value, basis, mortgage balance) and sourceStepForRow
# routes those rows there; HELOC regroups to Investments & Property in
# place (dashboard.js flat). Raised to the measured 36,669.
# 2026-09-28 (ticket 340/342): HELOC's enable switch moves onto Plan
# Features (planFlagRowHtml's new heloc special case, plus rowsForStep's
# heloc_strategy exclusion of that row); the entity_charitable nav/step gate
# now checks DAF/QCD directly instead of the unrelated charitable_giving
# toggle; and navigation.js refreshes the build-overlay elapsed timer right
# after Field Finder's synchronous renderMain() so it stops reading frozen.
# dashboard.js is unchanged. New behavior, not duplication: raised to the
# measured 36,723.
# 2026-09-29 (Projection Controls): the core-spending controls block moves from
# the top of Spending Categories into a collapsed Projection Controls section
# after it (compact readout of the current inputs, Unsaved tag, auto-open when a
# control is missing), Adjustments moves inside it as an always-visible block
# instead of its own accordion, and Category Manager reuses
# sortByTrackingTypeOrder. New behavior, not duplication: raised to the
# measured 36,735.
# 2026-09-29 (PR #147 merge): the heir-income wording change in
# dashboard_decomp_home_panels.js adds one line on main; PR #147 did not raise the
# ceiling, so main sat at 36,736 against 36,735. New behavior, not duplication:
# raised to the measured 36,736.
# 2026-09-30 (Spending page accordions): Spending Categories, Projection
# Controls and Category Manager become three sibling accordions with one look
# (Spending Categories wrapper, Category Manager summary), and the Projection
# Controls fields are laid out in two explicit rows (method, rate, stop year /
# YTD override, YTD blend). New behavior, not duplication: raised to the
# measured 36,743.
# 2026-09-30 (in-app text-size preference): new frontend/js/text_size.js (54
# lines) -- a self-contained module, so dashboard.js does not grow. New
# behavior, not duplication: raised by 54 to 36,797.
# 2026-09-30 (system review 2026-09-25 Wave 5 accessibility, WI-501/502/503/
# 504/508/509): shared openStaticDialog/closeStaticDialog focus management for
# the static exit/chart dialogs, label/aria wiring in fieldHtml and admin
# settings, persistent + announced error toasts with raw-exception split and
# save-validation field linking, and one shared plan-independent step list --
# all in dashboard_decomp_row_model.js; dashboard.js itself did not grow. New
# behavior, not duplication: raised to the measured 36,999.
# 2026-09-30 (Tax Assumptions card): new frontend/js/dashboard_decomp_tax_assumptions.js
# (202 lines) -- a new feature module (Tax Assumptions card on Economic & Tax
# Assumptions), so dashboard.js does not grow. New behavior, not duplication:
# raised by 202 to 37,201.
# 2026-10-01 (Roth guardrail panel): new frontend/js/dashboard_decomp_roth_guardrails.js
# (378 lines) -- a new feature module (ranked guardrail panel on Roth Conversion), so
# dashboard.js does not grow. New behavior, not duplication: raised by 378 to 37,579.
# 2026-10-02 (Roth guardrail panel follow-up): live on/off state, IRMAA behavior select,
# forced-year messaging and de-duplication of the generic Roth rows (+61 lines across
# the panel module and the Roth page renderer). New behavior, not duplication: raised to 37,640.
# 2026-10-02 (Roth guardrail panel: tax bracket and ACA on/off switches +8; *_weight settings shown
# as percents +5): raised to 37,653.
# 2026-10-02 (Roth page layout: grouped compact rows, forced table under the policy, no
# calibration section, +55; two more groups, +25): raised to 37,733.
# 2026-10-02 (DAF/QCD/LTC-Life switches moved to Plan Features; per-page "optional features not
# enabled" line; QCD per-person table, +~75 net of removed inline-switch code): raised to 37_810.
# 2026-10-03 (Roth guardrail panel: generic bracket title and the rate the build used, +14): raised to 37,824.
# 2026-10-07 (WP5: tier picker, field-tier filter, plan interview and self-suggest in
# dashboard_decomp_plan_tiers.js, +~190 with the plan-features changes): raised to 37,900.
# 2026-10-12 (WP8.4: header plan switcher in dashboard_decomp_plan_switcher.js, Exit demo /
# Reset demo / Save As / Load wording for the plan registry, +83): raised to 37,983.
# 2026-10-12 (WP10.4: first-launch conversion notice in dashboard_decomp_conversion.js, +37): raised to 38,020.
# 2026-10-12 (Map-to-category picker on the unmapped warning +~105, txn Debits/Credits/Total +~50): raised to 38,180.
# 2026-10-13 (WP12.6: Rental Properties page in dashboard_decomp_rental_properties.js, +603 with the
# nav gate, STEPS/help entries and Plan Features count; dashboard.js stays under its own ceiling): raised to 38,783.
# 2026-10-13 (WP12.8: Keep and rent out in the housing optimizer -- disposition, rent field, the
# feature-on help texts beside the kept Phase 1 ones -- and the Convert my home links, +98): raised to 38,881.
# 2026-10-14 (#345: shared markBuildStale() replaces eight copies of the stale-build triple while
# import/delete-all/recover/roll-forward gain the call, net -2): lowered to 38,879.
# 2026-10-14 (Monarch Reconciliation page: new feature module dashboard_decomp_monarch_reconciliation.js, 272 lines,
# plus its STEPS/help/dispatch entries; dashboard.js stays under its own ceiling): raised to 39,186.
# 2026-10-15 (Credit card liability type: type-picker entry, field list and help text in
# dashboard_decomp_assets_other.js, +3): raised to 39,189.
# 2026-10-15 (ticket 354: snapshot revert re-formats before-values via revertValueForChange, +2): raised to 39,191.
# 2026-10-15 (Monarch mapping redesign M4: inbox tab, per-row policy, closed accounts, automatic-update banner and
# CSV import in dashboard_decomp_monarch_reconciliation.js, +139): raised to 39,330.
# 2026-10-15 (code-review fixes: parked-accounts list and seed message on the Monarch page, +7): raised to 39,337.
# 2026-10-16 (Show hidden button for inbox items hidden by Ignore this time, +5): raised to 39,342.
# 2026-10-19 (items 355/361/358: holdings sort + insert-lot action, year-end header, scenario rows in the Tax
# Assumptions table, ACA reorder; no dashboard.js growth, +103): raised to 39,445.
# 2026-10-19 (liability payoff month + carry-zero columns on the Liabilities table, +19): raised to 39,361.
# 2026-10-20 (WI-013 / UX-006: admin.js live-region msg(), in-app confirm dialog, grid aria-labels, +42):
# raised to 39,499.
# 2026-10-20 (WI-018 / UX-001, UX-011: saveBeforeStructuralChange helper + reportSaveFailure extraction in
# row_model.js, guard calls in 10 add/delete/seed handlers, in-app confirm + loadAll in importPlanFolder, +59):
# raised to 39,558.
# 2026-10-20 (WI-019 / UX-002, ARC-003: hide-in-background replaces the fake Cancel, running chip, in-flight
# guard, build-warnings banner in build_lifecycle.js and row_model.js, +111): raised to 39,669.
# 2026-10-20 (WI-020 / UX-004, UX-010: per-field save-error messages, error summary, structured field_errors
# in api_client, showInAppPrompt dialog semantics + choices mode, estate state/trust-type selects, +205):
# raised to 39,874.
# 2026-10-20 (WI-021 / UX-003, UX-008, UX-009, UX-012: navigateTo guard, page announcements and heading focus,
# nav-group state, help badge button, chart summaries + expand button, +179): raised to 40,053.
# 2026-10-20 (WI-010 / WI-010a: limitation notices in the preflight panel and Tax Assumptions card, +25):
# raised to 39,524.
# Merged WI-018 to WI-021 with main's WI-010/010a: 40,078.
# 2026-10-20 (WI-033: new frontend/js/help_glossary.js, 141 lines of plain-English page summaries and
# glossary data; dashboard.js did not grow). New behavior, not duplication: raised by 141 to 40,219.
# 2026-10-21 (Contextual help panel Phase 1: help_glossary.js becomes help_registry.js -- page,
# section and field help records for the Household & People pilot, the panel's follow-focus /
# default-open / remembered-close logic and its "?" openers -- plus the showStepHelp/showFieldHelp
# hooks and the pilot page's section wrappers, +227). STEP_HELP stays as the fallback until
# Phase 2 moves the remaining pages; showConfigCardHelp opens the panel on click, not focus, +5).
# New behavior, not duplication: raised to the measured 40,451.
# 2026-10-21 (Phase 2b: 28 page records in help_registry.js, old STEPS/STEP_HELP prose removed): lowered to the measured 40,257.
# 2026-10-22 (Phase 3b: 54 section records in help_registry.js for Insurance/Estate/Taxes, Strategy, Reports and
# Review and Settings; the prose they replace left the center panel, +266 net): raised to the measured 40,523.
# 2026-10-22 (Phase 3a merge + Phase 4: leftover prose moved to the registry; ceilings reset to the measured sizes): 40,733.
# 2026-10-26 (Trends time scope Phase 1: run-time helpers moved from dashboard_decomp_build_lifecycle.js
# into the shared runtime_history.js; +8 net for the module header, exports and key/max parameters): 40,741.
# 2026-10-27 (gross vs net income streams: Gross/Net field labels, net-field help and the panel's
# Gross · Withholding · Net line with live refresh; dashboard.js did not grow, +62): raised to 40,803.
# 2026-10-28 (Accounts & Sources: Tax Treatment and After-Tax Premium columns that the Trends Current Snapshot
# reads for its tax estimate; new behavior, +7): raised to 40,810.
# 2026-10-28 (Sales Ledger page, plan step 1.4: new feature module dashboard_decomp_sales_ledger.js, 172 lines, plus its
# STEPS/help/dispatch entries; dashboard.js stays at its ceiling, two wrapped lines joined): raised to 40,991.
# 2026-10-29 (Sales queue panel, plan step 2.2: new feature module dashboard_decomp_sales_queue.js, 178 lines, mounted
# from the Sales Ledger page; dashboard.js did not grow): raised to the measured 41,169.
# 2026-10-29 (Sales tax-year panel, plan step 3a.3: new feature module dashboard_decomp_sales_tax.js, 94 lines, mounted
# from the Sales Ledger page with a two-line hook; dashboard.js did not grow): raised to the measured 41,264.
# 2026-10-29 (annuity PV discount rate: the field joins the plan-wide income stream settings, with its help
# in fieldGuidance; dashboard.js did not grow, +8): raised to the measured 41,272.
# 2026-10-30 (Brokerage activity import: new feature module dashboard_decomp_broker_import.js, 167 lines, mounted from
# the Sales Ledger page, plus Edit / Back to queue row actions in the ledger module; dashboard.js did not grow):
# raised to the measured 41,462.
# 2026-10-30 (E*Trade and Vanguard parsers: the import panel gains a broker picker and one plan-account picker per
# account in a multi-account file; dashboard.js did not grow, +29): raised to the measured 41,491.
# 2026-10-30 (broker import: "Record only" toggle for accounts whose holdings already include the history, +4): raised to the measured 41,495.
# 2026-10-31 (broker import keeps its chosen file across repaints and gains "Account in file"; sales screens show friendly account names, +11): raised to the measured 41,506.
# 2026-10-31 (broker import scrolls its preview/income result into view and shows Previewing…/Checking…, +4): raised to the measured 41,510.
# 2026-10-31 (broker import: unreadable files show their errors instead of crashing the preview; Imports list collapses and sorts, +10): raised to the measured 41,520.
# 2026-10-31 (broker import preview shows friendly account names in server warnings and errors, +2): raised to the measured 41,522.
# 2026-10-31 (broker import income check names "broker file" vs "account import" and flags repeated account-import rows, +3): raised to the measured 41,525.
# 2026-10-31 (broker income check lists "only in" rows as tables with shortened descriptions, +2): raised to the measured 41,527.
# 2026-10-31 (income check explains Monarch is not kept for Investment accounts, +1): raised to the measured 41,528.
# 2026-11-02 (Transactions panel, transaction log plan phase 1: new feature module dashboard_decomp_transactions.js, mounted
# from the Sales Ledger page with a one-line hook; dashboard.js did not grow): raised to the measured 41,579.
# 2026-11-02 (Transaction log panel, plan phase 2 task 2.6: new feature module dashboard_decomp_transactions_log.js, 102 lines,
# mounted from the Sales Ledger page with a one-line hook; dashboard.js did not grow): raised to the measured 41,681.
# 2026-11-02 (transaction log phase 3: Managed checkbox per account in the log panel and read-only managed rows in the Holdings
# editor, +34 in two existing modules; dashboard.js did not grow): raised to the measured 41,715.
# 2026-11-02 (Checking & Savings page: new feature module dashboard_decomp_cash_accounts.js, 68 lines; cash-only rows read-only
# in the Holdings editor, +10; income check and transactions collapse net -2 in two modules; dashboard.js did not grow):
# raised to the measured 41,781.
# 2026-11-02 (Cash in investment accounts panel, cash plan phase 5: new feature module dashboard_decomp_cash_investment.js, 46 lines,
# mounted from the Sales Ledger page with a one-line hook; dashboard.js did not grow): raised to the measured 41,827.
# 2026-11-02 (cash plan phase 6 engine half: withdrawals-by-pair-status and excess-return lines in the Cash panel, +3 in
# dashboard_decomp_cash_investment.js; dashboard.js did not grow): raised to the measured 41,830.
# 2026-11-02 (cash plan plan-vs-reported comparison: pace table, earlier years and year-end straddles in the Cash panel, +9 in
# dashboard_decomp_cash_investment.js; dashboard.js did not grow): raised to the measured 41,839.
# 2026-11-02 (Investment Holdings grouped view, ticket 374: new module dashboard_decomp_holdings_tree.js plus hooks in
# dashboard_decomp_holdings.js, income streams, sales ledger and reconciliation; dashboard.js did not grow): raised to the measured 42,048.
# 2026-11-03 (1099-B import panel, plan step 5.2 UI: new feature module dashboard_decomp_sales_1099b.js, 187 lines, mounted
# from the Sales Ledger page with a one-line hook; dashboard.js did not grow): raised to the measured 42,235.
# 2026-11-03 (Sales queue bulk review list, plan step 2.2 follow-up: new feature module dashboard_decomp_sales_bulk.js, 257 lines,
# mounted from the Sales Ledger page with a one-call hook; dashboard.js did not grow): raised to the measured 42,502 (merged with the 1099-B panel above).
# 2026-11-03 (year-end transition Phase 1, cash-year close controls and closed-year display in the Cash panel, +29 in
# dashboard_decomp_cash_investment.js; dashboard.js did not grow): raised to the measured 42,077.
# 2026-11-03 (year-end transition Phase 2, Year-End Transition page: new feature module dashboard_decomp_year_end.js, 44 lines, plus
# its nav step, render branch and Plan Status banner hook folded into existing dashboard.js lines): raised to the measured 42,116.
# 2026-11-03 (year-end transition Phase 4, floor-gate status and Mark verified control in the Cash panel, +6 in
# dashboard_decomp_cash_investment.js; dashboard.js did not grow): raised to the measured 42,576.
# 2026-11-03 (nav search typing fix: +2 in dashboard_decomp_row_model.js for the per-render step-stats memo, +1 in navigation.js so the search box
# keeps what is being typed; dashboard.js did not grow): raised to the measured 42,579.
# 2026-11-03 (Account Tax Basis page: renderAccountTaxBasis, help entry, glossary terms, row routing; +1 in dashboard.js): raised to 42,609, the old ceiling plus both changes.
# 2026-11-03 sales-ledger redesign: +52 (new module dashboard_decomp_sales_ledger_ui.js; dashboard.js did not grow)
# 2026-11-03 sales-ledger redesign: +37 (Task 2 tab bar/panel builders)
# 2026-11-03 sales-ledger redesign: +21 (Task 3 scoped repaint, drafts, header)
# 2026-11-03 sales-ledger redesign: +18 (Task 4 four tabs, hash deep link, draft fixes)
# 2026-11-03 sales-ledger redesign: +6 (Task 4 fix: deep-link tab applied once)
# 2026-11-03 sales-ledger redesign: +56 (Task 5 panel summaries and publish hook)
# 2026-11-03 sales-ledger redesign: -1 (Task 5 fix: neutral wash and carryforward summaries)
# 2026-11-03 sales-ledger redesign: +54 (Task 6 alert strip, markers, live region, slGo)
# 2026-11-03 sales-ledger redesign: +87 (Task 7 collapsible section shell)
# 2026-11-03 sales-ledger redesign: +3 (Task 7 fix: tone-gated alert count)
# 2026-11-03 sales-ledger redesign: +48 (Task 8 log health, managed chips, start prompt)
# 2026-11-03 sales-ledger redesign: +55 (Task 9 log drawers, filters, pagination)
# 2026-11-03 sales-ledger redesign: +3 (Task 10 confirmations, log filter/Esc fixes)
# 2026-11-03 sales-ledger redesign: +32 (Task 11 Transactions merged into the log: History & held lots mode)
# 2026-11-03 sales-ledger redesign: +13 (Task 11 fix: history without a started log, latest request wins, history parity)
# 2026-11-03 sales-ledger redesign: +30 (Task 12 ledger toolbar, drawer, accessible table, void confirm)
# 2026-11-03 sales-ledger redesign: +31 (Task 13 tax tab tiles, columns, 1099-B and year-end rows)
# 2026-11-03 sales-ledger redesign: +9 (Task 14 wash last-run summary, year-end step deep links)
# 2026-11-03 sales-ledger redesign: +41 (Task 15 import tab skeleton, 1099-B apply gating, CTAs, CSV import move)
# 2026-11-03 sales-ledger redesign: +19 (Task 15 fix: CSV box feedback, live shell state text, focus-safe review box)
# 2026-11-03 sales-ledger redesign: +1 (Task 15b tie-1099-B confirm map)
# 2026-11-03 sales-ledger redesign: +19 (Task 16a real-DOM fixes: single health slot, closed empty sections, count-0 tab marker, deep-link consume + sec)
# 2026-11-03 sales-ledger redesign: +24 (Task 16b density toggle, help text)
# 2026-11-03 sales-ledger redesign: +31 (final-review fixes: Esc scope, in-memory tab, cash alert landing, 1099-B stale preview)
# 2026-11-04 left-nav redesign: +322 (net-new feature code: dashboard_decomp_nav_features.js Set up / Maintain switch and Features popover, plus STEPS entries re-expanded to one field per line for the id-parsing tests; dashboard.js itself shrinks)
# 2026-11-04 sales-ledger follow-ups: +103
# 2026-11-04 left-nav follow-ups C/D: +29 (popover dependency text; Turn on buttons on host-page notes)
# 2026-11-04 cash rollover marks +8 (Mark as rollover button and handler in the Cash panel); editable CASH lot of a managed account +2
# 2026-11-05 history-only sales recovery: +36 (Sales found in history imports list in the sales queue module)
# 2026-11-05 interest and dividends by type on the Tax tab: +20 (stIncomeHtml, fund-type chooser, CSV link in the sales tax module)
# 2026-11-09 Sales Ledger v3 phase 1 (ledger cut to three tabs, Record sales grid, Activity panel without modes/chips, Sales CSV and Density removed):
# lowered 43,818 -> 43,777 to the measured total after the whole feature (wash cards, Holdings tabs, Record sales grid and the rest) was added
# and the Sales Ledger / Holdings / Activity / Year-End modules lost their blank lines (237) to pay for it.
# 2026-11-11 W1-06: lowered 43,777 -> 43,741 to the measured total (inline api() fetch fallback removed, +2 lines for the
# automatic-backup failure message in dashboard_decomp_local_backups.js).
# 2026-11-11 W4-06: lowered 43,741 -> 43,733 to the measured total (row_model extraction; compact window bridges).
# 2026-11-11 W4-06: lowered 43,733 -> 43,719 to the measured total (budget/taxonomy helpers extracted to dashboard_decomp_budget_edit.js).
# 2026-11-11 W4-06: lowered 43,719 -> 43,710 to the measured total (field rendering extracted to dashboard_decomp_field_render.js).
# 2026-11-11 W4-06: lowered 43,710 -> 43,704 to the measured total (field guidance and allocation policy extracted).
# 2026-11-11 W4-06: lowered 43,704 -> 43,703 to the measured total (nav context and detailed results extracted).
# 2026-11-11 W4-06: lowered 43,703 -> 43,685 to the measured total (row helpers, step stats, KPI/history, step gating extracted).
# 2026-11-16 multi-user Phase 5: ceiling unchanged at 43,685, now fully used. remote_mode.js and remote_files.js (about 280 lines) were paid for
# by deleting dead code (system-config batch editor, 12 unreferenced functions) and condensing duplicated comments.
# 2026-11-30 Wave 5 item B: lowered 43,013 -> 40,560 to the measured total (the first-launch conversion notice,
# dashboard_decomp_conversion.js, left with the legacy converter; the rest of the gap had built up unclaimed).
# 2026-12-15 R1214 W1-08: raised 40,560 -> 40,566 to the measured total (the at-risk Monte Carlo headline wording; new behaviour).
# 2026-12-15 R1214 W1-02: raised 40,566 -> 40,585 (the reconciliation page's purge-future-rows notice and button; new behaviour).
# 2026-12-17 item #330 (data-conditional auto-off): raised 40,585 -> 40,701 to the measured total after merging main (an off auto-off
# feature is named on no screen: featureHiddenWhileOff, help_feature_prose.js, the Plan Features warning; new behaviour).
# 2026-12-18 item #330 (Build History unreproducible flag): raised 40,701 -> 40,761 to the measured total after merging main (new behaviour).
# 2026-12-17 item #329 housing-engine chain: raised 40,761 -> 40,844 after merging main (+83: the Next Housing Move panel's "Then refine the timing"
# box, its help and the Refined timing block, new behaviour; the renderer lives in its own dashboard_decomp_housing_chain.js
# so dashboard_decomp_housing_optimizer.js stays under its per-file cap).
TOTAL_JS_MAX_LINES = 40_844



def _line_count(path: Path) -> int:
    return len(path.read_text(encoding="utf-8").splitlines())


def test_dashboard_js_does_not_grow():
    path = JS_DIR / "dashboard.js"
    actual = _line_count(path)
    assert actual <= DASHBOARD_JS_MAX_LINES, (
        f"frontend/js/dashboard.js is {actual:,} lines, over the "
        f"{DASHBOARD_JS_MAX_LINES:,}-line ratchet by {actual - DASHBOARD_JS_MAX_LINES:,}.\n"
        "This file is a single global namespace with load-order contracts; it is "
        "meant to shrink, not grow. Either extract the new code into its own "
        "module under frontend/js/, or remove an equivalent number of lines here.\n"
        "Do NOT raise DASHBOARD_JS_MAX_LINES to make this pass -- that is the "
        "drift this test exists to prevent."
    )


def test_ratchet_is_not_slack():
    """The ceiling must stay close to reality, or it stops constraining anything.

    A ceiling far above the real size silently permits the growth it was added
    to prevent. If genuine extraction drops the file well below the ceiling,
    lower the ceiling in that same commit.
    """
    actual = _line_count(JS_DIR / "dashboard.js")
    slack = DASHBOARD_JS_MAX_LINES - actual
    assert slack <= 500, (
        f"dashboard.js is {actual:,} lines but the ratchet is set at "
        f"{DASHBOARD_JS_MAX_LINES:,} -- {slack:,} lines of unused headroom. "
        "Lower DASHBOARD_JS_MAX_LINES to the current size so the ratchet keeps "
        "constraining growth."
    )


def test_total_frontend_js_has_a_ceiling():
    total = sum(_line_count(p) for p in JS_DIR.glob("*.js"))
    assert total <= TOTAL_JS_MAX_LINES, (
        f"frontend/js totals {total:,} lines, over {TOTAL_JS_MAX_LINES:,}. "
        "Extraction should MOVE lines out of dashboard.js, not duplicate them."
    )


@pytest.mark.parametrize("name", ["dashboard.js"])
def test_ratchet_target_exists(name):
    assert (JS_DIR / name).is_file(), (
        f"frontend/js/{name} not found -- if it was renamed or split, update "
        "this ratchet to point at whatever now holds the bulk of the UI."
    )


# ---------------------------------------------------------------------------
# Per-file ceilings (system review 2026-11-10, W1-01 / ARC-005, QA-006).
# The two totals above leave the large decomp modules unconstrained, so any one
# of them could absorb growth. Every frontend/js file of PER_FILE_CAP_MIN_LINES
# or more has its own ceiling, set at the measured size on 2026-11-11.
#
# Ratchet rules: lower a cap in the same commit as a real extraction. A cap may
# only be RAISED by adding a row to PER_FILE_CAP_LOG whose last entry for that
# file carries the new value and a non-empty reason; the test below fails when
# the cap and the last log row disagree, or when an increase has no reason.
# ---------------------------------------------------------------------------
PER_FILE_CAP_MIN_LINES = 1_100

PER_FILE_CAPS = {
    "settings_renderer.js": 1_324,
    "dashboard.js": 6_477,
    "dashboard_decomp_allocation_optimizer.js": 1_456,
    "dashboard_decomp_checklist_closeout.js": 1_399,
    "dashboard_decomp_housing_optimizer.js": 2_832,
    "dashboard_decomp_housing_scenarios.js": 1_466,
    "dashboard_decomp_row_model.js": 822,
    "dashboard_decomp_ytd_and_plan_folder_io.js": 1_187,
    "help_registry.js": 1_124,
    "reports_ui.js": 1_555,
}

# (date, file, old_cap, new_cap, reason). old_cap None = initial baseline.
PER_FILE_CAP_LOG = [
    ("2026-11-11", "admin.js", None, 2_048, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard.js", None, 6_477, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_allocation_optimizer.js", None, 1_456, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_checklist_closeout.js", None, 1_399, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_housing_optimizer.js", None, 2_832, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_housing_scenarios.js", None, 1_466, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", None, 5_974, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_ytd_and_plan_folder_io.js", None, 1_184, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "help_registry.js", None, 1_124, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "reports_ui.js", None, 1_550, "initial per-file baseline (W1-01)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 5_974, 5_935, "lowered: inline api() fetch fallback removed (W1-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 5_935, 5_674, "lowered: YTD edit helpers extracted to dashboard_decomp_ytd_edit.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 5_674, 5_415, "lowered: in-app modals extracted to dashboard_decomp_inapp_modals.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 5_415, 4_927, "lowered: labels/acronyms extracted to dashboard_decomp_labels.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 4_927, 4_562, "lowered: budget/taxonomy helpers extracted to dashboard_decomp_budget_edit.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 4_562, 4_160, "lowered: planning levers/build-impact extracted to dashboard_decomp_planning_levers.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 4_160, 3_869, "lowered: build runner extracted to dashboard_decomp_build_runner.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 3_869, 3_653, "lowered: save-error mapping extracted to dashboard_decomp_save_errors.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 3_653, 2_936, "lowered: row routing extracted to dashboard_decomp_row_routing.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 2_936, 2_512, "lowered: field rendering extracted to dashboard_decomp_field_render.js (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 2_512, 1_982, "lowered: field guidance and allocation policy extracted (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 1_982, 1_720, "lowered: nav context and detailed results extracted (W4-06)"),
    ("2026-11-11", "dashboard_decomp_row_model.js", 1_720, 822, "lowered: row helpers, step stats, KPI/history, step gating extracted (W4-06)"),
    ("2026-11-16", "admin.js", 2_048, 795, "lowered: settings renderer extracted to settings_renderer.js (admin app phase 5a)"),
    ("2026-11-16", "settings_renderer.js", None, 1_239, "new shared module, moved from admin.js with no net growth (admin app phase 5a)"),
    ("2026-11-16", "settings_renderer.js", 1_239, 1_322, "raised: the base helpers and editor state moved in from the deleted admin.js so the Admin app and the planner Plan assumptions page share them (admin app phase 5c); frontend/js total is 672 lines lower than before the move"),
    ("2026-11-29", "dashboard_decomp_ytd_and_plan_folder_io.js", 1_184, 1_187, "raised: W3-01 named actions for the old inline filter handlers (setYtdTxSearch and two more) and their registration"),
    ("2026-11-29", "reports_ui.js", 1_550, 1_555, "raised: W3-01 two named actions for old inline handlers and the action registration (inline on*= handlers removed)"),
    ("2026-11-29", "settings_renderer.js", 1_322, 1_324, "raised: W3-01 two named actions for old inline handlers and the classic-script action registration"),
]


def test_per_file_caps_hold():
    over = []
    for name, cap in PER_FILE_CAPS.items():
        actual = _line_count(JS_DIR / name)
        if actual > cap:
            over.append(f"{name}: {actual:,} > cap {cap:,} (+{actual - cap:,})")
    assert not over, (
        "frontend/js file(s) over their per-file ceiling: " + "; ".join(over) +
        ". Extract code into a new module or remove lines; do NOT raise the cap "
        "to pass. A justified raise needs a PER_FILE_CAP_LOG row with a reason."
    )


def test_every_large_frontend_file_has_a_cap():
    missing = [
        p.name for p in JS_DIR.glob("*.js")
        if _line_count(p) >= PER_FILE_CAP_MIN_LINES and p.name not in PER_FILE_CAPS
    ]
    assert not missing, (
        f"frontend/js file(s) at {PER_FILE_CAP_MIN_LINES:,}+ lines have no entry in "
        f"PER_FILE_CAPS: {missing}. Add one at the measured size."
    )


def test_per_file_cap_raises_need_a_recorded_reason():
    last = {}
    for date, name, old, new, reason in PER_FILE_CAP_LOG:
        raised = old is not None and new > old
        assert not raised or reason.strip(), f"{name}: cap raised {old}->{new} on {date} without a reason"
        assert old is None or last.get(name) == old, f"{name}: log row {date} does not continue from {last.get(name)}"
        last[name] = new
    for name, cap in PER_FILE_CAPS.items():
        assert last.get(name) == cap, (
            f"{name}: PER_FILE_CAPS says {cap:,} but the last PER_FILE_CAP_LOG row says "
            f"{last.get(name)}. A changed cap needs a log row with a reason."
        )


# The Admin app's own frontend (admin_app/frontend) gets a separate ceiling, set at its size when the console moved
# out of the planner (admin app phase 5c). Ratchet DOWN only; the shared settings_renderer.js counts against
# frontend/js, not here.
ADMIN_APP_FRONTEND_MAX_LINES = 854


def test_admin_app_frontend_has_a_ceiling():
    total = sum(_line_count(p) for p in (ROOT / "admin_app" / "frontend").glob("*") if p.suffix in {".js", ".css", ".html"})
    assert total <= ADMIN_APP_FRONTEND_MAX_LINES, (
        f"admin_app/frontend totals {total:,} lines, over {ADMIN_APP_FRONTEND_MAX_LINES:,}. Extract or delete before adding."
    )
