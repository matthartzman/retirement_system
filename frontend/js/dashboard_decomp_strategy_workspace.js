// Ticket 323 / Phase 1: the Strategy workspace -- Optimize, Stress Test and
// Scenarios -- built from one lazy collapsible-section primitive.
//
// Every section body is an existing renderer, reused unchanged. Nothing here
// computes anything: this module is composition and open-state bookkeeping
// only.

const STRATEGY_OPEN_STORAGE_KEY = "strategySectionsOpen";

// Open state lives in memory; localStorage is best-effort persistence across
// reloads, not the source of truth. That split matters: if a write throws
// (private mode, blocked site data, quota) and storage were authoritative, the
// persisted map would stay stale while the DOM had already toggled. The two
// would then disagree, and renderMain()'s restore pass -- which assigns
// d.open from the state it captured before its innerHTML write -- would flip
// the element back. That assignment fires another toggle event, which calls
// strategySectionToggle again, which fails to persist again: an unbounded
// render loop in exactly the environment the try/catch was added to tolerate.
// Reading through memory keeps the two in step whether or not the write lands.
let strategyOpenCache = null;

export function strategySectionOpenMap() {
  if (strategyOpenCache) return strategyOpenCache;
  let parsed = null;
  try {
    const raw = localStorage.getItem(STRATEGY_OPEN_STORAGE_KEY);
    parsed = raw ? JSON.parse(raw) : null;
  } catch (_e) {}
  strategyOpenCache = parsed && typeof parsed === "object" ? parsed : {};
  return strategyOpenCache;
}

// Drops the in-memory mirror so the next read re-hydrates from storage. Exists
// for tests, which swap the localStorage stub between cases and would
// otherwise see the previous case's state through the cache.
export function strategySectionResetOpenCache() {
  strategyOpenCache = null;
}

// Called from the <details> ontoggle handler. Update state FIRST, then
// re-render: renderMain() captures every <details> open-state before its
// innerHTML write and restores it after (keyed by data-dkey -- see _dKey in
// dashboard.js), so the state this reads must already be current by the time
// the re-render runs. Otherwise a section comes back open while still holding
// the collapsed stub body.
export function strategySectionSetOpen(key, open) {
  const map = strategySectionOpenMap();
  if (map[key] === !!open) return false;
  map[key] = !!open;
  try {
    localStorage.setItem(STRATEGY_OPEN_STORAGE_KEY, JSON.stringify(map));
  } catch (_e) {}
  return true;
}

export function strategySectionToggle(key, open) {
  // A toggle that changes nothing must not re-render. Besides being wasted
  // work, this is the second guard against re-entry: renderMain()'s restore
  // pass can fire a toggle event of its own, and without this it would call
  // back in here on every render.
  if (!strategySectionSetOpen(key, open)) return;
  renderMain();
}

// #330 §5.2/§5.3 (W12): the generalized "Collapsed with a note" off-state.
// Registry-driven from ONE source -- planModuleTaxonomy(), which already
// carries gate_kind/gate_ref/gate_enable_label per module (W9 added these for
// the Plan Features plan-flag rows) -- rather than branching on the
// mechanism at each call site the way strategySectionGatedNote() used to
// (module_toggle and plan_flag are now read the same way here; a future gate
// kind needs a new catalog declaration, not a new branch in this function).
// §5.1's "offer the switch inline, because the user who is reading that note
// has already decided": both gate kinds get a real inline "Turn on" control,
// not just a link to go decide somewhere else.
//
// `key` is the module's catalog key. `opts.title` overrides the taxonomy
// name (callers often show a friendlier in-context label than CATALOG.name);
// `opts.rows`, when given, are the plan rows this note stands in for, so the
// note can say how many the household already entered -- §5.2's invariant
// text: "the note says how many rows are affected". `opts.gateKind`/
// `opts.gateRef`/`opts.gateEnableLabel`/`opts.destStep` let a caller that
// already resolved the gate (strategySection(), via a legacy step id and
// moduleGates) pass that declaration straight through instead of paying for
// a second read of the same fact from planModuleTaxonomy() -- both
// ultimately come from the same catalog fields, so a caller that only has
// the module key (every off-page fix below) still gets identical behavior
// falling back to the taxonomy.
// Item #330 (data-conditional auto-off): a feature that switches itself off at a build while it
// has no data (catalog auto_off_without_data) is not mentioned on any screen but Plan Features (and
// the nav Features popover, its other switch) while it is off: no page, section, note or "Turn on"
// hint. Its entered data is kept; turning it on brings every screen back.
export function featureHiddenWhileOff(key) {
  if (typeof planModuleTaxonomy !== "function") return false; // no plan loaded (or a test harness)
  const meta = (planModuleTaxonomy().modules || {})[key] || {};
  return !!meta.auto_off_without_data && !optionalFunctionEnabled(key);
}

// The warning shown when such a feature is turned on (the catalog's AUTO_OFF_WARNING), or "".
export function autoOffWarning(key) {
  if (typeof planModuleTaxonomy !== "function") return "";
  const tax = planModuleTaxonomy();
  const meta = (tax.modules || {})[key] || {};
  if (!meta.auto_off_without_data || !tax.auto_off_warning) return "";
  return String(tax.auto_off_warning).replace("{name}", meta.name || key);
}

export function featureGatedNote(key, opts = {}) {
  if (featureHiddenWhileOff(key)) return "";
  const meta = (planModuleTaxonomy().modules || {})[key] || {};
  const title = opts.title || meta.name || key;
  const n = opts.rows ? enteredRowCount(opts.rows) : 0;
  const countNote = (n ? ` ${offRowsLabel(n)}.` : "") + (engineIgnoredWarning(meta) ? ` ${engineIgnoredWarning(meta)}` : "");
  // Every optional feature's switch lives on Plan Features only -- no inline
  // switch here, just the one link.
  const action = `<a href="#" data-on-click="navigateTo('optional_functions');return false">Turn it on in Plan Features</a>`;
  return `<div class="section-note">${esc(title)} is off.${countNote} ${action}.</div>`;
}

// Resolves a legacy dashboard-step id (strategySection()'s own `gate`
// contract, unchanged -- see test_strategy_workspace_module_gating.py) to the
// module key and gate declaration that gates it, straight from
// moduleGates -- the same server payload stepGatedByOptionalModule() itself
// reads -- so featureGatedNote() can be driven by identity rather than by
// the step id string.
function gateDescriptorForStep(stepId) {
  const flagGate = (moduleGates.flag_gates || {})[stepId];
  if (flagGate)
    return {
      key: flagGate.key,
      gateKind: "plan_flag",
      gateRef: flagGate.ref,
      gateEnableLabel: flagGate.enable_label,
      // A plan flag's own page IS the step it gates (that's why it has a
      // dashboard_step at all) -- unlike a module toggle, whose switch lives
      // on Plan Features, not on the step it hides.
      destStep: stepId,
    };
  const key = (moduleGates.step_gates || {})[stepId] || (stepId === "harvesting" ? "tax_loss_harvesting" : null);
  return key ? { key, gateKind: "module_toggle" } : { key: null };
}

// One collapsible section. bodyFn is called ONLY when the section is open:
// renderMain() re-renders the whole tree on every field edit, and
// renderAllocationRecommendation() alone emits seven sub-panels, so eager
// bodies would multiply per-keystroke cost on the heaviest screen in the app.
// `offBodyFn`, when given, replaces the generic featureGatedNote() off-state
// (Next Housing Move's, which lists its kept-but-unapplied values instead).
export function strategySection(key, title, bodyFn, gateStepId, defaultOpen, offBodyFn) {
  // An explicit stored value is the reader's own choice and always wins.
  // defaultOpen only applies before they have expressed one.
  const stored = strategySectionOpenMap()[key];
  const open = stored === undefined ? !!defaultOpen : stored === true;
  const gated = gateStepId ? stepGatedByOptionalModule(gateStepId) : false;
  const body = gated
    ? offBodyFn
      ? offBodyFn()
      : (() => {
        const gd = gateDescriptorForStep(gateStepId);
        return featureGatedNote(gd.key, { ...gd, title });
      })()
    : open
      ? bodyFn()
      : "";
  return `<details class="strategy-section" data-dkey="strategy:${esc(key)}"${open ? " open" : ""} data-on-toggle="strategySectionToggle('${escJs(key)}',this.open)"><summary class="section-header">${esc(title)}</summary><div class="section-body">${body}</div></details>`;
}

// A screen is a list of section descriptors rendered in order. The first
// section the reader can actually USE defaults to open on a first visit, so
// landing on a screen shows content instead of a stack of collapsed bars.
// Skipping gated-off sections matters on Stress Test, every one of whose
// sections is module-gated: defaulting a gated one open would greet a reader
// who has that module off with an enable-note and everything else collapsed.
// (Optimize was the original example, via its Roth Conversion section; W13
// moved that one to the Taxes nav group.)
export function renderStrategyScreen(sections) {
  const firstUsable = sections.find(
    (s) => !(s.gate && stepGatedByOptionalModule(s.gate)),
  );
  const defaultKey = firstUsable ? firstUsable.key : null;
  return sections
    .map((s) =>
      strategySection(s.key, s.title, s.body, s.gate, s.key === defaultKey, s.offBody),
    )
    .join("");
}

// #329 §3.3 (W9): hsaWithdrawalPolicyBlock/taxLossHarvestingBlock/
// gainHarvestBlock/withdrawalMiscBlock moved here from dashboard.js (the
// frontend size ratchet -- see tests/test_frontend_size_ratchet.py -- only
// allows growth there by taking an equal number of lines out). Each is one
// row-filtering concept lifted unchanged from what
// dashboard.js's renderWithdrawalStrategy() (the Spending workspace's
// "Withdrawal Order" tab) already rendered inline, so Optimize's new HSA
// Drawdown / Withdrawal Sequencing / Harvesting sections below reuse the
// exact same filters and markup rather than duplicating them. #338 W-C (C4):
// that tab and renderWithdrawalStrategy() are gone; these sections are the
// only home for its rows (tests/frontend/withdrawal_order_parity.test.mjs).
// #329 §4.7 (W10b): standalone accessor for the HSA drawdown mode, mirroring
// rothPolicyValue()/irmaaModeValue()'s pattern in dashboard_decomp_
// allocation_optimizer.js. dashboard_source_truth_banners.js's live-
// optimizer disclosure reads this to decide whether the mode row is live
// optimizer output, independent of hsaWithdrawalPolicyBlock()'s own
// pre-filtered `hsa` lookup below.
export function hsaWithdrawalModeValue() {
  const r = rowByNormLabel("hsa_withdrawal_mode");
  return String(r ? valOf(r) : "spend_as_needed")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_");
}

export function hsaWithdrawalPolicyBlock(other) {
  const hsa = other.filter(
    (r) => r.section === "HSA Policy" && r.subsection === "Withdrawals",
  );
  if (!hsa.length) return "";
  const modeRow = hsa.find((r) => norm(r.label) === "hsa_withdrawal_mode");
  const mode = String(modeRow ? valOf(modeRow) : "spend_as_needed")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_");
  let visible = modeRow ? [modeRow] : [];
  if (mode === "annual_pct" || mode === "annual_percent")
    visible = visible.concat(
      hsa.filter((r) =>
        [
          "hsa_withdrawal_pct",
          "hsa_withdrawal_start_year",
          "hsa_withdrawal_end_year",
        ].includes(norm(r.label)),
      ),
    );
  else if (mode === "smooth_window" || mode === "window")
    visible = visible.concat(
      hsa.filter((r) =>
        [
          "hsa_withdrawal_start_year",
          "hsa_withdrawal_end_year",
          "withdrawal_window",
        ].includes(norm(r.label)),
      ),
    );
  else if (mode === "optimize")
    visible = visible.concat(hsaOptimizeVisibleRows(hsa));
  else
    visible = visible.concat(
      hsa.filter(
        (r) =>
          ![
            "hsa_withdrawal_pct",
            "hsa_withdrawal_start_year",
            "hsa_withdrawal_end_year",
            "withdrawal_window",
            "hsa_consume_by",
            "hsa_min_ending_balance",
          ].includes(norm(r.label)) && r !== modeRow,
      ),
    );
  return `<details data-help-section="strategy_optimize.hsa_policy"><summary>HSA withdrawal policy</summary><div class="field-list"><div>${window.RPHelp?.sectionButtonHtml("strategy_optimize.hsa_policy") || ""}</div>${sortRowsByDependency(visible).map(fieldHtml).join("")}</div></details>`;
}
export function taxLossHarvestingBlock(other) {
  const tlh = other.filter(
    (r) =>
      r.section === "Withdrawal Policy" &&
      r.subsection === "Tax-Loss Harvesting",
  );
  if (!tlh.length) return "";
  return `<details data-help-section="strategy_optimize.tax_loss_harvesting"><summary>Tax Loss Harvesting</summary><div class="field-list">${sortRowsByDependency(tlh).map(fieldHtml).join("")}</div></details>`;
}
// #277: Gain Harvest gets its own collapsible section, on par with TLH.
export function gainHarvestBlock(other) {
  const gainHarvest = other.filter(
    (r) => r.section === "Withdrawal Policy" && r.subsection === "Gain Harvesting",
  );
  if (!gainHarvest.length) return "";
  return `<details data-help-section="strategy_optimize.gain_harvest"><summary>Gain Harvest</summary><div class="field-list">${sortRowsByDependency(gainHarvest).map(fieldHtml).join("")}</div></details>`;
}
export function withdrawalMiscBlock(other) {
  const misc = other.filter(
    (r) =>
      !(r.section === "HSA Policy" && r.subsection === "Withdrawals") &&
      !(
        r.section === "Withdrawal Policy" &&
        r.subsection === "Tax-Loss Harvesting"
      ) &&
      !(
        r.section === "Withdrawal Policy" &&
        r.subsection === "Gain Harvesting"
      ),
  );
  if (!misc.length) return "";
  return `<details data-help-section="strategy_optimize.funding_rollover"><summary>Other funding and rollover settings</summary><div class="field-list">${sortRowsByDependency(misc).map(fieldHtml).join("")}</div></details>`;
}

// #329 §3.3 (W9): Social Security has no page of its own -- its claiming-age
// rows live on the "SS, Pensions & Annuities" step (income_retirement)
// alongside pensions/annuities. This filters to the Social Security rows
// only, matching rowsForStep("income_retirement")'s own
// `sec === "Social Security"` half exactly, and links out for the rest
// (pensions/annuities) rather than duplicating them here.
function socialSecurityOptimizePanelHtml() {
  const rows = rowsForStep("income_retirement").filter(
    (r) => r.section === "Social Security",
  );
  if (!rows.length)
    return '<div class="field-list"><p class="small" data-kind="state">No Social Security rows found.</p></div>';
  return `<div class="field-list" data-help-section="strategy_optimize.social_security">${sortRowsByDependency(rows).map(fieldHtml).join("")}</div>`;
}

// Section registry (data only): the one list of Optimize and Planning Workbench sections' key, title and gate.
// The renderers below take key/title/gate from here via sectionMeta(), and the left-nav Features popover reads it
// (gate null = always on), so the two cannot drift apart.
export const STRATEGY_SECTION_REGISTRY = [
  { stepId: "strategy_optimize", key: "hsa_drawdown", title: "HSA Drawdown", gate: "hsa_drawdown" },
  { stepId: "strategy_optimize", key: "asset_allocation", title: "Asset Allocation", gate: null },
  { stepId: "strategy_optimize", key: "withdrawal_sequencing", title: "Withdrawal Sequencing", gate: "withdrawal_sequencing" },
  { stepId: "strategy_optimize", key: "social_security", title: "Social Security", gate: "social_security" },
  { stepId: "strategy_optimize", key: "housing", title: "Next Housing Move", gate: "housing_location_search" },
  { stepId: "strategy_optimize", key: "harvesting", title: "Harvesting", gate: "harvesting" },
  { stepId: "strategy_workbench", key: "levers", title: "Strategy Levers", gate: null },
  { stepId: "strategy_workbench", key: "change_sets", title: "Change Set Builder", gate: null },
  { stepId: "strategy_workbench", key: "comparison", title: "Unified Comparison Matrix", gate: null },
  { stepId: "strategy_workbench", key: "decision", title: "Decision", gate: null },
  { stepId: "strategy_workbench", key: "saved_cases", title: "Saved Scenarios", gate: null },
];
function sectionMeta(stepId, key) {
  const r = STRATEGY_SECTION_REGISTRY.find((x) => x.stepId === stepId && x.key === key);
  return { key: r.key, title: r.title, gate: r.gate };
}

export function renderStrategyOptimize() {
  return renderStrategyScreen([
    // #330 P8 / Q6 (W13): Roth Conversion and Charitable Giving left this
    // screen for the Taxes nav group -- both are TAXES-domain features with
    // a page of their own, and Optimize is a *kind* grouping (§4.1) that the
    // left nav no longer has to stand in for now that the domain group
    // exists. Same move W9 made for HELOC, and for the same reason. What
    // stays here is what has no page of its own (HSA Drawdown, Withdrawal
    // Sequencing, Social Security, Harvesting) or is not tax-domain (Asset
    // Allocation, Next Housing Move).
    // #329 §3.3 (W9): "add" -- was reachable only by setting a mode field on
    // Other Assets & Debts, with no visible consequence. Reuses the
    // exact HSA-withdrawal-policy block the Spending workspace's Withdrawal
    // Order tab already renders (dashboard.js's hsaWithdrawalPolicyBlock()),
    // not a new renderer.
    {
      ...sectionMeta("strategy_optimize", "hsa_drawdown"),
      body: () => {
        const html = hsaWithdrawalPolicyBlock(withdrawalOtherRows());
        return (
          html ||
          '<div class="field-list"><p class="small" data-kind="state">No HSA withdrawal policy rows — configure HSA on Other Assets & Debts.</p></div>'
        );
      },
    },
    {
      ...sectionMeta("strategy_optimize", "asset_allocation"),
      body: () =>
        analysisFrame(renderAllocationRecommendation(), "strategy") +
        `<details class="decide-embed-sub" open><summary>Allocation policy settings</summary>${renderAllocationPolicy()}</details>`,
    },
    // #329 §1.2/§3.3 (W9): "hidden → restore". Reuses the withdrawal-order
    // table and the misc funding/rollover settings the Withdrawal Order tab
    // already renders.
    {
      ...sectionMeta("strategy_optimize", "withdrawal_sequencing"),
      body: () => {
        const other = withdrawalOtherRows();
        return renderWithdrawalOrderTable() + withdrawalMiscBlock(other);
      },
    },
    {
      ...sectionMeta("strategy_optimize", "social_security"),
      body: () => socialSecurityOptimizePanelHtml(),
    },
    {
      ...sectionMeta("strategy_optimize", "housing"),
      // #330 §3.2's "the UI panel is hidden" for Housing "Where to live",
      // now that the module exists to gate on. Collapsed-with-note, not
      // Hidden: see 2026-09-23-housing-location-search-catalog-notes.md.
      // Not analysisFrame-wrapped, unlike its siblings above: this is a
      // self-contained search tool with its own Run button and results
      // table, not a "set inputs, preview impact against the baseline"
      // planning-lever workflow -- analysisFrame's "Preview impact
      // (Planning overview)" footer would not apply to it. Matches
      // "Strategy Levers" (renderStrategyScenarios below), the other
      // non-lever tab in this file.
      // #338 W-E: the section owns the housing plan inputs too (sale, next
      // steps, residency over time). Off, the engine ignores them; the note
      // lists them and links to Plan Features -- no inline switch.
      offBody: () =>
        nextHousingMoveOffNoteHtml(rowsForStep("spending_mortgage_events")),
      body: () =>
        nextHousingMoveInputsHtml(rowsForStep("spending_mortgage_events")) +
        renderHousingOptimizePanelHtml(),
    },
    // #329 §3.3 (W9): "add, as one panel" -- TLH and Gain Harvest together,
    // reusing the Withdrawal Order tab's own two blocks.
    {
      ...sectionMeta("strategy_optimize", "harvesting"),
      body: () => {
        const other = withdrawalOtherRows();
        const html = taxLossHarvestingBlock(other) + gainHarvestBlock(other);
        return (
          html ||
          '<div class="field-list"><p class="small" data-kind="state">No harvesting rows configured.</p></div>'
        );
      },
    },
    // #329 O11 / #330 §4.3 (W9): HELOC moved to Assets & Protection -- a
    // liability held against an asset, not an optimizer. Its own nav step
    // (heloc_strategy) renders the same renderHelocOptimizePanel() body it
    // always did; it is no longer embedded here.
  ]);
}

export function renderStrategyStress() {
  const sections = [
    {
      key: "monte_carlo",
      title: "Monte Carlo",
      gate: "monte_carlo_options",
      body: () => analysisFrame(renderMonteCarloOptions(), "stress"),
    },
    {
      key: "survivor",
      title: "Survivor",
      gate: "survivor_stress",
      body: () => analysisFrame(renderSurvivorStress(), "stress"),
    },
    {
      key: "ltc",
      title: "Long-Term Care",
      gate: "ltc_stress",
      body: () => analysisFrame(renderLtcStress(), "stress"),
    },
    {
      key: "divorce",
      title: "Divorce Planning",
      gate: "divorce_options",
      body: () => analysisFrame(renderDivorceOptions(), "stress"),
    },
  ];
  // Divorce Planning, unlike its Monte Carlo/Survivor/LTC siblings above,
  // should not appear at all -- not even as a collapsed "enable it here"
  // stub -- when the Divorce/QDRO optional module is off.
  return renderStrategyScreen(
    sections.filter(
      (s) => s.key !== "divorce" || !stepGatedByOptionalModule(s.gate),
    ),
  );
}

export function renderStrategyScenarios() {
  return renderStrategyScreen([
    {
      key: "change_sets",
      title: "Scenario Change Sets",
      gate: "scenarios",
      body: () => analysisFrame(renderScenarios(), "strategy"),
    },
  ]);
}

export function renderStrategyWorkbench() {
  const W = window.RetirementPlanningWorkbench;
  const ctx = planningWorkbenchContext();
  const cases = W.readAll();
  const active =
    cases.find((c) => c.case_id === W.activeId()) ||
    cases.find((c) => !c.archived) ||
    null;
  return (
    '<div class="workbench-model" data-help-section="strategy_workbench.model"><h3 class="group-title">Planning Workbench model ' + (window.RPHelp ? window.RPHelp.sectionButtonHtml("strategy_workbench.model") : "") + '</h3></div>' +
    renderStrategyScreen([
      {
        ...sectionMeta("strategy_workbench", "levers"),
        body: () => renderPlanningLevers(),
      },
      {
        ...sectionMeta("strategy_workbench", "change_sets"),
        body: () =>
          W.sourceButtons() +
          "<h4>Currently staged manual edits</h4>" +
          W.overrideTable(ctx, W.currentManualOverrideItems(ctx), "No unsaved field edits are currently staged."),
      },
      {
        ...sectionMeta("strategy_workbench", "comparison"),
        body: () => W.matrixHtml(ctx, cases),
      },
      {
        ...sectionMeta("strategy_workbench", "decision"),
        body: () =>
          W.forwardLookingHtml(ctx) +
          '<div class="feature-grid">' +
          W.stressSelectorHtml(ctx, cases) +
          '<div class="feature-card" data-help-section="strategy_workbench.decision_panel"><h3>Decision panel</h3>' +
          (active
            ? `<p><b>Selected:</b> ${esc(active.name)}</p><div class="pane-actions"><button class="btn primary" type="button" data-on-click="planningCaseAdopt('${escJs(active.case_id)}')">Adopt via source pages</button><button class="btn" type="button" data-step-id="build_impact">View impact</button><button class="btn" type="button" data-on-click="planningCaseArchive('${escJs(active.case_id)}')">Archive/no action</button></div>`
            : '<p class="small" data-kind="state">Select or create a case to make a decision.</p>') +
          "</div></div>",
      },
      {
        ...sectionMeta("strategy_workbench", "saved_cases"),
        body: () => W.cardsHtml(ctx, cases, active),
      },
    ])
  );
}

// Every export above is also on window for callers that still use bare globals (W3-02 removes entries as
// callers move to import). The markup reaches actions through the action registry at the end of the file.
if (typeof window !== "undefined") Object.assign(window, {
  strategySectionResetOpenCache,
  strategySectionSetOpen,
  strategySectionToggle,
  featureGatedNote,
  strategySection,
  renderStrategyScreen,
  renderStrategyOptimize,
  renderStrategyStress,
  renderStrategyScenarios,
  renderStrategyWorkbench,
  hsaWithdrawalPolicyBlock,
  hsaWithdrawalModeValue,
  taxLossHarvestingBlock,
  gainHarvestBlock,
  withdrawalMiscBlock,
});
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { strategySectionToggle, navigateTo: (...a) => window.navigateTo(...a),
  planningCaseAdopt: (...a) => window.planningCaseAdopt(...a), planningCaseArchive: (...a) => window.planningCaseArchive(...a) });
