// v11 other asset display ordering: {'Note Receivable':0,'HSA':1,'DAF':2,'529 Plans':3}
// Dashboard extraction markers for no-build dashboard tests:
// Extracted reports_ui.js retains branch marker: if(sheet.kind==='chart_dashboard'&&Array.isArray(sheet.charts)).
// Extracted navigation/reports marker: data-detail-sheet.
// Extraction markers retained after modularization: planning_case_v1 browser-local store; window.setDetailedResultsNavOpen=setDetailedResultsNavOpen; Search this page...
// Frontend module ownership markers: planning_workbench_ui.js owns retirement.planning_case_v1; reports_ui.js renders setDetailedResultsNavOpen(this.open); Planning cases never mutate the saved plan automatically.
// reports_ui.js owns (Phase 3 extraction): DETAIL_MONEY_TERMS; detailCurrencyK; detailHeaderRowIndex; renderChartDashboardSheet; Column groups; function detailLabelForColumn; function detailGroupLabel; Years ${first}–${last}; detailIdentifierRowIndex; detail-super-head; has-super-head; detailCleanSectionTitle
// Earned Income End Year; lbl!=='earned_income_last_year'
// YTD Accounts & Sources save to the local database; CSV remains an import/export adapter
let csrfToken = "";
window.__retirementCsrfToken = csrfToken;
/* Retirement Planner dashboard behavior.
   First-class static asset loaded by the dashboard shell. */
// Left-nav structure (2026-11-04 redesign): eight headings; STEPS array order is nav order
// (renderSteps groups contiguous runs of the same `group`). Group/step homes are identical in
// Set up and Maintain modes; only emphasis changes (see dashboard_decomp_nav_features.js).
const STEPS = [
  {
    id: "start",
    group: "Plan Status",
    title: "Plan Status",
  },
  {
    id: "household_people",
    group: "Household & Cash Flow",
    title: "Household & People",
  },
  {
    id: "income_work",
    group: "Household & Cash Flow",
    title: "Work Income",
    helpLink: { id: "roth_conversion", label: "Open Taxes → Roth Conversion" },
  },
  {
    id: "income_retirement",
    group: "Household & Cash Flow",
    title: "Social Security & Pensions",
    helpLink: { id: "roth_conversion", label: "Open Taxes → Roth Conversion (Asset Allocation is on Analyze → Optimize)" },
  },
  {
    id: "spending_core",
    group: "Household & Cash Flow",
    title: "Spending Model",
  },
  {
    id: "cash_accounts",
    group: "Accounts & Property",
    title: "Checking & Savings",
  },
  {
    id: "holdings",
    group: "Accounts & Property",
    title: "Investment Holdings",
  },
  // WP12.6: Rental Properties; gated by rental_property_income.
  {
    id: "rental_properties",
    group: "Accounts & Property",
    title: "Rental Properties",
  },
  // #338 W-E: HELOC is a liability held against an asset; gated by its own plan flag (heloc_enabled).
  {
    id: "heloc_strategy",
    group: "Accounts & Property",
    title: "Home Equity Line",
  },
  {
    id: "assets_special",
    group: "Accounts & Property",
    title: "Other Assets & Debts",
  },
  {
    id: "assets_home_cash",
    group: "Accounts & Property",
    title: "Cash Reserves",
  },
  // #330 P8 / Q6 (W13): no page of its own -- a second way in to rows that live on Other Assets.
  {
    id: "family_business",
    group: "Accounts & Property",
    title: "529 & Equity Compensation",
  },
  {
    id: "annuity_death_benefits",
    group: "Protection & Legacy",
    title: "Insurance",
  },
  {
    id: "estate",
    group: "Protection & Legacy",
    title: "Estate Inputs",
  },
  {
    id: "account_tax_basis",
    group: "Taxes",
    title: "Account Tax Basis",
  },
  {
    id: "roth_conversion",
    group: "Taxes",
    title: "Roth Conversion",
  },
  // `charitable_giving`'s domain is TAXES; its page also holds the DAF and QCD plan-flag rows.
  {
    id: "entity_charitable",
    group: "Taxes",
    title: "Charitable Giving",
  },
  {
    id: "strategy_optimize",
    group: "Analyze",
    title: "Optimize",
  },
  {
    id: "strategy_stress",
    group: "Analyze",
    title: "Stress Test",
  },
  {
    id: "strategy_scenarios",
    group: "Analyze",
    title: "Scenarios",
  },
  {
    id: "strategy_workbench",
    group: "Analyze",
    title: "Planning Workbench",
  },
  {
    id: "reports_and_review",
    group: "Analyze",
    title: "Build & Results",
  },
  {
    id: "detailed_results",
    group: "Analyze",
    title: "Results",
    hidden: true,
  },
  {
    id: "actual_spending",
    group: "Track & Reconcile",
    title: "Actual Spending",
  },
  {
    id: "monarch_reconciliation",
    group: "Track & Reconcile",
    title: "Account Reconciliation",
  },
  {
    id: "sales_ledger",
    group: "Track & Reconcile",
    title: "Investment Sales Ledger",
  },
  {
    id: "year_end",
    group: "Track & Reconcile",
    title: "Year-End Transition",
  },
  {
    id: "optional_functions",
    group: "Settings",
    title: "Plan Features",
  },
  {
    id: "economic_tax_assumptions",
    group: "Settings",
    title: "Economic & Tax Assumptions",
  },
  {
    id: "all_assumptions",
    group: "Settings",
    title: "Find a Field",
  },
  {
    id: "workbook_formatting",
    group: "Settings",
    title: "Workbook Formatting",
  },
  {
    id: "system_configuration",
    group: "Settings",
    title: "Data & Backups",
  },
];
// The nav one-liner is the page's help summary (help_registry.js HELP_PAGES), not stored on STEPS.
STEPS.forEach((st) =>
  Object.defineProperty(st, "desc", { get: () => window.RPHelp?.summary(st.id) || "", enumerable: true }),
);
let navSearchText = "";
let searchScope = "nav";
function stepSearchText(s) {
  let text = [s.id, s.group, s.title, s.desc].join(" ");
  try {
    const rs = rowsForStep(s.id) || [];
    text +=
      " " +
      rs
        .map((r) =>
          [r.section, r.subsection, r.label, r.notes, r.units].join(" "),
        )
        .join(" ");
  } catch (_e) {}
  return text.toLowerCase();
}

// ACRONYMS/ACRONYM_DEFINITIONS moved to dashboard_decomp_row_model.js: their
// only consumers (formatAcronyms/acronymDefinitionsHtml/titleWord) live
// there now. That module's <script> tag loads before this one, so bare
// references here (e.g. loadCanonicalGlossary()'s Object.assign below)
// still resolve via the window bridge -- same fallthrough every other
// cross-module function call in this file already relies on.
const TERM_NOTES = {
  "Monte Carlo": "(repeated random simulation)",
  "terminal net worth": "(projected final portfolio value)",
  "Terminal net worth": "(projected final portfolio value)",
  "Terminal Net Worth": "(projected final portfolio value)",
  "Monte Carlo success":
    "(percentage of simulated scenarios where the plan stays solvent -- conditional on the modelled spending cuts, not funded-as-asked spending, when a non-fixed-real spending policy is active)",
  "probability of success":
    "(percentage of simulated scenarios where the plan stays solvent -- conditional on the modelled spending cuts, not funded-as-asked spending, when a non-fixed-real spending policy is active)",
  "advisor-ready": "(built with the slower, more precise settings meant for a final review, not a quick draft)",
};
function addParentheticals(text) {
  let out = String(text || "");
  Object.entries(TERM_NOTES).forEach(([term, note]) => {
    const re = new RegExp(
      "(?<![A-Za-z\(])" +
        term.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") +
        "(?![A-Za-z\(])",
    );
    out = out.replace(re, term + " " + note);
  });
  return out;
}

// Local backups (status/policy state, controls HTML, save/run/refresh) moved
// to dashboard_decomp_local_backups.js (first modularization increment).
let apiBase = "",
  appReady = false,
  rows = [],
  moduleStatus = {},
  // §7.4 + §5.3: server-computed {step_gates, section_gates, flag_gates} from
  // module_catalog, replacing hand-maintained gating chains.
  moduleGates = { step_gates: {}, section_gates: {}, flag_gates: {} },
  liabilitiesText = "",
  liabilitiesChanged = false,
  dirty = new Map(),
  travelExtras = [],
  travelTypes = [],
  travelExtrasChanged = false,
  liquidityBuffers = [],
  liquidityChanged = false,
  forcedConversions = [],
  forcedConversionsChanged = false,
  forcedConversionAccounts = [],
  homeSaleSplits = [],
  homeSaleSplitsChanged = false,
  homeSaleSplitAccounts = [],
  residencySchedule = [],
  residencyScheduleChanged = false,
  estateStateOptions = [],
  planLoaded = false,
  demoModeActive = false,
  activeStep = "start",
  searchText = "",
  runtime = {},
  lastBuildOk = false,
  planSource = "Not loaded",
  appExiting = false,
  buildPreflight = null;
let inactiveEditReveals = new Set();
let ytdData = null,
  ytdTransactionsChanged = false,
  ytdAccountsChanged = false,
  ytdTxSearch = "",
  ytdTxSort = { field: "Date", dir: "desc" },
  ytdCategoryFilter = "",
  ytdAccountFilter = "",
  ytdTxPage = 0, ytdTxColsCollapsed = true;
const YTD_ACTUALS_PERIOD_LS_KEY = "retirement.ytd_actuals_period.v1";
let ytdActualsPeriod = readYtdActualsPeriod();
let taxonomyData = null,
  taxonomyFlat = {},
  taxonomyLoading = false,
  taxonomyError = "";
let taxFreshnessData = null,
  taxFreshnessLoading = false;
let spendingModelData = null,
  spendingModelLoading = false,
  spendingModelError = "";
let mappingRules = null,
  rulesChanged = false;
let taxBudget = {},
  taxBudgetChanged = false,
  taxBudgetLoaded = false;
let budgetLines = [],
  budgetLinesChanged = false,
  budgetLinesLoaded = false,
  budgetSectionMode = {},
  categoryBudgetMode = {},
  groupBudgetMode = {};
let ytdDuplicateGroups = null,
  ytdDuplicateSelected = new Set();
// Ticket 290: measured at 3000 transactions (a realistic full-year history),
// a 500-row page produced ~5,000 form-control DOM nodes for the transaction
// table alone (each row renders ~10 <input>/<select> elements, not plain
// text cells) and was a real, multi-second contributor to the renderMain()
// that builds this page. Lowered to 100 -- still several screens of rows
// before a planner needs "Next", and a direct, proportional cut to the
// dominant cost this ticket's own measurement identified, using pagination
// machinery that already existed rather than adding new code.
const YTD_TX_PAGE_SIZE = 100;
let detailedResultsData = null,
  detailedResultSheets = {},
  detailedResultsLoading = false,
  detailedResultSheetLoading = false,
  detailedResultSheetLoadingName = "",
  detailedResultsError = "",
  detailedResultSheetError = "",
  activeDetailedSheet = "",
  detailResultsSearchText = "",
  detailedResultSheetSeq = 0;
let detailedResultSheetInFlight = {},
  detailedResultsIndexInFlight = null;
let detailedResultsNavOpen = false;
try {
  detailedResultsNavOpen =
    window.localStorage &&
    window.localStorage.getItem("retirementDetailedResultsNavOpen") === "1";
} catch (e) {
  detailedResultsNavOpen = false;
}
let detailedResultsProgress = {
  active: false,
  pct: 0,
  phase: "",
  detail: "",
  startedAt: 0,
};
let detailedResultsProgressTimer = null;
let detailedColumnGroupsOpen = {};

function restoreWorkbookViewState() {
  try {
    var s = localStorage.getItem("wbSheet");
    if (s) activeDetailedSheet = s;
    var g = localStorage.getItem("wbGroups");
    if (g) detailedColumnGroupsOpen = JSON.parse(g) || {};
  } catch (_e) {}
}
let buildOverlayStartedAt = 0,
  buildOverlayTimer = null,
  buildOverlayDepth = 0,
  buildOverlayLastTitle = "",
  buildOverlayLastPct = 0;
let allocationPreview = null,
  allocationPreviewKey = "",
  allocationPreviewLoading = false,
  allocationPreviewError = "",
  allocationPreviewSeq = 0;
let buildProgressTicker = null;
let _smoothDelayTimer = null,
  _smoothIntervalTimer = null,
  _smoothStart = 0,
  _smoothFromPct = 0,
  _smoothCap = 82,
  _smoothSpeed = 22;
let sessionChanges = new Map(),
  sessionSpecialChanges = new Set(),
  lastBuildSummary = null,
  lastBuildCompare = null,
  sessionBaselineSummary = null,
  sessionBaselineCaptured = false;
let buildHistory = [];
const BUILD_HISTORY_MAX = 10;
const BUILD_HISTORY_LS_KEY = "buildHistory_v1";
// Bump whenever a field is added to (or removed from) an entry's `kpi` that
// the dials/suggestions panel require -- loadBuildHistory() drops any entry
// whose stored schemaVersion doesn't match, rather than rendering dials with
// missing/undefined values for entries saved before the field existed (the
// #309 problem: bumping this is now a one-line fix instead of writing a new
// bespoke filter predicate per field addition).
const BUILD_HISTORY_SCHEMA_VERSION = 2;
let planChatMessages = [];
var activePlanReportSection = "household";

let planningLeverInputs = {
  spendingCut: 10000,
  retireLaterYears: 1,
  largeExpenseCut: 25000,
  sCorpBenefit: 29000,
  rothTaxSavings: 50000,
  returnBps: 25,
  cashReserve: 50000,
  homeEquityBackstop: 250000,
  helocCredit: 200000,
  guardrailPct: 10,
  ltcCoverage: 250000,
};
// Build compare is session-only; populated after first successful build.
let _autoLoadPref = null; // null = not yet loaded from server; bool after first API check

function stepHelpLinkHtml(st) {
  if (!st || !st.helpLink) return "";
  return ` <a href="#" onclick="navigateTo('${st.helpLink.id}');return false">${esc(st.helpLink.label)}</a>`;
}
function pageHelp(title, meaning, connections, options, impact) {
  const acronyms = acronymDefinitionsHtml([
    title,
    meaning,
    connections,
    options,
    impact,
  ]);
  return `<div class="help-title">${esc(title)}</div><div class="help-body"><h3>What this page is for</h3><p>${esc(addParentheticals(meaning))}</p><h3>How the values work together</h3><p>${esc(addParentheticals(connections))}</p><h3>How to choose values</h3><p>${esc(addParentheticals(options))}</p><h3>Likely planning impact</h3><p>${esc(addParentheticals(impact))}</p>${acronyms}</div>`;
}
const SYSTEM_CONFIG_FIELD_HELP = {
  workbook_download: pageHelp(
    "Workbook download",
    "Controls the filename downloaded workbooks use — a configurable root name plus the date and time of the download.",
    "Filename sets the root text (e.g. \"Retirement Workbook\" becomes \"Retirement Workbook 20260910 1432.xlsx\"). Desktop download folder applies only to the desktop app — it saves the workbook there directly instead of a temp file; a plain browser tab always uses the browser's own download location.",
    "Set the filename root to something identifying (a household or advisor name) if you download for multiple households from the same install.",
    "No planning impact — this only changes the downloaded file's name and, for the desktop app, where it's saved.",
  ),
  local_backups: pageHelp(
    "Local backups",
    "Opt-in .rpx database backups with automatic retention, run opportunistically after Save Changes or a successful build; no background service is started.",
    "Cadence controls how often a backup is captured (daily or every build); retention controls how many backups are kept before the oldest is discarded.",
    "Enable automatic backups for ordinary households working over multiple sessions. Use Back up now before a risky bulk edit or import.",
    "No planning impact — backups protect saved data but do not change projections.",
  ),
  pricing_mode: pageHelp(
    "Pricing mode",
    "Checks live/cache/fallback pricing status, refreshes live quotes, and can freeze a saved price snapshot for reproducible advisor values.",
    "Refresh Prices pulls new quotes from live providers. Freeze latest prices locks the current snapshot so it stops changing between sessions; Unfreeze resumes normal pricing.",
    "Refresh Prices when the cache looks stale before a final build. Freeze prices only when you need the exact same holdings values to reproduce across multiple report runs.",
    "Different pricing modes change current market values used for account totals, allocation drift, and trade guidance — they do not change your saved cost basis or plan assumptions.",
  ),
  session_changes: pageHelp(
    "Session changes",
    "Lists the plan edits made during the current session, grouped by page, so you can review what changed before saving or building.",
    "This is a read-only log; it does not let you revert changes here — use Build Impact for compare-and-revert.",
    "Review this list before Save Changes if you want to confirm exactly what will be saved.",
    "No planning impact — this is a review log, not an input.",
  ),
  annualized_actuals: pageHelp(
    "Annualized actuals",
    "Overwrites every category's Annual Budget with its annualized current-year spend, and merges any new transaction categories into the taxonomy.",
    "This is a bulk, all-or-nothing overwrite across every tracking type — it cannot be applied to a single domain, group, or category, and there is no undo beyond restoring a backup. Categories touched are stamped with an 'Annualized actual' note. Groups left in Summary mode still project from their group-level override, so rewriting the per-category values under them will not change the projection until you switch the group back to Detail.",
    "Use it when seeding a brand-new plan from an imported transaction history, or when you want to re-baseline every budget against actual spending after a full year of data. Avoid it once budgets have been hand-tuned — take a backup first.",
    "Changes the year-one spending base for every category that receives a value, so it moves the projected spend base and everything downstream of it.",
  ),
  csv_backup: pageHelp(
    "CSV backup",
    "Exports a CSV backup of holdings, transactions, target allocations, and reference data for recovery or external review.",
    "This is separate from the automatic Local backups (.rpx); CSV backup produces plain files you can open, share, or archive outside the app.",
    "Export a CSV backup before a large bulk import or before making sweeping changes you might want to reference later.",
    "No planning impact — this only creates an export file.",
  ),
  system_config_console: pageHelp(
    "System configuration console",
    "Opens the separate administrator console for pricing providers, build timeout, tax constants, reference files, and diagnostics — settings that apply across every plan, not just the current household.",
    "This console edits application-level settings (stored per install), which is distinct from household plan fields edited on guided pages.",
    "Open this only for diagnostics, reference-table maintenance, or recovery. Use guided pages for ordinary plan edits.",
    "Changes made in the console can affect pricing, tax calculations, IRMAA thresholds, and build behavior for every plan — change one setting at a time and rebuild to confirm the effect.",
  ),
};
 // v11 local-only: no login/logout flow

function dismissMessage() {
  const el = document.getElementById("actionMessage");
  if (el) el.classList.add("hidden");
}

function stripUiLabelPrefix(text) {
  return String(text || "")
    .replace(/^[^/]{1,80}\s*\/\s*/, "")
    .trim();
}
// Subsection keys are storage identifiers (SN_Beneficiary, PC_Homeowner,
// DI_Group_Daniel, Grandchild_A_529, ISO_2023, buffer_1). They used to be
// printed verbatim as section headings; nothing internal belongs on screen.
// Specific families get real copy; anything unrecognized still gets the
// generic underscores-to-words treatment rather than leaking raw.
const GROUP_KEY_LABELS = {
  sn_beneficiary: "Special-Needs Beneficiary",
  sn_trust: "Special-Needs Trust",
  sn_able: "ABLE Account",
  sn_govbenefits: "Government Benefits",
  pc_homeowner: "Homeowners Policy",
  pc_auto: "Auto Policy",
  pc_umbrella: "Umbrella Policy",
  pc_targets: "Coverage Targets",
  di_scenario: "Disability Scenario",
  divorce_settlement: "Settlement",
  demo_divorce_settlement: "Settlement (Example)",
  divorce_alimony: "Alimony",
  divorce_health: "Health Coverage",
  divorce_property: "Property Division",
  family_checking: "Family Checking",
  business_checking: "Business Checking",
};
// A trailing person token (Life_Whole_Susan) is a first name captured when
// the row was created; show the household's current display name instead.
function personTokenLabel(token) {
  const raw = String(token || "").replace(/_/g, " ").trim();
  for (const n of [1, 2]) {
    const row = householdPersonRow(n, "name");
    const first = String(row ? valOf(row) : "").trim().split(/\s+/)[0];
    if (first && first.toLowerCase() === raw.toLowerCase()) return personDisplayName(n);
    if (new RegExp(`^member[ _]?${n}$`, "i").test(raw)) return personDisplayName(n);
  }
  return raw.split(" ").map(titleWord).join(" ");
}
function humanizeGroupKey(raw) {
  const s = String(raw || "").trim();
  // No underscore means it is already display copy ("Home", "529 Plan 1").
  if (!s || !/_/.test(s)) return s;
  const flat = s.toLowerCase();
  if (GROUP_KEY_LABELS[flat]) return GROUP_KEY_LABELS[flat];
  let m;
  if ((m = /^di_group_(.+)$/i.exec(s))) return `Group Disability — ${personTokenLabel(m[1])}`;
  if ((m = /^life_term_(.+)$/i.exec(s))) return `Term Life — ${personTokenLabel(m[1])}`;
  if ((m = /^life_whole_(.+)$/i.exec(s))) return `Whole Life — ${personTokenLabel(m[1])}`;
  if ((m = /^life_(\d+)$/i.exec(s))) return `Life Policy ${m[1]}`;
  if ((m = /^(iso|rsu|nso)_(\d{4})$/i.exec(s)))
    return `${m[1].toUpperCase()} Grant (${m[2]})`;
  if ((m = /^divorce_qdro_(.+)$/i.exec(s)))
    return `QDRO — ${accountDisplayLabel(m[1].replace(/member(\d)/i, "Member_$1_"))}`;
  if ((m = /^grandchild_([a-z])_529$/i.exec(s)))
    return `Grandchild ${m[1].toUpperCase()} — 529 Plan`;
  if ((m = /^grandchild_([a-z])_goal$/i.exec(s)))
    return `Grandchild ${m[1].toUpperCase()} — Education Goal`;
  if ((m = /^buffer_(\d+)$/i.exec(s))) return `Reserve Rule ${m[1]}`;
  if ((m = /^next_step_(\d+)$/i.exec(s))) return `Housing Step ${m[1]}`;
  if (/^member[ _][12][ _]/i.test(s)) return accountDisplayLabel(s);
  return s
    .replace(/_/g, " ")
    .split(" ")
    .filter(Boolean)
    .map(titleWord)
    .join(" ");
}

function fieldLabelNoteHtml(row) {
  const lbl = norm(row?.label);
  if (
    row &&
    row.section === "Wellness" &&
    row.subsection === "Medicare" &&
    [
      "part_b_base_premium_monthly",
      "part_d_base_premium_monthly",
      "part_g_base_premium_monthly",
    ].includes(lbl)
  )
    return ' <span class="field-label-note"><em>prior to IRMAA</em></span>';
  if (
    row &&
    row.section === "Wellness" &&
    row.subsection === "Pre-65 Bridge" &&
    lbl === "annual_premium_base_year"
  )
    return ' <span class="field-label-note"><em>Enter the total annual cost per person</em></span>';
  if (
    row &&
    row.section === "Income Streams" &&
    lbl === "dividend_rate" &&
    String(valOf(row) || "").trim()
  )
    return ' <span class="field-label-note" title="This stream has its own dividend rate, so editing the plan-wide Default Annuity Dividend Rate will not change it."><em>(override — ignores plan-wide default)</em></span>';
  return "";
}
// Display-only: rewrite "Member 1"/"Member 2"/"Husband"/"Wife" placeholder
// wording anywhere it appears inside a longer string (subsection labels,
// change-log context, help notes) into the household's configured nicknames.
// Also rewrites underscore-joined account-key tokens like "Husband_IRA" /
// "Member_1_IRA" into "Matt's IRA" form (choice-option lists in field notes
// use this compound form, e.g. "Husband_IRA | Husband_401k | Wife_IRA").

// fmtMoney lives in dashboard_shared_helpers.js (A13), loaded first.

// fmtPct lives in dashboard_shared_helpers.js (A13), loaded first.

function finiteOrNull(v) {
  if (v === undefined || v === null || v === "") return null;
  const n = Number(String(v).replace(/[^0-9.-]/g, ""));
  return Number.isFinite(n) ? n : null;
}

function deriveTotalRothConversions(summary) {
  summary = summary || {};
  return firstFinite(
    summary.total_roth_conversions,
    summary.total_roth_conversion,
    summary.roth_conversion_total,
    summary.roth_conversions_total,
    summary.total_conversions,
    summary.total_conversion,
    summary.lifetime_roth_conversions,
    summary.total_roth_conv,
  );
}

function summaryFromApiPayload(payload) {
  if (!payload) return {};
  return payload.kpi || payload.summary || payload || {};
}
function cloneSummary(summary) {
  try {
    return JSON.parse(JSON.stringify(summary || {}));
  } catch (e) {
    return Object.assign({}, summary || {});
  }
}
var chartCache = {};
var chartCacheSeq = 0;
function closeChartModal() {
  var modal = document.getElementById("chartModal");
  if (modal) closeStaticDialog(modal); // WI-502: also restores focus to the opener
  document.body.classList.remove("chart-modal-open");
}

function artifactHashFromPreflight(preflight, fileName) {
  const artifacts =
    (preflight && preflight.output_fingerprints) ||
    (preflight && preflight.snapshot && preflight.snapshot.artifacts) ||
    [];
  fileName = String(fileName || "").toLowerCase();
  const found = (artifacts || []).find(
    (a) => String(a.file || "").toLowerCase() === fileName,
  );
  return found && found.sha256 ? found.sha256 : "";
}

function rememberBuildCompare(compare, opts) {
  if (!compare) return;
  lastBuildCompare = compare;
  opts = opts || {};
  const after = compare.after || {};
  const atNw = deriveAfterTaxTerminalNw(after);
  const changes = compare.changes || [];
  const adminChanges = compare.admin_changes || [];
  const entry = {
    id: "bh_" + Date.now(),
    timestamp: Date.now(),
    label: opts.label || "Build " + new Date().toLocaleString(),
    isSnapshot: !!opts.isSnapshot,
    schemaVersion: BUILD_HISTORY_SCHEMA_VERSION,
    kpi: {
      inheritable_nw: Number.isFinite(atNw)
        ? atNw
        : Number.isFinite(after.terminal_nw)
          ? after.terminal_nw
          : null,
      lifetime_tax: Number.isFinite(after.lifetime_tax)
        ? after.lifetime_tax
        : null,
      lcv: Number.isFinite(after.lcv) ? after.lcv : null, eltr: Number.isFinite(after.eltr) ? after.eltr : null, mc_success: Number.isFinite(after.mc_success) ? after.mc_success : null,
      lcv_all_in_including_taxes: Number.isFinite(after.lcv_all_in_including_taxes) ? after.lcv_all_in_including_taxes : null,
      npv_future_taxes: Number.isFinite(after.npv_future_taxes) ? after.npv_future_taxes : null,
      terminal_nw_mc_p5: Number.isFinite(after.terminal_nw_mc_p5) ? after.terminal_nw_mc_p5 : null,
      eftr: Number.isFinite(after.eftr) ? after.eftr : null,
    },
    before: compare.before || {},
    after: compare.after || {},
    changes,
    admin_changes: adminChanges,
    qc: compare.qc || "",
    elapsed: compare.elapsed || "",
    provenance: compare.provenance || buildHistoryProvenance(),
  };
  loadBuildHistory();
  // A rebuild with no captured user/admin input changes since the last entry
  // is a no-op from the plan's perspective — skip cluttering history with a
  // duplicate row, unless this is the very first entry (nothing to compare
  // against yet) or an explicit user-taken snapshot.
  if (
    !opts.isSnapshot &&
    !changes.length &&
    !adminChanges.length &&
    buildHistory.length > 0
  )
    return;
  pushBuildHistoryEntry(entry);
}
async function takeBuildSnapshot() {
  if (!planLoaded) {
    showMessage("Open the local plan first.", "error");
    return;
  }
  const label = "Snapshot " + new Date().toLocaleString();
  const kpis = await fetchCurrentSummaryKpi();
  const atNw = deriveAfterTaxTerminalNw(kpis);
  const entry = {
    id: "bh_" + Date.now(),
    timestamp: Date.now(),
    label,
    isSnapshot: true,
    schemaVersion: BUILD_HISTORY_SCHEMA_VERSION,
    kpi: {
      inheritable_nw: Number.isFinite(atNw)
        ? atNw
        : Number.isFinite(kpis.terminal_nw)
          ? kpis.terminal_nw
          : null,
      lifetime_tax: Number.isFinite(kpis.lifetime_tax)
        ? kpis.lifetime_tax
        : null,
      lcv: Number.isFinite(kpis.lcv) ? kpis.lcv : null, eltr: Number.isFinite(kpis.eltr) ? kpis.eltr : null, mc_success: Number.isFinite(kpis.mc_success) ? kpis.mc_success : null,
      lcv_all_in_including_taxes: Number.isFinite(kpis.lcv_all_in_including_taxes) ? kpis.lcv_all_in_including_taxes : null,
      npv_future_taxes: Number.isFinite(kpis.npv_future_taxes) ? kpis.npv_future_taxes : null,
      terminal_nw_mc_p5: Number.isFinite(kpis.terminal_nw_mc_p5) ? kpis.terminal_nw_mc_p5 : null,
      eftr: Number.isFinite(kpis.eftr) ? kpis.eftr : null,
    },
    before: cloneSummary(kpis),
    after: cloneSummary(kpis),
    changes: capturedSessionChanges(),
    admin_changes: [],
    qc: "",
    elapsed: "",
    provenance: buildHistoryProvenance(),
  };
  pushBuildHistoryEntry(entry);
  renderMain();
  showMessage("Snapshot saved.");
}
function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}
function rowConfigValue(label, fallback = "") {
  const n = norm(label);
  const r = rows.find((x) => norm(x.label) === n);
  return r ? valOf(r) : fallback;
}
function changeKey(row) {
  return [row.section || "", row.subsection || "", row.label || ""].join(
    "\x1f",
  );
}
function changeImpactScope(row) {
  if (rowIsStressSellHomeInput(row))
    return "Scenario Analysis sheet only — not a base-plan Build Impact KPI";
  if (
    rowIsBaseHomeSaleInput(row) ||
    (row?.section === "Cashflow" && norm(row?.subsection) === "mortgage")
  )
    return "Base plan — should affect Build Impact when materially changed";
  return "";
}
const BUILD_IMPACT_SOURCE_STEP_IDS = [
  "household_people",
  "income_work",
  "income_retirement",
  "spending_core",
  "retirement_wellness",
  "spending_mortgage_events",
  "spending_travel",
  "spending_travel_extras",
  "ytd_transactions",
  "holdings",
  "assets_home_cash",
  "annuity_death_benefits",
  "assets_special", "account_tax_basis",
  "estate",
  "roth_conversion",
  "allocation_assets",
  "allocation_policy",
  "withdrawal_strategy",
  "state_residency",
  "heloc_strategy",
  "entity_charitable",
  "monte_carlo_options",
  "scenarios",
  "survivor_stress",
  "ltc_stress",
  "divorce_options",
  "economic_tax_assumptions",
  "optional_functions",
  "system_configuration",
];

function stepIdForRow(row) {
  return sourceStepForRow(row);
}
function noteSessionFieldChange(
  row,
  before,
  after,
  beforeStorage,
  afterStorage,
) {
  if (!row) return;
  const key = changeKey(row);
  const scope = changeImpactScope(row);
  const sourceStep = sourceStepForRow(row);
  const sourceTitle = stepTitleById(sourceStep);
  if (!sessionChanges.has(key)) {
    sessionChanges.set(key, {
      row_index: row.row_index,
      section: row.section || "",
      subsection: row.subsection || "",
      rawLabel: row.label || "",
      label: humanLabel(row.label, row),
      group: friendlyGroup(row),
      scope,
      sourceStep,
      sourceTitle,
      before: String(before ?? ""),
      after: String(after ?? ""),
      beforeStorage: String(beforeStorage ?? before ?? ""),
      afterStorage: String(afterStorage ?? after ?? ""),
    });
  } else {
    const rec = sessionChanges.get(key);
    rec.after = String(after ?? "");
    rec.afterStorage = String(afterStorage ?? after ?? "");
    rec.label = humanLabel(row.label, row);
    rec.group = friendlyGroup(row);
    rec.scope = scope;
    rec.sourceStep = sourceStep;
    rec.sourceTitle = sourceTitle;
    rec.row_index = row.row_index;
    rec.section = row.section || "";
    rec.subsection = row.subsection || "";
    rec.rawLabel = row.label || "";
  }
  const rec = sessionChanges.get(key);
  if (String(rec.beforeStorage) === String(rec.afterStorage))
    sessionChanges.delete(key);
}
function noteSpecialSessionChange(label) {
  sessionSpecialChanges.add(label);
}

// #274: "User input changes" and "Admin/config changes" used to be two
// separately-headed sections, which implied admin/config changes only ever
// happen from the Settings/admin pages -- not true elsewhere in the app.
// unifiedBuildChangeSummaryHtml() (dashboard_decomp_misc.js) merges both
// change lists into one "Source" column instead, and adminBuildChangeSummaryHtml
// (the old admin-only renderer) was removed as dead code once that was its
// only caller.

function parseDollarLike(v) {
  const n = Number(
    String(v ?? "")
      .replace(/[$,%]/g, "")
      .replace(/,/g, ""),
  );
  return Number.isFinite(n) ? n : 0;
}

function leverPctPoints(v) {
  return Math.max(-30, Math.min(30, Number(v) || 0));
}

// renderEntityCharitable (and its entityCharitableGatedRows DAF/QCD gating
// helper, #318) lives in dashboard_decomp_estate_insurance.js, alongside
// renderToggleRows' matching QTIP/Credit Shelter Trust pattern.

function chatMessageHtml(m) {
  const role = m.role === "user" ? "user" : "assistant";
  const label = role === "user" ? "You" : m.pending ? "Plan Chat" : "Plan Chat";
  const source = m.source
    ? `<div class="chat-source">Source: ${esc(m.source)}</div>`
    : "";
  return `<div class="chat-msg ${role}"><div class="chat-meta">${esc(label)}</div>${esc(m.content || "")}${source}</div>`;
}

function planningCaseNowIso() {
  return window.RetirementPlanningWorkbench.nowIso();
}
function normalizePlanningCaseSource(v) {
  return window.RetirementPlanningWorkbench.normalizeSource(v);
}
function normalizePlanningCaseRunType(v) {
  return window.RetirementPlanningWorkbench.normalizeRunType(v);
}
function planningCaseReadAll() {
  return window.RetirementPlanningWorkbench.readAll();
}
function planningCaseSaveAll(cases) {
  return window.RetirementPlanningWorkbench.saveAll(cases);
}
function planningCaseActiveId() {
  return window.RetirementPlanningWorkbench.activeId();
}
function setPlanningCaseActive(id) {
  return window.RetirementPlanningWorkbench.setActive(
    id,
    planningWorkbenchContext(),
  );
}
function planningCaseId() {
  return window.RetirementPlanningWorkbench.caseId();
}
function planningCaseMetricSummary() {
  return window.RetirementPlanningWorkbench.metricSummary(
    planningWorkbenchContext(),
  );
}
function planningCaseBaseSnapshotId() {
  return window.RetirementPlanningWorkbench.baseSnapshotId(
    planningWorkbenchContext(),
  );
}
function planningCaseOverrideFromRow(row, source, reason) {
  return window.RetirementPlanningWorkbench.overrideFromRow(
    planningWorkbenchContext(),
    row,
    source,
    reason,
  );
}
function planningCaseOverridesForSource(source) {
  return window.RetirementPlanningWorkbench.overridesForSource(
    planningWorkbenchContext(),
    source,
  );
}
function planningCaseCreate(source) {
  return window.RetirementPlanningWorkbench.createCase(
    planningWorkbenchContext(),
    source,
  );
}
function planningCaseDelete(id) {
  return window.RetirementPlanningWorkbench.deleteCase(
    planningWorkbenchContext(),
    id,
  );
}
function planningCaseArchive(id) {
  return window.RetirementPlanningWorkbench.archiveCase(
    planningWorkbenchContext(),
    id,
  );
}
function planningCaseAdopt(id) {
  return window.RetirementPlanningWorkbench.adoptCase(
    planningWorkbenchContext(),
    id,
  );
}
async function promotePlanningCase(id) {
  const c = planningCaseReadAll().find((x) => x.case_id === id);
  if (!c) {
    showMessage("Planning case not found.", "error");
    return;
  }
  const promotable = (c.overrides || []).filter((x) => x.row_index != null);
  if (!promotable.length) {
    showMessage(
      'This case has no promotable overrides — only manually captured field edits can be promoted directly. Use "Adopt via source pages" for other cases.',
      "warn",
    );
    return;
  }
  const lines = promotable
    .map(
      (x) =>
        "• " +
        (x.label || x.field || "Field") +
        ": " +
        String(x.before != null ? x.before : "(blank)") +
        " → " +
        String(x.after != null ? x.after : "(blank)"),
    )
    .join("\n");
  const promoteHtml =
    "<p>Apply <b>" +
    promotable.length +
    " change" +
    (promotable.length === 1 ? "" : "s") +
    "</b> from <b>" +
    esc(c.name) +
    '</b> to the active plan?</p><ul class="inapp-modal-list">' +
    promotable
      .map(
        (x) =>
          "<li>" +
          esc(
            (x.label || x.field || "Field") +
              ": " +
              (x.before != null ? x.before : "(blank)") +
              " → " +
              (x.after != null ? x.after : "(blank)"),
          ) +
          "</li>",
      )
      .join("") +
    "</ul><p>Save Changes, then rebuild to see the effect.</p>";
  if (
    !(await showInAppConfirm(promoteHtml, {
      title: "Promote to Plan",
      confirmLabel: "Promote",
      variant: "warn",
      bodyIsHtml: true,
    }))
  )
    return;
  let applied = 0;
  promotable.forEach(function (x) {
    const val = x.afterRaw != null ? x.afterRaw : x.after;
    if (val == null) return;
    editValue(x.row_index, val, null);
    applied++;
  });
  if (applied) {
    showMessage(
      '"' +
        c.name +
        '" promoted — ' +
        applied +
        " change" +
        (applied === 1 ? "" : "s") +
        " staged. Save Changes, then rebuild.",
      "success",
    );
    renderMain();
    renderSteps();
  } else showMessage("No changes could be applied from this case.", "warn");
}
function planningCaseSourceButtons() {
  return window.RetirementPlanningWorkbench.sourceButtons(
    planningWorkbenchContext(),
  );
}
function planningCaseOverrideTable(items, empty) {
  return window.RetirementPlanningWorkbench.overrideTable(
    planningWorkbenchContext(),
    items,
    empty,
  );
}
function planningCaseMatrixHtml(cases) {
  return window.RetirementPlanningWorkbench.matrixHtml(
    planningWorkbenchContext(),
    cases,
  );
}
function planningCaseCardsHtml(cases, active) {
  return window.RetirementPlanningWorkbench.cardsHtml(
    planningWorkbenchContext(),
    cases,
    active,
  );
}
function planningWorkbenchStressSelectorHtml(cases) {
  return window.RetirementPlanningWorkbench.stressSelectorHtml(
    planningWorkbenchContext(),
    cases,
  );
}
function planningWorkbenchBuildImpactHtml() {
  return window.RetirementPlanningWorkbench.renderBuildImpactContext(
    planningWorkbenchContext(),
  );
}

async function revertLastBuildChanges() {
  if (
    !(await showInAppConfirm(
      "Revert all field changes since the last build? This cannot be undone.",
      { title: "Revert Changes", confirmLabel: "Revert", variant: "warn" },
    ))
  )
    return;
  try {
    const sourceChanges =
      lastBuildCompare && Array.isArray(lastBuildCompare.changes)
        ? lastBuildCompare.changes
        : [...sessionChanges.values()];
    const changes = sourceChanges.filter(
      (c) => !c.special && c.row_index !== undefined,
    );
    if (!changes.length) {
      showMessage("No captured input fields are available to revert.", "error");
      return;
    }
    const updates = changes.map((c) => ({
      row_index: c.row_index,
      value: revertValueForChange(rows.find((r) => r.row_index === c.row_index), c),
    }));
    await api("/api/config/rows", {
      method: "POST",
      body: JSON.stringify({ updates }),
    });
    dirty.clear();
    sessionChanges.clear();
    sessionSpecialChanges.clear();
    lastBuildCompare = null;
    lastBuildOk = false;
    await loadAll({ source: planSource, preferLocal: false, silent: true });
    activeStep = "review";
    renderMain();
    showMessage("Changes reverted and saved to the app working copy.");
  } catch (e) {
    showMessage("Error reverting changes: " + e.message, "error");
  }
}

function sectionFlagEnabled(sectionName, subsectionName, labelName) {
  const row = rows.find(
    (r) =>
      isEditable(r) &&
      r.section === sectionName &&
      norm(r.subsection || "") === norm(subsectionName) &&
      norm(r.label) === norm(labelName),
  );
  if (!row) return false;
  const v = String(valOf(row) || "")
    .trim()
    .toUpperCase();
  return ["TRUE", "YES", "1", "ON", "ENABLED"].includes(v);
}

function rowIsRetirementWellness(r) {
  const lbl = norm(r.label);
  const sub = norm(r.subsection || "");
  return (
    r.section === "Wellness" &&
    ((sub === "pre_65_bridge" && lbl === "annual_premium_base_year") ||
      (sub === "medicare" &&
        [
          "part_b_base_premium_monthly",
          "part_d_base_premium_monthly",
          "part_g_base_premium_monthly",
        ].includes(lbl)) ||
      ([
        "out_of_pocket",
        "out_of_pocket_max",
        "out_of_pocket_wellness",
      ].includes(sub) &&
        (lbl === "annual_oop_estimate_today" ||
          lbl === "oop_utilization_pct" ||
          [
            "medical_annual",
            "dental_annual",
            "vision_annual",
            "pharmacy_annual",
          ].includes(lbl))))
  );
}

function baseHomeSaleYearRow() {
  return (
    rows.find(
      (x) =>
        isEditable(x) &&
        x.section === "Other Assets" &&
        norm(x.subsection) === "home" &&
        norm(x.label) === "home_sale_year",
    ) || null
  );
}
function stressHomeSaleYearRow() {
  return (
    rows.find(
      (x) =>
        isEditable(x) &&
        x.section === "Scenarios" &&
        norm(x.subsection) === "sell_home" &&
        (norm(x.label) === "home_sale_year" ||
          norm(x.label) === "planned_home_sale_year"),
    ) || null
  );
}
function assetActionForSubsection(subsection) {
  const a = selectionActionRows().find(
    (x) => norm(x.subsection) === norm(subsection),
  );
  return rowActionValue(a);
}
// §7.4: {section: {key, label}} is now server-declared (module_catalog's
// csv_sections, via moduleGates.section_gates) rather than hand-listed here.

function optionalModuleState(row) {
  const sec = String(row.section || "");
  if (sec === "Hybrid LTC" && !ltcLifePolicyModuleEnabled())
    return {
      active: false,
      reason:
        "LTC/Life Policy is turned off (Hybrid LTC → Settings → Enabled).",
      activation:
        "Turn on LTC/Life Policy in Plan Features.",
      effect:
        "The related workbook section will begin using these values in cash-flow, insurance, estate, legacy, or planning-module calculations.",
      listAlways: false,
      optionalModuleOff: true,
    };
  const gate = rowModuleGate(sec);
  if (gate) {
    const { key: flag, label } = gate;
    if (!optionalFunctionEnabled(flag))
      return {
        active: false,
        reason: `${label} is turned off.`,
        activation: `Turn on ${label} in Optional workbook modules.`,
        effect:
          "The related workbook section will begin using these values in cash-flow, insurance, estate, legacy, or planning-module calculations.",
        listAlways: false,
        optionalModuleOff: true,
      };
  }
  if (rowIsDivorceScenario(row) && !optionalFunctionEnabled("divorce_qdro"))
    return {
      active: false,
      reason: "Divorce/QDRO optional workbook module is turned off.",
      activation: "Turn on Divorce/QDRO in Optional workbook modules.",
      effect:
        "Divorce assumptions can change filing status, account ownership, alimony cash flow, Wellness costs, lifetime taxes, terminal net worth, and survivor/legacy reporting.",
      listAlways: false,
      optionalModuleOff: true,
    };
  return null;
}

const RECOMMENDATION_ENGINE_VERSION = "page_recommendations_v1";
const RECOMMENDATION_STEP_IDS = new Set([
  "roth_conversion",
  "allocation_assets",
  "allocation_policy",
  "spending_core",
  "income_retirement",
]);

// Expand every collapsed ancestor of `el`, then scroll/focus/select it.
//
// Content inside a closed <details> is not focusable and has no layout, so
// scrollIntoView/focus against it silently do nothing -- the user clicks a
// "jump to source field" link and the page appears not to respond. That is
// what happened for every Travel / Large Discretionary / DAF field, because
// renderLifestyleSpending() wraps each of those groups in a <details> with no
// `open` attribute, and STEP_REDIRECTS sends the old spending_travel /
// spending_travel_extras step ids there.
//
// This is a bug CLASS, not one call site: anything that scrolls to a row can
// hit it whenever the target is nested in a collapsed container. Route every
// such call through here rather than fixing the one path that was reported.

function pageSaveMode(stepId) {
  const autosave =
    (window.RetirementNavigation &&
      window.RetirementNavigation.AUTOSAVE_STEPS) ||
    [];
  if (stepId === "review")
    return {
      kind: "build-gated",
      label: "Build saves first",
      detail:
        "Build Reports and Download Workbook save the working copy before preflight and report generation.",
    };
  if (["build_impact", "detailed_results", "plan_data_report"].includes(stepId))
    return {
      kind: "read-only",
      label: "Read-only snapshot",
      detail:
        "This page reviews saved inputs or generated outputs. Edit source pages, save, then rebuild.",
    };
  if (
    [
      "strategy_stress",
      "strategy_scenarios",
      "strategy_workbench",
      "scenarios",
      "monte_carlo_options",
      "survivor_stress",
      "ltc_stress",
      "divorce_options",
    ].includes(stepId)
  )
    return {
      kind: "scenario",
      label: "Scenario review",
      detail:
        "Comparison cases and test amounts are previews until you edit a source page, save, and rebuild.",
    };
  if (autosave.includes(stepId))
    return {
      kind: "autosave",
      label: "Auto-save on navigation",
      detail:
        "This workflow page saves its pending table edits when you navigate away.",
    };
  if (stepId === "system_configuration")
    return {
      kind: "explicit",
      label: "Explicit save",
      detail:
        "Normal settings require Save Changes or a specific action button. Advanced tools confirm their own writes.",
    };
  return {
    kind: "explicit",
    label: "Save Changes",
    detail:
      "Edits are staged locally until you click Save Changes or start a build/download.",
  };
}
function pageSaveModeHtml(stepId) {
  const m = pageSaveMode(stepId);
  return `<div class="save-mode-chip ${esc(m.kind)}" title="${esc(m.detail)}"><b>${esc(m.label)}</b><span>${esc(m.detail)}</span></div>`;
}
function detailedProgressHtml(compact = false) {
  const p = detailedResultsProgress || {};
  const pct = Math.max(0, Math.min(100, Number(p.pct) || 0));
  const phase = p.phase || "Loading results";
  const detail = p.detail || "Preparing the results explorer.";
  return `<div class="detail-progress ${compact ? "compact" : ""}"><div class="detail-progress-top"><b>${esc(phase)}</b><span>Est. ${Math.round(pct)}%</span></div><div class="detail-progress-bar"><span style="width:${pct}%"></span></div><div class="detail-progress-detail">${esc(detail)}</div></div>`;
}

function setDetailedResultsNavOpen(open) {
  return window.RetirementReportsUI.setDetailedResultsNavOpen(
    reportsUiContext(),
    open,
  );
}
function renderDetailedResultsNav() {
  return window.RetirementReportsUI.renderDetailedResultsNav(
    reportsUiContext(),
  );
}

function openNavDrawer() {
  document.body.classList.add("nav-open");
  const btn = document.getElementById("navToggleBtn");
  if (btn) btn.setAttribute("aria-expanded", "true");
}
function closeNavDrawer() {
  document.body.classList.remove("nav-open");
  const btn = document.getElementById("navToggleBtn");
  if (btn) btn.setAttribute("aria-expanded", "false");
}
function toggleNavDrawer() {
  if (document.body.classList.contains("nav-open")) closeNavDrawer();
  else openNavDrawer();
}
// Item 2.18 (U2): the help pane used to ship always-visible above 1180px --
// a permanent ~21% tax on content width for text the on-page .question box
// already carries inline -- and only collapsed via a manual opt-out
// (help-collapsed) or a JS auto-collapse workaround for the 1181-1500px
// laptop gap (autoCollapseHelpForNarrowLaptop, U1), which duplicated a
// case dashboard.css's own @media rules already covered. Both mechanisms
// are gone: the pane now defaults CLOSED at every width via one class,
// body.help-open, used identically at every breakpoint (dashboard.css) --
// opened on demand via this toggle, or forced open by a field's help icon
// (ensureHelpPanelVisible, dashboard_decomp_row_model.js).
function toggleHelpSheet() {
  const btn = document.querySelector("#helpPane .help-toggle");
  const open = document.body.classList.toggle("help-open");
  try {
    if (window.localStorage)
      window.localStorage.setItem("retirementHelpOpen", open ? "1" : "0");
  } catch (_e) {}
  if (btn) btn.setAttribute("aria-expanded", open ? "true" : "false");
}
try {
  if (
    window.localStorage &&
    window.localStorage.getItem("retirementHelpOpen") === "1"
  )
    document.body.classList.add("help-open");
} catch (_e) {}
(function wireMobileShellDismiss() {
  const stepsBox = document.getElementById("steps");
  if (stepsBox)
    stepsBox.addEventListener("click", function (e) {
      if (e.target && e.target.closest && e.target.closest("[data-step-id]"))
        closeNavDrawer();
    });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeNavDrawer();
  });
})();
function renderMeta() {
  document.getElementById("planSource").textContent = planSource;
}

// decimalTrim/numberFromDisplay/formatNumberValue/currencyDisplay/percentDisplay
// live in dashboard_shared_helpers.js (A13), loaded first.
function decimalsFromText(value) {
  const m = String(value ?? "").match(/\.(\d+)/);
  return m ? Math.min(6, m[1].length) : 0;
}
function numberDisplayDecimals(row, value) {
  const l = norm(row?.label),
    units = String(row?.units || "");
  const schema = row?.schema || {};
  if (l === "fra_age") {
    const n = numberFromDisplay(value);
    return n !== null && Number.isInteger(n) ? 0 : decimalsFromText(value);
  }
  if (
    l.includes("weight") ||
    l.includes("factor") ||
    l.includes("correlation") ||
    l.includes("sigma") ||
    l.includes("reserve_factor") ||
    units.toLowerCase() === "number"
  )
    return Math.max(
      2,
      decimalsFromText(value),
      decimalsFromText(schema.default),
    );
  if (
    l.includes("year") ||
    String(schema.type || "").toLowerCase() === "year" ||
    String(schema.type || "").toLowerCase() === "integer"
  )
    return 0;
  return Math.max(0, decimalsFromText(value), decimalsFromText(schema.default));
}

function percentRaw(value) {
  const n = numberFromDisplay(value);
  return n === null ? String(value ?? "").trim() : decimalTrim(String(n));
}
function moneyNegativeClass(value) {
  const n = numberFromDisplay(value);
  return n !== null && n < 0 ? " negative-money" : "";
}
function percentDisplayDecimals(row, value) {
  const schema = row?.schema || {};
  return Math.max(
    decimalsFromText(value),
    decimalsFromText(row?.value),
    decimalsFromText(schema.default),
    0,
  );
}

// Display-only: translate a stored field VALUE that is entirely a person
// placeholder token — "Member 1", "Husband", "Wife_Trust", "Member_2_Trust"
// — into nickname form ("Matt" / "Pat's Trust"). Anchored to the whole
// (trimmed) value so it never touches unrelated free text; the raw value is
// still what gets edited/saved (see beginEdit/finishEdit).
const PERSON_VALUE_TOKEN_RE = /^(member[ _]([12])|husband|wife)([ _](.+))?$/i;
function translatePersonValueLabel(value) {
  const s = String(value ?? "").trim();
  if (!s) return s;
  const m = PERSON_VALUE_TOKEN_RE.exec(s);
  if (!m) return translatePersonPlaceholders(s);
  const n = m[2] ? Number(m[2]) : /^husband/i.test(m[1]) ? 1 : 2;
  const rest = m[4] ? m[4].replace(/_/g, " ").trim() : "";
  return rest ? personDisplayName(n) + "'s " + rest : personDisplayName(n);
}

function saveValueForRow(row, value) {
  if (row && isDateField(row)) return toIsoDateValue(value);
  const kind = valueKind(row);
  if (kind === "currency") return currencyRaw(value);
  if (kind === "percent")
    return percentDisplay(value, percentDisplayDecimals(row, value));
  if (kind === "number")
    return formatNumberValue(
      value,
      numberDisplayDecimals(row, value),
      numberDisplayDecimals(row, value),
    );
  return String(value ?? "");
}

const FIELD_TOOLTIPS = {
  holding_period_allocation_enabled:
    "Nudges the recommended mix toward cash for money you'll need soon, and toward stocks for money you won't touch for years. Click for the full explanation.",
  portability_enabled:
    "Lets a surviving spouse use a deceased spouse's unused federal exemption. Federal only — most states don't honor it. Click for the full explanation.",
  portfolio_nominal_return:
    "Historical average: 6–7%. Conservative planners use 5–6%.",
  nominal_return: "Historical average: 6–7%. Conservative planners use 5–6%.",
  configured_portfolio_nominal_return:
    "Historical average: 6–7%. Conservative planners use 5–6%.",
  general_inflation:
    "Recent 10-year average: ~3%. The default 2.5% is a long-term assumption.",
  inflation_rate:
    "Recent 10-year average: ~3%. The default 2.5% is a long-term assumption.",
  inflation:
    "Recent 10-year average: ~3%. The default 2.5% is a long-term assumption.",
  mortality_age: "The plan runs until this age. Longer is more conservative.",
  life_expectancy: "The plan runs until this age. Longer is more conservative.",
  plan_end_age: "The plan runs until this age. Longer is more conservative.",
  member_1_life_expectancy:
    "The plan runs until this age for " +
    ((lastBuildSummary &&
      (lastBuildSummary.h_nick || lastBuildSummary.h_name)) ||
      "Member 1") +
    ". Longer is more conservative.",
  member_2_life_expectancy:
    "The plan runs until this age for " +
    ((lastBuildSummary &&
      (lastBuildSummary.w_nick || lastBuildSummary.w_name)) ||
      "Member 2") +
    ". Longer is more conservative.",
  monthly_pia_at_fra_today_dollars:
    "Enter the monthly benefit shown on your SSA statement for claiming at Full Retirement Age.",
  appreciation_rate:
    "For home value: national average 3–4%. Local markets vary.",
  home_appreciation_rate: "National average: 3–4%. Local markets vary.",
  state_income_tax_rate:
    "Enter your effective rate, not the top marginal bracket rate.",
  state_tax_rate:
    "Enter your effective rate, not the top marginal bracket rate.",
  effective_state_tax_rate:
    "Enter your effective rate, not the top marginal bracket rate.",
  social_security_cola:
    "The annual raise Social Security applies to keep pace with inflation. Click for the full explanation.",
  basis_step_up_at_death:
    "Under current law, an heir's taxable-account cost basis resets to date-of-death value, erasing lifetime gains. Click for the full explanation.",
  tax_loss_harvesting:
    "Deliberately selling losers to offset gains and reduce lifetime taxes. Click for the full explanation.",
  heloc_enabled:
    "Uses a home-equity credit line to fund large one-time expenses instead of selling investments. Click for the full explanation.",
  holding_period_floor_strength:
    "The strength dial for Holding Period Allocation — 100% = full effect, 0% = off. Click for the full explanation.",
  success_liquid_floor:
    "The minimum liquid cash a Monte Carlo year must keep to still count as a success. Click for the full explanation.",
  stochastic_irmaa:
    "Adds realistic year-to-year noise to IRMAA thresholds in Monte Carlo runs. Click for the full explanation.",
  return_inflation_correlation:
    "How much market returns and inflation surprises move together in the simulation. Click for the full explanation.",
  return_serial_correlation:
    "How much one simulated year's return predicts the next — captures market \"streakiness.\" Click for the full explanation.",
  niit_magi_threshold_mfj:
    "The income level above which the extra 3.8% investment-income tax applies. Click for the full explanation.",
  glide_path:
    "Static keeps the allocation strategy fixed; target_date automatically de-risks with age. Click for the full explanation.",
  roth_irmaa_cap:
    "Stops Roth conversions from pushing income across a Medicare surcharge tier. Click for the full explanation.",
  roth_irmaa_target_tier:
    "Which Medicare surcharge tier the Roth conversion guardrail treats as the line not to cross. Click for the full explanation.",
  roth_irmaa_headroom_usage_pct:
    "How much of the room below the IRMAA tier line conversions are allowed to use. Click for the full explanation.",
  qcd_enabled:
    "Lets an IRA owner 70½+ send money straight to charity tax-free, satisfying the RMD. Click for the full explanation.",
  daf_annual_contribution:
    "Donor-Advised Fund: get the deduction now, decide which charities get the money later. Click for the full explanation.",
  h_qcd_annual_amount:
    "This member's annual tax-free charity gift straight from their IRA. Click for the full explanation.",
  w_qcd_annual_amount:
    "This member's annual tax-free charity gift straight from their IRA. Click for the full explanation.",
  h_qcd_start_year:
    "Optional override for when this member's QCD giving begins. Click for the full explanation.",
  w_qcd_start_year:
    "Optional override for when this member's QCD giving begins. Click for the full explanation.",
  h_qcd_end_year:
    "Optional override for when this member's QCD giving stops. Click for the full explanation.",
  w_qcd_end_year:
    "Optional override for when this member's QCD giving stops. Click for the full explanation.",
};
// A hand-tuned FIELD_TOOLTIPS entry beats the generic fallback, but the help icon itself must not be gated
// on that curated list (#250): every field gets its fieldGuidance()/row.notes text as a hover preview.
// Terse dev-facing notes that quote snake_case storage labels are skipped (same heuristic as the group
// headings) in favor of fieldGuidance's humanized text.
const _LOOKS_INTERNAL = /[a-z][a-z0-9]*_[a-z0-9]+/;
function fieldTooltipPreview(row) {
  const lbl = norm(row?.label);
  const curated = FIELD_TOOLTIPS[lbl];
  if (curated) return curated;
  const note = String(row?.schema?.description || row?.notes || "").trim();
  if (note && !_LOOKS_INTERNAL.test(note)) {
    return note.length > 220 ? note.slice(0, 217) + "..." : note;
  }
  try {
    const purpose = fieldGuidance(row).purpose;
    if (purpose) return purpose.length > 220 ? purpose.slice(0, 217) + "..." : purpose;
  } catch (_e) {
    // fieldGuidance can reference lastBuildSummary/rows state that isn't
    // ready during early renders -- fall through to no tooltip that pass.
  }
  return "";
}
function fieldTooltipHtml(lbl, row) {
  const tip = row ? fieldTooltipPreview(row) : FIELD_TOOLTIPS[lbl];
  if (!tip) return "";
  const suffix = / Click for the full explanation\.?$/i.test(tip)
    ? ""
    : " Click for the full explanation.";
  // #219/#220: info badge. Hover/focus shows the short hint via the native title tooltip.
  // UX-003 (WI-021): a real <button>, so Tab reaches it and Enter/Space activate it; the click
  // bubbles to the field row's own onclick, which opens the full purpose/impact/consider panel
  // via showFieldHelp (aria-controls points at that panel).
  const full = tip + suffix;
  return `<button type="button" class="field-info-i" title="${esc(full)}" aria-controls="helpPanel" aria-label="More info: ${esc(full)}">i</button>`;
}
// Width of the control should match the width of the value people actually
// type: a 4-digit year does not need the same box as a free-text name. Kept
// separate from valueKind(), whose return values drive number formatting and
// must not shift. Returns a class consumed by the .field.w-* CSS rules.
function fieldSizeClass(r) {
  const units = String(r?.units || "");
  const u = norm(units);
  const l = norm(r?.label);
  const type = String(r?.schema?.type || "").toLowerCase();
  if (type === "boolean" || /^(yes\/no|true\/false)$/i.test(units)) return "";
  if (isDateField(r)) return "w-date";
  if (type === "choice" || u === "choice") return "";
  // Trust the rendered value over the label: several currency fields are named
  // *_base_year (ss_wage_base_base_year = $184,500) and would otherwise be
  // sized as if they held a 4-digit year, clipping the amount.
  const shown = String(displayValueForInput(r, valOf(r)) ?? "");
  if (/^\$/.test(shown) || /\d,\d{3}/.test(shown)) return "w-money";
  // Prose values (rate notes, trust descriptions) must not be squeezed into a
  // numeric-width cell just because the label contains "rate" or "note".
  const words = shown.trim().split(/\s+/).filter(Boolean).length;
  if (/[A-Za-z]/.test(shown) && (words >= 2 || shown.length > 16)) return "w-long";
  if (l.endsWith("_year") || l.endsWith("_age") || ["year", "years", "age"].includes(u))
    return "w-year";
  const kind = valueKind(r);
  if (kind === "percent") return "w-pct";
  if (kind === "currency") return "w-money";
  if (kind === "number") return "w-num";
  return "";
}

function dependencyRank(label) {
  const l = norm(label);
  if (
    [
      "enabled",
      "include",
      "active",
      "use",
      "apply",
      "policy_type",
      "type",
      "mode",
      "allocation_selection_mode",
      "allocation_mode",
      "use_allocation_optimizer",
      "mc_engine_mode",
      "core_spending_growth_mode",
      "roth_conversion_policy",
      "hsa_withdrawal_mode",
      "estate_tax_objective_mode",
      "legacy_objective_mode",
      "roth_objective_mode",
      "reinvest_dividends_default",
    ].includes(l)
  )
    return "00";
  if (
    l.includes("policy") ||
    l.includes("strategy") ||
    l.endsWith("_mode") ||
    l.includes("method")
  )
    return "01";
  if (
    l.includes("target") ||
    l.includes("bracket") ||
    l.includes("tier") ||
    l.includes("guardrail")
  )
    return "02";
  if (
    l.includes("amount") ||
    l.includes("pct") ||
    l.includes("percent") ||
    l.includes("rate") ||
    l.includes("headroom")
  )
    return "03";
  if (l === "survivor_has_dependent") return "50";
  if (
    l.includes("start") ||
    l.includes("end") ||
    l.includes("year") ||
    l.includes("date") ||
    l.includes("window")
  )
    return "04";
  return "50";
}

function fieldFinderCategoryName(group) {
  return group || "Uncategorized";
}
function fieldFinderCategoryOrder() {
  const order = [];
  STEPS.forEach((s) => {
    const name = fieldFinderCategoryName(s.group);
    if (!order.includes(name)) order.push(name);
  });
  return order;
}
function renderFieldFinderGroups(rs) {
  // #241: Travel's budget fields (group amount, start/end year, large-item
  // lines) live in a separate client-side store (taxBudget/budgetLines), not
  // the Plan Data `rows` this page searches, so a "travel" search here always
  // came up empty. Point to the real page instead of faking an editable row.
  const _ffQ = norm(searchText || "");
  const travelPointer =
    _ffQ && "travel".includes(_ffQ)
      ? `<div class="section-note" data-kind="state">Travel is on <a href="#" onclick="navigateTo('lifestyle_spending');return false">Other Spending</a>, not indexed here yet.</div>`
      : "";
  if (!rs.length)
    return (
      travelPointer ||
      '<div class="field-list"><p>No fields match.</p></div>'
    );
  // (travelPointer, if any, is appended after the matched groups below --
  // some other field's note text can incidentally contain "travel" too, so
  // rs isn't necessarily empty even though no real Travel row exists.)
  const seen = new Set();
  const deduped = rs.filter((r) => {
    const key = [r.section || "", r.subsection || "", r.label || ""].join(
      "\x1f",
    );
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  const catOrder = fieldFinderCategoryOrder();
  const groups = new Map();
  deduped.forEach((r) => {
    const stepId = sourceStepForRow(r);
    const st = STEPS.find((s) => s.id === stepId);
    const name = st ? fieldFinderCategoryName(st.group) : "Uncategorized";
    if (!groups.has(name)) groups.set(name, { name, rows: [] });
    groups.get(name).rows.push(r);
  });
  const ordered = [...groups.values()].sort((a, b) => {
    const ai = catOrder.indexOf(a.name),
      bi = catOrder.indexOf(b.name);
    return (
      (ai < 0 ? 9999 : ai) - (bi < 0 ? 9999 : bi) ||
      a.name.localeCompare(b.name)
    );
  });
  let html = "";
  ordered.forEach((g) => {
    const body = g.rows
      .slice()
      .sort((a, b) => {
        const la = humanLabel(a.label, a),
          lb = humanLabel(b.label, b);
        return (
          la.localeCompare(lb) ||
          friendlyGroup(a).localeCompare(friendlyGroup(b))
        );
      })
      .map((r) => {
        const stepId = sourceStepForRow(r);
        const pageTitle = stepId ? stepTitleById(stepId) : "";
        const qualifier = friendlyGroup(r);
        const sourceLine = [
          pageTitle,
          qualifier && norm(qualifier) !== norm(pageTitle) ? qualifier : "",
        ]
          .filter(Boolean)
          .join(" · ");
        return `<div class="field-finder-row">${sourceLine ? `<div class="field-source-page small">${esc(sourceLine)}</div>` : ""}${fieldHtml(r)}</div>`;
      })
      .join("");
    html += `<details><summary><b>${esc(g.name)}</b><span class="small"> ${g.rows.length} field${g.rows.length === 1 ? "" : "s"}</span></summary><div class="field-list">${body}</div></details>`;
  });
  return travelPointer + html;
}

// True for any mode where the plan is driven by a computed recommendation
// rather than the user's manually-entered target_pct rows.

// Legacy regression marker: target_pct rows are inactive in optimizer mode and now appear in the Inactive values summary instead of the active allocation table.
function allocationPreviewRowsForPost() {
  return rows
    .filter(isEditable)
    .map((r) => ({
      section: r.section || "",
      subsection: r.subsection || "",
      label: r.label || "",
      value: dirty.has(r.row_index)
        ? String(dirty.get(r.row_index))
        : String(valOf(r) || ""),
    }));
}
function allocationPreviewFingerprint() {
  const rel = allocationPreviewRowsForPost().filter((r) => {
    const l = norm(r.label),
      s = r.section;
    return (
      s === "Asset Allocation Policy" ||
      s === "Asset Class Optimizer Controls" ||
      s === "Model Constants" ||
      s === "Asset Class Assumptions" ||
      s === "Other Assets" ||
      s === "Income Streams" ||
      s === "Note Receivable"
    );
  });
  return JSON.stringify({
    mode: allocationSelectionMode(),
    rows: rel,
    holdingsChanged: !!window.holdingsChanged,
    holdingsLen: String(window.holdingsText || "").length,
  });
}

function resetAllocationPreview() {
  allocationPreview = null;
  allocationPreviewKey = "";
  allocationPreviewError = "";
  allocationPreviewLoading = false;
  allocationPreviewSeq++;
}
function allocationTargetsValid() {
  const rs = allocationTargetRows();
  if (!rs.length) return true;
  return Math.abs(allocationTargetTotalPct() - 100) <= 0.01;
}

function validateAllocationTargetsOrMessage() {
  const mode = allocationSelectionMode();
  if (mode === "user_target" && !allocationTargetsValid()) {
    // #323: setStep() (calls renderMain() itself) so SECTION_REDIRECTS lands
    // on Strategy -> Optimize with the section open, not a bare activeStep write.
    setStep("allocation_assets");
    showMessage(
      "Active included/alternate target rows must total 100.00% before saving or building.",
      "error",
    );
    return false;
  }
  if (mode === "optimizer_recommendation" && !optimizerOverrideValid()) {
    setStep("allocation_assets");
    showMessage(
      "Optimizer override allocation must total 100.00% when any override percentage is entered. Leave all optimizer override rows blank to use the computed optimizer target.",
      "error",
    );
    return false;
  }
  return true;
}

const PERSON_TABLE_LABELS = [
  "name",
  "nickname",
  "dob",
  "retirement_date",
  "mortality_age",
];

function personNickPlaceholder(nameRow) {
  const first =
    String(nameRow ? valOf(nameRow) : "")
      .trim()
      .split(/\s+/)[0] || "";
  return first ? `e.g. ${first}` : "Short name for reports";
}
function personCellInput(r, aria, placeholder) {
  if (!r)
    return '<span class="small" data-kind="state">Reload the current plan to create this field.</span>';
  const isDate = isDateField(r);
  const type = isDate ? "date" : "text";
  const val = isDate ? toIsoDateValue(valOf(r)) : String(valOf(r) || "");
  return `<input class="person-input" type="${type}" value="${esc(val)}" placeholder="${esc(placeholder || "")}" aria-label="${esc(aria)}" oninput="editValue(${r.row_index},this.value,this)" onfocus="beginEdit(${r.row_index},this)" onblur="finishEdit(${r.row_index},this)">`;
}
function renderHouseholdPeople() {
  const people = [1, 2]
    .map((n) => ({
      n,
      name: householdPersonRow(n, "name"),
      nickname: householdPersonRow(n, "nickname"),
      dob: householdPersonRow(n, "dob"),
      retire: householdPersonRow(n, "retirement_date"),
      mortality: householdPersonRow(n, "mortality_age"),
      // #239: moved here from Economic & Tax Assumptions' Retirement section
      // -- its section is "Model Constants", not "Household", so it needs
      // its own lookup rather than householdPersonRow's Household-only match.
      rmdAge: rows.find(
        (r) => isEditable(r) && norm(r.label) === `member_${n}_rmd_start_age`,
      ) || null,
    }))
    .filter((p) => p.name || p.nickname || p.dob);
  const nickMissing = people.some(
    (p) =>
      p.name &&
      String(valOf(p.name) || "").trim() &&
      p.nickname &&
      !String(valOf(p.nickname) || "").trim(),
  );
  const secBtn = (k) => window.RPHelp?.sectionButtonHtml(k) || "";
  let html = `<div class="holdings" data-help-section="household_people.people"><h3 class="group-title">People ${secBtn("household_people.people")}</h3>${nickMissing ? '<div class="section-note" data-kind="warn">Add a nickname for each person, or the first name is used.</div>' : ""}<div class="lot-table-wrap"><table class="lot-table people-table"><thead><tr><th></th><th>Full name</th><th>Nickname (used in reports)</th><th>Date of birth</th><th >Retirement date</th><th >Mortality age</th><th title="Age Required Minimum Distributions begin (SECURE 2.0)">RMD start age</th></tr></thead><tbody>`;
  people.forEach((p) => {
    const who = String(p.name ? valOf(p.name) : "").trim() || `Person ${p.n}`;
    html += `<tr><td><b>Person ${p.n}</b></td><td>${personCellInput(p.name, `Full name for ${who}`)}</td><td>${personCellInput(p.nickname, `Nickname for ${who}`, personNickPlaceholder(p.name))}</td><td>${personCellInput(p.dob, `Date of birth for ${who}`)}</td><td>${personCellInput(p.retire, `Retirement date for ${who}`)}</td><td>${personCellInput(p.mortality, `Mortality age for ${who}`)}</td><td>${personCellInput(p.rmdAge, `RMD start age for ${who}`)}</td></tr>`;
  });
  html += `</tbody></table></div></div>`;
  const personLabelSet = new Set(
    [1, 2].flatMap((n) => PERSON_TABLE_LABELS.map((s) => `member_${n}_${s}`)),
  );
  const rest = rawRowsForStep("household_people").filter(
    (r) => !personLabelSet.has(norm(r.label)),
  );
  const missing = rawRowsForStep("household_people").filter(isMissing);
  const banner = missing.length
    ? `<div class="missing-list"><h3>${missing.length} required field${missing.length === 1 ? "" : "s"} missing in this view</h3><ul>${missing
        .slice(0, 8)
        .map((r) => `<li>${esc(humanLabel(r.label, r))}</li>`)
        .join("")}</ul></div>`
    : "";
  return banner + html + `<div data-help-section="household_people.tax_survivor"><div class="field-list help-section-head"><h3 class="group-title">State, filing status and survivor ${secBtn("household_people.tax_survivor")}</h3></div>${renderFieldGroups(rest)}</div>`;
}
// renderIncomeWork and rowSortKeyForIncomeWork moved to
// dashboard_decomp_income_streams.js (item 2.20 / frontend size ratchet).
function renderEstateWithAnnuityLink() {
  return renderEstateInformation();
}

// Plan KPI metrics panel (home screen) moved to dashboard_decomp_home_panels.js
// (first modularization increment).

/* ── 4.2 + 4.3 Spending step completion notes and auto-advance ── */
// SPENDING_COMPLETION/spendingFlowFooterHtml moved to
// dashboard_decomp_row_model.js beside SUGGESTED_NEXT (W13), and the closeout
// checklist to dashboard_decomp_home_panels.js.

/* ── 5.6 Session changes log and field undo ── */




// Workbook formatting (Settings → Manage Workbook Formatting) moved to
// dashboard_decomp_workbook_formatting.js (first modularization increment).

const DEFAULT_TRAVEL_TYPES = ["Wedding", "Large Gifts", "Other"];
/* Large Discretionary Expenses (travel extras), liquidity reserve buffers, and
   forced Roth conversions moved to frontend/js/dashboard_decomp_supplemental_tables.js
   (loaded before dashboard.js). */
// Mirrors src/projection_stages/deterministic_engine.py _fra_for_birth_year /
// _ss_claim_factor closely enough for this preview cell. The workbook build
// always uses the authoritative Python engine; this is a display estimate.
function renderAssetsCashReserves() {
  if (searchText.trim())
    return renderFields("assets_home_cash") + renderLiquidityBuffers();
  let html =
    '<div class="section-note" data-kind="state">Home value and mortgage are on <a href="#" onclick="navigateTo(\'assets_special\');return false">Other Assets & Debts</a>; home sale is in <a href="#" onclick="navigateTo(\'strategy_optimize\');return false">Optimize → Next Housing Move</a>.</div>';
  html += renderStandardCashBalances() + renderLiquidityBuffers();
  return html;
}
// #266: housing-estimate apply/restore helpers live in dashboard_decomp_misc.js.

let liabilityRowsCache = null;
function parseCsvLine(line) {
  const out = [];
  let cur = "",
    q = false;
  for (let i = 0; i < line.length; i++) {
    const ch = line[i];
    if (ch === '"') {
      if (q && line[i + 1] === '"') {
        cur += '"';
        i++;
      } else q = !q;
    } else if (ch === "," && !q) {
      out.push(cur);
      cur = "";
    } else cur += ch;
  }
  out.push(cur);
  return out;
}

// Account-label formatting is used well beyond the holdings feature (QDRO
// labels, YTD account dropdowns, Plan Data Summary) -- stays a shared
// dashboard.js utility rather than moving into dashboard_decomp_holdings.js.

const LIABILITY_HEADER = [
  "liability_id",
  "type",
  "label",
  "balance",
  "interest_rate",
  "monthly_payment",
  "start_year",
  "payoff_year",
  "payoff_month",
  "carry_zero",
  "notes",
];
// Fields revealed per type. balance + interest_rate are always shown; payment-style
// fields differ by how each liability is forecast.

// #215: carrier-illustration schedules for Life policies -- the plan's
// projection years are read from the existing Annuity Death Benefits matrix
// (already correct for this household) rather than re-derived here.

// Excluded: "Priority N" is the removed legacy cascade table; "Account Order" is owned by the Withdrawal order drag editor above and would otherwise re-render as raw integers (ticket 285). See tests/frontend/withdrawal_other_rows.test.mjs.
function withdrawalOtherRows() {
  const isOwnedElsewhere = (r) => r.section === "Withdrawal Policy" && (r.subsection === "Account Order" || /^Priority\s+\d+$/i.test(String(r.subsection || "")));
  return rowsForStep("withdrawal_strategy").filter((r) => !isOwnedElsewhere(r));
}
// The withdrawal cascade order used to be an editable "compressed
// withdrawal-order table" here (Priority 1-6, saved via POST
// /api/withdrawal-order). It was removed: the projection engine
// (src/projection_stages/deterministic_engine.py) has always run a fixed,
// hardcoded cascade and never read that table's output, so editing it and
// clicking Save silently changed nothing in the workbook. See
// documentation/archive/reports/SYSTEM_REVIEW_2026-07-18.md §10.1. This block now
// just states the fixed order as read-only text. Keep this string in sync
// with FIXED_WITHDRAWAL_CASCADE_DESCRIPTION in src/taxes.py (both describe
// the same hardcoded engine sequence) — test_withdrawal_roth_ui_cleanup.py
// checks the two stay identical.
const FIXED_WITHDRAWAL_CASCADE_DESCRIPTION =
  "RMDs → HSA window → tax-sensitive pre-tax → taxable/trust → final pre-tax/HSA → Roth last → Home Equity";
// #276: the account-TYPE cascade above is fixed by the engine (see the note
// above FIXED_WITHDRAWAL_CASCADE_DESCRIPTION); the individual-ACCOUNT-level
// override within whichever type-slot an account falls into (e.g. which of
// two taxable brokerage accounts drains first) is implemented in
// dashboard_decomp_misc.js (withdrawalAccountOrderEditorHtml() and friends)
// to keep this file under its line-count ratchet.
function renderWithdrawalOrderTable() {
  const editor = window.withdrawalAccountOrderEditorHtml ? window.withdrawalAccountOrderEditorHtml() : "";
  return `<details data-help-section="strategy_optimize.withdrawal_order"><summary>Withdrawal order ${window.RPHelp?.sectionButtonHtml("strategy_optimize.withdrawal_order") || ""}</summary><div class="field-list"><div class="section-note" data-kind="state"><b>Account-type order is fixed (not user-configurable):</b> ${esc(FIXED_WITHDRAWAL_CASCADE_DESCRIPTION)}.</div>${editor}</div></details>`;
}
const ROTH_PRIMARY_LABELS = [
  "roth_conversion_policy",
  "roth_bracket_strategy",
  "roth_phase_first_bracket_rate",
  "roth_phase_second_bracket_rate",
  "roth_phase_third_bracket_rate",
  "roth_phase_count",
  "roth_headroom_usage_pct",
  "roth_target_bracket_rate",
  "roth_fixed_annual_amount",
  "max_annual_conversion_pct_of_traditional_ira",
  "max_conversion_years",
];
const ROTH_IRMAA_LABELS = [
  "irmaa_guardrail_mode",
  "roth_irmaa_target_tier",
  "roth_irmaa_headroom_usage_pct",
];
const ROTH_ENGINE_LABELS = [
  "roth_conv_window_end_offset",
  "roth_optimize_terminal_weight",
  "roth_optimize_lifetime_tax_weight",
  "roth_tax_discount_rate",
];
const ROTH_LEGACY_LABELS = [
  "roth_objective_mode",
  "estate_tax_objective_mode",
  "legacy_objective_mode",
  "roth_optimize_terminal_pretax_tax_rate",
  "future_tax_rate_stress_pct",
  "future_tax_risk_weight",
  "inheritance_tax_burden_weight",
  "heir_ordinary_tax_rate_assumption_pct",
  "pre_tax_bequest_penalty_pct",
  "roth_bequest_preference_bonus_pct",
  "survivor_tax_risk_weight",
];
const ROTH_WINDOW_LABELS = [
  "max_conversion_years",
  "roth_conv_window_end_offset",
  "max_annual_conversion_pct_of_traditional_ira",
];
const IRMAA_OFF_MODES = ["IGNORE", "WARN_ONLY", "NONE", "OFF"];
function boolishValue(r) {
  const v = String(r ? valOf(r) : "")
    .trim()
    .toLowerCase();
  return ["1", "true", "yes", "y", "on"].includes(v);
}

const SCENARIO_SET_STORAGE_KEY = "retirement.scenario_sets.v1";

function scenarioRowKeyFromParts(section, subsection, label) {
  return [norm(section || "Scenarios"), norm(subsection), norm(label)].join(
    "::",
  );
}

function ytdAccountMoneyDisplay(v) {
  return ytdTxnMoneyDisplay(v);
}
function focusYtdAccountMoney(input) {
  if (input) input.value = ytdRawMoney(input.value);
}
function updateYtdAccountMoney(i, field, input) {
  const raw = ytdRawMoney(input?.value);
  updateYtdAccount(i, field, raw);
}
function blurYtdAccountMoney(i, field, input) {
  const raw = ytdRawMoney(input?.value);
  if (input) input.value = ytdAccountMoneyDisplay(raw);
  updateYtdAccount(i, field, raw);
}

function showYtdLoadOverlay() {
  setBuildOverlay(
    true,
    "Loading transactions",
    "Reading saved transactions and account mappings. Large transaction histories can take a few seconds.",
    "waiting", "loadYtd",
  );
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.add("no-cancel");
}
function hideYtdLoadOverlay() {
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.remove("no-cancel");
  hideBuildOverlay();
}

async function deleteYtdAccount(i) {
  if (
    !(await showInAppConfirm("This cannot be undone.", {
      title: "Delete Account Row",
      confirmLabel: "Delete",
      variant: "danger",
    }))
  )
    return;
  ytdData.account_setup.splice(i, 1);
  markYtdAccountsDirty();
  renderMain();
}
async function saveYtdAccountSetup() {
  try {
    await api("/api/ytd/account-setup", {
      method: "POST",
      body: JSON.stringify({ accounts: ytdData.account_setup || [] }),
    });
    await loadYtdStatus();
    setYtdDirtyButtonStates();
    renderMain();
    showMessage("Account setup saved.");
  } catch (e) {
    showMessage("Error saving YTD account setup: " + e.message, "error");
  }
}
async function recoverYtdAccountSetup() {
  try {
    const pathResult = await showInAppPrompt("Recovery path (optional):", "", {
      title: "Recover YTD Account Setup",
      placeholder: "Leave blank to auto-scan",
    });
    if (pathResult === null) return;
    const pathText = pathResult || "";
    const out = await api("/api/ytd/account-setup/recover", {
      method: "POST",
      body: JSON.stringify({ force: true, path: pathText.trim() }),
    });
    await loadYtdStatus();
    setYtdDirtyButtonStates();
    if (out && out.recovered) markBuildStale();
    renderMain();
    if (out && out.recovered) {
      const after = out.after || {};
      showMessage(
        `Recovered YTD account setup from ${out.source || "a prior saved copy"}: ${after.rows || 0} rows, ${after.prior_balance_rows || 0} prior-year balances, ${after.mapped_rows || 0} mapped investment rows.`,
      );
    } else
      showMessage(
        (out && out.reason) ||
          "No richer YTD account setup recovery source was found.",
        "warn",
      );
  } catch (e) {
    showMessage("Error recovering YTD account setup: " + e.message, "error");
  }
}
function ytdStaleGrowthAccounts() {
  const currentYear =
    Number(ytdData?.summary?.current_year) || new Date().getFullYear();
  return (ytdData?.account_setup || []).filter((r) => {
    if (!ytdIsGrowthRole(String(r.Role || ""))) return false;
    const d = String(r["Prior Year End Date"] || "");
    const m = d.match(/\d{4}/);
    const y = m ? parseInt(m[0], 10) : 0;
    return y !== currentYear - 1;
  });
}
function ytdRolloverBannerHtml() {
  const currentYear =
    Number(ytdData?.summary?.current_year) || new Date().getFullYear();
  const stale = ytdStaleGrowthAccounts();
  if (!stale.length) return "";
  return `<div class="section-note warn" data-kind="warn"><b>Start ${currentYear} tracking:</b> ${stale.length} account${stale.length === 1 ? "" : "s"} still ${stale.length === 1 ? "has" : "have"} a Prior Year End Balance from an earlier year. <button class="btn" type="button" title="Copies each account's current value into Prior Year End Balance (dated 12/31/${currentYear - 1}) so growth tracking and the current-year Net Worth/Cash Flow blend start fresh for ${currentYear}." onclick="rollForwardYtdAccounts()">Start ${currentYear} tracking</button></div>`;
}
async function rollForwardYtdAccounts() {
  try {
    const out = await api("/api/ytd/account-setup/roll-forward", {
      method: "POST",
      body: JSON.stringify({}),
    });
    await loadYtdStatus();
    markBuildStale();
    renderMain();
    showMessage(
      `Rolled forward ${out.accounts_updated || 0} account${(out.accounts_updated || 0) === 1 ? "" : "s"} for the new tracking year.`,
      "success",
    );
  } catch (e) {
    showMessage("Error starting new-year tracking: " + e.message, "error");
  }
}

function ytdInvestmentHoldingAccounts() {
  return [
    ...new Set(
      (
        ytdData?.summary?.investment_holding_accounts ||
        ytdData?.investment_holding_accounts ||
        []
      ).filter(Boolean),
    ),
  ].sort((a, b) => a.localeCompare(b));
}
function ytdAccountRoleOptions(selected) {
  let selectedValue = String(selected || "");
  if (selectedValue === "Liability") selectedValue = "Other liability";
  const groups = [
    [
      "Assets and income sources",
      [
        "Cash / spending",
        "Investment",
        "Annuity/Pension",
        "Annuity",
        "Pension",
        "Social Security",
        "Offline asset",
        "Real estate",
        "Business interest",
        "Note receivable",
        "Income source",
      ],
    ],
    [
      "Liabilities",
      ["Credit card", "Mortgage", "HELOC", "Loan", "Other liability"],
    ],
    ["Other", ["Ignore"]],
  ];
  const opts = groups.flatMap((g) => g[1]);
  return (
    groups
      .map(
        ([label, items]) =>
          `<optgroup label="${esc(label)}">${items.map((o) => `<option value="${esc(o)}" ${selectedValue === o ? "selected" : ""}>${esc(o)}</option>`).join("")}</optgroup>`,
      )
      .join("") +
    (selectedValue && !opts.includes(selectedValue)
      ? `<option value="${esc(selectedValue)}" selected>${esc(selectedValue)}</option>`
      : "")
  );
}
function ytdIsGrowthRole(role) {
  return (
    role === "Investment" ||
    role === "Annuity/Pension" ||
    role === "Annuity" ||
    role === "Pension"
  );
}
function ytdMappableAccounts() {
  const holding = ytdInvestmentHoldingAccounts();
  const annuityPension = (ytdData?.summary?.annuity_pension_accounts || [])
    .map((s) => String(s).trim())
    .filter(Boolean);
  return [...new Set([...holding, ...annuityPension])].sort((a, b) =>
    a.localeCompare(b),
  );
}
function ytdInvestmentOptions(selected) {
  const opts = ytdMappableAccounts();
  let html = '<option value=""></option>';
  html += opts
    .map(
      (o) =>
        `<option value="${esc(o)}" ${String(selected || "") === o ? "selected" : ""}>${esc(accountDisplayLabel(o))}</option>`,
    )
    .join("");
  if (selected && !opts.includes(selected))
    html += `<option value="${esc(selected)}" selected>${esc(accountDisplayLabel(selected))} (not in accounts)</option>`;
  return html;
}
function makeYtdAccountRow(acct = "", role = "Cash / spending") {
  return {
    Account: acct,
    Role: role,
    "Mapped Investment Account": "",
    "Prior Year End Date": `${new Date().getFullYear() - 1}-12-31`,
    "Prior Year End Balance": "0",
    "Current Value": role === "Investment" ? "" : "0",
  };
}
function addManualYtdAccount() {
  if (!ytdData)
    ytdData = {
      transactions: [],
      account_setup: [],
      summary: { enabled: false },
    };
  ytdData.account_setup = ytdData.account_setup || [];
  const nameEl = document.getElementById("ytdManualAccountName");
  const roleEl = document.getElementById("ytdManualAccountRole");
  let acct = String(nameEl?.value || "").trim();
  const role =
    String(roleEl?.value || "Offline asset").trim() || "Offline asset";
  if (!acct) {
    showMessage("Enter an account/source name before adding it.", "error");
    nameEl?.focus();
    return;
  }
  if (
    ytdData.account_setup.some(
      (r) =>
        String(r.Account || "")
          .trim()
          .toLowerCase() === acct.toLowerCase(),
    )
  ) {
    showMessage(
      "That account/source is already in the mapping table.",
      "error",
    );
    return;
  }
  ytdData.account_setup.push(makeYtdAccountRow(acct, role, ""));
  if (nameEl) nameEl.value = "";
  markYtdAccountsDirty();
  renderMain();
}
// Extracts the 4-digit calendar year from a transaction Date value. Stored
// rows are normalized to ISO "YYYY-MM-DD" on save, but in-progress edits or
// freshly-imported rows may still be in another supported format, so fall
// back to the first 4-digit run in the string.
// The calendar year the currently selected actuals period reports on
// (the selected year).
// Rows matching the currently selected actuals period, independent of the
// search/category/account filters -- used to tell "no transactions for this
// period" apart from "the current filters matched nothing".

function detailedSheetByName(name) {
  const key = String(name || "");
  return (
    detailedResultSheets[key] ||
    (detailedResultsData?.sheets || []).find((s) => s.name === key) ||
    null
  );
}
function chooseDefaultDetailedSheet() {
  const isExcelTab =
    (window.RetirementReportsUI &&
      window.RetirementReportsUI.isExcelTabSheet) ||
    function (s) {
      return (
        s.source === "excel_parser_fallback" ||
        /^\d+[A-Za-z]/.test(String(s.name || ""))
      );
    };
  const sheets = (detailedResultsData?.sheets || []).filter(isExcelTab);
  if (!sheets.length) return "";
  if (activeDetailedSheet && sheets.some((s) => s.name === activeDetailedSheet))
    return activeDetailedSheet;
  const content = sheets.filter((s) =>
    /^\d+[A-Za-z]/.test(String(s.name || "")),
  ); // Prefer a non-chart table sheet as the default landing page
  const tableFirst = content.find((s) => s.kind !== "chart_dashboard");
  activeDetailedSheet = (tableFirst || content[0] || sheets[0]).name;
  return activeDetailedSheet;
}

function renderDetailedResultsProgressTick() {
  try {
    if (_isViewingDetailedResults()) {
      renderMain();
      renderSteps();
    }
  } catch (_e) {}
}
function detailProgressState(mode, elapsed) {
  const isSheet = mode === "sheet";
  const base = isSheet ? 8 : 6;
  const cap = isSheet ? 94 : 90;
  const speed = isSheet ? 7.5 : 5.25;
  const curve = 1 - Math.exp(-Math.max(0, elapsed) / speed);
  const pct = Math.min(cap, base + (cap - base) * curve);
  let phase = isSheet ? "Opening result page" : "Opening results index";
  let detail = isSheet
    ? "Requesting the selected result page and preparing a browser-friendly view."
    : "Checking the generated results and loading navigation.";
  if (elapsed > 1) {
    phase = isSheet ? "Reading result data" : "Building results navigation";
    detail = isSheet
      ? "Reading result headings, values, and section breaks for this page."
      : "Grouping result pages into Results Explorer topics.";
  }
  if (elapsed > 3) {
    phase = isSheet
      ? "Finding headings and column groups"
      : "Preparing Results Explorer";
    detail = isSheet
      ? "Detecting sticky heading rows and human-readable column groups."
      : "Preparing the explorer shell; page details load on demand.";
  }
  if (elapsed > 6) {
    phase = isSheet ? "Formatting display" : "Rendering navigation";
    detail = isSheet
      ? "Formatting values and packaging the table or chart view."
      : "Rendering Results Explorer navigation.";
  }
  if (elapsed > 12) {
    phase = isSheet
      ? "Still working on this page"
      : "Still preparing navigation";
    detail = isSheet
      ? "Large pages can take longer. The estimate stays below complete until the result data arrives."
      : "The index is still loading; use Refresh results if this persists.";
  }
  return { pct, phase, detail };
}
function startDetailedResultsProgress(mode = "index") {
  if (detailedResultsProgressTimer) clearInterval(detailedResultsProgressTimer);
  const sheetMode = mode === "sheet";
  detailedResultsProgress = {
    active: true,
    pct: sheetMode ? 6 : 4,
    phase: sheetMode ? "Opening result page" : "Opening results index",
    detail: sheetMode
      ? "Locating the selected result page and reading only the visible UI data."
      : "Checking the generated workbook and loading result-page navigation.",
    startedAt: Date.now(),
    mode,
  };
  renderDetailedResultsProgressTick();
  detailedResultsProgressTimer = setInterval(() => {
    if (!(detailedResultsLoading || detailedResultSheetLoading)) return;
    const elapsed =
      (Date.now() - (detailedResultsProgress.startedAt || Date.now())) / 1000;
    const modeNow = detailedResultsProgress.mode || mode;
    const state = detailProgressState(modeNow, elapsed);
    detailedResultsProgress = {
      active: true,
      pct: Math.max(Number(detailedResultsProgress.pct) || 0, state.pct),
      phase: state.phase,
      detail: state.detail,
      startedAt: detailedResultsProgress.startedAt,
      mode: modeNow,
    };
    renderDetailedResultsProgressTick();
  }, 250);
}
function stopDetailedResultsProgress(finalPct = 100) {
  if (detailedResultsProgressTimer) {
    clearInterval(detailedResultsProgressTimer);
    detailedResultsProgressTimer = null;
  }
  detailedResultsProgress = Object.assign({}, detailedResultsProgress, {
    active: false,
    pct: finalPct || 100,
  });
}
function mergeDetailedSheetMeta(sheet) {
  if (!sheet || !detailedResultsData) return;
  const list = detailedResultsData.sheets || [];
  const idx = list.findIndex((s) => s.name === sheet.name);
  const meta = Object.assign({}, idx >= 0 ? list[idx] : {}, sheet, {
    loaded: true,
    section_count: (sheet.sections || []).length,
  });
  if (idx >= 0) list[idx] = meta;
  else list.push(meta);
  (detailedResultsData.categories || []).forEach((cat) => {
    (cat.sheets || []).forEach((s) => {
      if (s.name === sheet.name) {
        s.row_count = sheet.row_count;
        s.section_count = (sheet.sections || []).length;
        s.loaded = true;
      }
    });
  });
}
async function loadDetailedResults(force = false) {
  if (detailedResultsLoading && detailedResultsIndexInFlight)
    return detailedResultsIndexInFlight;
  if (detailedResultsData && !force) {
    const name = chooseDefaultDetailedSheet();
    if (name && !detailedResultSheets[name])
      loadDetailedResultSheet(name, false);
    return Promise.resolve(detailedResultsData);
  }
  detailedResultsLoading = true;
  detailedResultsError = "";
  detailedResultSheetError = "";
  if (force) {
    detailedResultSheets = {};
    detailedResultSheetInFlight = {};
    activeDetailedSheet = "";
  }
  startDetailedResultsProgress("index");
  detailedResultsIndexInFlight = (async () => {
    try {
      const out = await api("/api/detailed-results?index=1", {
        timeoutMs: 30000,
      });
      detailedResultsProgress = {
        active: true,
        pct: 96,
        phase: "Rendering explorer navigation",
        detail:
          "Preparing sheet navigation. Selected sheet data loads on demand.",
        startedAt: detailedResultsProgress.startedAt,
        mode: "index",
      };
      detailedResultsData = out;
      if (out && out.success) {
        chooseDefaultDetailedSheet();
      } else {
        detailedResultsError =
          (out && out.error) || "Detailed results are not available.";
      }
    } catch (e) {
      detailedResultsData = null;
      const msg = e && e.message ? e.message : String(e);
      detailedResultsError =
        msg.toLowerCase().includes("timed out") || msg.includes("aborted")
          ? "Results index loading timed out. The workbook may be unavailable or the app may be stuck opening it. Try Refresh results or rebuild reports."
          : msg;
    } finally {
      detailedResultsLoading = false;
      detailedResultsIndexInFlight = null;
      stopDetailedResultsProgress(detailedResultsError ? 0 : 100);
      if (_isViewingDetailedResults()) renderMain();
      else renderSteps();
      if (!detailedResultsError && activeDetailedSheet)
        loadDetailedResultSheet(activeDetailedSheet, force);
    }
  })();
  return detailedResultsIndexInFlight;
}

function setDetailedResultSheet(name) {
  // Only auto-open sidebar on very first visit
  if (localStorage.getItem("workbookNavOpened") === null) {
    localStorage.setItem("workbookNavOpened", "1");
    setDetailedResultsNavOpen(true);
  }
  activeStep = "detailed_results";
  activeDetailedSheet = String(name || "");
  saveWorkbookViewState();
  detailedResultSheetError = "";
  renderMain();
  loadDetailedResultSheet(activeDetailedSheet, false);
  setTimeout(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, 0);
}
function toggleDetailColumnGroup(key) {
  detailedColumnGroupsOpen[key] = detailedColumnGroupsOpen[key] === false;
  saveWorkbookViewState();
  renderMain();
}
function setAllDetailColumnGroups(keysStr, open) {
  keysStr
    .split(",")
    .filter(Boolean)
    .forEach((k) => {
      detailedColumnGroupsOpen[k] = !!open;
    });
  saveWorkbookViewState();
  setTimeout(renderMain, 0);
}
// DOM-based column group toggle — no re-render; mutates CSS classes directly.
function toggleDetailColGroup(th) {
  const table = th.closest("table");
  if (!table) return;
  const gi = th.dataset.group;
  const label = th.dataset.groupLabel || "";
  const wasCollapsed = th.classList.contains("collapsed"); // Only toggle cells tagged with data-col-group (summary cols with .cg-summary stay visible always)
  table.querySelectorAll('[data-col-group="' + gi + '"]').forEach(function (c) {
    c.classList.toggle("cg-hidden", !wasCollapsed);
  });
  th.classList.toggle("collapsed", !wasCollapsed);
  const lbl = th.querySelector(".col-group-toggle-label");
  if (lbl) lbl.textContent = (wasCollapsed ? "▼ " : "▶ ") + label;
  _updateDetailGroupStatus(th);
}

function expandAllDetailGroups(btn) {
  const wrap = btn.closest(".detail-single-table-wrap");
  if (!wrap) return;
  const table = wrap.querySelector("table");
  if (!table) return;
  table.querySelectorAll(".detail-col-group-th").forEach(function (th) {
    const gi = th.dataset.group;
    const label = th.dataset.groupLabel || "";
    table
      .querySelectorAll('[data-col-group="' + gi + '"]')
      .forEach(function (c) {
        c.classList.remove("cg-hidden");
      });
    th.classList.remove("collapsed");
    const lbl = th.querySelector(".col-group-toggle-label");
    if (lbl) lbl.textContent = "▼ " + label;
  });
  _updateDetailGroupStatus(btn);
}
function collapseAllDetailGroups(btn) {
  const wrap = btn.closest(".detail-single-table-wrap");
  if (!wrap) return;
  const table = wrap.querySelector("table");
  if (!table) return;
  table.querySelectorAll(".detail-col-group-th").forEach(function (th) {
    const gi = th.dataset.group;
    const label = th.dataset.groupLabel || "";
    table
      .querySelectorAll('[data-col-group="' + gi + '"]')
      .forEach(function (c) {
        c.classList.add("cg-hidden");
      });
    th.classList.add("collapsed");
    const lbl = th.querySelector(".col-group-toggle-label");
    if (lbl) lbl.textContent = "▶ " + label;
  });
  _updateDetailGroupStatus(btn);
}
// Toolbar-level control: expands every column-group table on the current
// sheet in one click, since a sheet can hold several sectioned tables and
// each otherwise needs its own "Expand all" click (U5).
function expandAllDetailColumnsOnPage() {
  document
    .querySelectorAll(".detailed-results .detail-single-table-wrap")
    .forEach(function (wrap) {
      const expandBtn = wrap.querySelector(
        '.detail-col-group-bar-btns button[onclick^="expandAllDetailGroups"]',
      );
      if (expandBtn) expandAllDetailGroups(expandBtn);
    });
}

if (typeof window !== "undefined" && !window.RetirementNavigation) {
  window.RetirementNavigation = {
    renderNav: function () {
      return "";
    },
    setStep: function (ctx, id) {
      ctx.setActiveStep(id);
      ctx.renderSteps();
      ctx.renderMain();
      ctx.showStepHelp(id);
      return false;
    },
    wireStepNavigation: function () {
      return false;
    },
    setNavSearch: function (ctx, q) {
      ctx.setNavSearchText(q || "");
      ctx.renderSteps();
      return false;
    },
    updateSearchToggle: function () {
      return false;
    },
    setSearchScope: function (ctx, scope) {
      ctx.setSearchScope(scope || "current");
      ctx.renderMain();
      return false;
    },
    setCombinedSearch: function (ctx, q) {
      ctx.setSearchText(q || "");
      ctx.renderMain();
      return false;
    },
    focusableEntries: function () {
      return [];
    },
  };
}
function renderNav() {
  return window.RetirementNavigation.renderNav(navigationContext());
}

function showSpendingModelLoadOverlay() {
  setBuildOverlay(
    true,
    "Loading Spending Model",
    "Reading transaction history and computing category rollups. This can take a few seconds on large transaction histories.",
    "waiting", "loadSpendingModel",
  );
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.add("no-cancel");
}
function hideSpendingModelLoadOverlay() {
  const overlay = document.getElementById("buildOverlay");
  if (overlay) overlay.classList.remove("no-cancel");
  hideBuildOverlay();
}

function catEffectiveBudget(catId, y) {
  if (categoryBudgetMode[catId] === "detail" || catDetailLines(catId).length) return catDetailSum(catId, y); // #344: lines win; stored total may hold other years
  if (hasExplicitBudget(catId))
    return budgetAmount(taxBudget[catId].annual_budget);
  return catDetailSum(catId, y);
}
function groupModelData(tt, grp) {
  const types =
    spendingModelData && Array.isArray(spendingModelData.tracking_types)
      ? spendingModelData.tracking_types
      : [];
  const type = types.find(
    (t) => String(t.tracking_type || "") === String(tt || ""),
  );
  if (!type) return null;
  return (
    (type.groups || []).find(
      (g) => String(g.group || "") === String(grp || ""),
    ) || null
  );
}

function restoreGroupBudgetModes() {
  groupBudgetMode = {};
  Object.keys(taxBudget || {}).forEach((k) => {
    if (k.startsWith("grp::")) {
      const m = (taxBudget[k] || {})._mode;
      if (m) groupBudgetMode[k.substring(5)] = m;
    }
  });
}

async function recoverPriorSpendingBudget() {
  if (
    !(await showInAppConfirm(
      "Fills missing and zero budget rows with previously saved values. Current nonzero edits will be preserved.",
      {
        title: "Recover Budget Values",
        confirmLabel: "Recover",
        variant: "warn",
      },
    ))
  )
    return;
  try {
    const out = await api("/api/spending/budget/recover", {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (!out || out.success === false)
      throw new Error((out && out.error) || "Recovery failed.");
    clearSpendingCaches();
    await Promise.all([
      loadTaxonomy(true),
      loadSpendingModel(true),
      loadBudgetLines(true),
      loadTaxonomyBudget(true),
    ]);
    showMessage(
      "Recovered " +
        (out.recovered || 0) +
        " budget row" +
        ((out.recovered || 0) === 1 ? "" : "s") +
        ".",
    );
    renderMain();
  } catch (e) {
    showMessage("Error recovering budget values: " + e.message, "error");
  }
}

async function hideUnusedTemplateCategories() {
  if (
    !(await showInAppConfirm(
      "Categories with transaction aliases, detail lines, or budget dollars will stay loaded.",
      {
        title: "Hide Unused Categories",
        confirmLabel: "Hide Unused",
        variant: "warn",
      },
    ))
  )
    return;
  api("/api/spending/hide-unused-templates", { method: "POST", body: "{}" })
    .then(function (out) {
      showMessage(
        ((out && out.count) || 0) + " unused template categories hidden.",
      );
      clearSpendingCaches();
      loadTaxonomy(true);
      loadSpendingModel(true);
      loadTaxonomyBudget(true);
      loadBudgetLines(true);
    })
    .catch(function (e) {
      showMessage("Error hiding templates: " + e.message, "error");
    });
}

function renderSpendingDashboardOrLoad() {
  if (typeof renderSpendingDashboard === "function")
    return renderSpendingDashboard();
  if (!window.__spendingDashboardLoading) {
    window.__spendingDashboardLoading = true;
    const s = document.createElement("script");
    s.src = "js/spending_dashboard.js?v=10";
    s.onload = () => {
      window.__spendingDashboardLoading = false;
      renderMain();
    };
    s.onerror = () => {
      window.__spendingDashboardLoading = false;
      showMessage("Error loading spending tracker module.", "error");
    };
    document.head.appendChild(s);
  }
  return '<div class="question"><b>Loading Spending Tracker…</b><p>Initializing the spending dashboard module.</p></div>';
}
window.setPlanReportSection = function (id) {
  activePlanReportSection = id;
  renderMain();
};
function renderStrategyTabs(step, tabs, active) {
  return tabBarHtml(step, tabs.map((t) => [tabSlug(t), esc(t === "This year" ? String(selectedSpendingYear()) : t)]), tabSlug(active), "selectStrategyTab", "Workspace sections");
}
window.selectStrategyTab = (slug, step) => setStrategyTab(step, (STRATEGY_TABS[step] || []).find((t) => tabSlug(t) === slug));
// Generic tab registry for "workspace" steps that tab-switch between what
// used to be several separate nav steps -- keyed by the merged step's own
// id, reused by getStrategyTab/setStrategyTab/goToStrategyTab/renderStrategyTabs
// below regardless of which workspace it's for.
// #338 W-C: Actual Spending (ytd_transactions + spending_dashboard) is the only one left.
const STRATEGY_TABS = {
  actual_spending: ["This year", "Analysis"],
};

// Shared left-nav sub-tab strip for any STRATEGY_TABS-registered workspace step.
function renderWorkspaceSubtabsNav(stepId) {
  const activeTab = getStrategyTab(stepId);
  return `<div class="nav-subtabs">${STRATEGY_TABS[stepId].map((tab) => `<button class="nav-subtab${activeStep === stepId && activeTab === tab ? " active" : ""}" type="button"${!planLoaded ? " disabled" : ""} onclick="goToStrategyTab('${escJs(stepId)}','${escJs(tab)}')">${esc(tab === "This year" ? String(selectedSpendingYear()) : tab)}</button>`).join("")}</div>`;
}
function getStrategyTab(step) {
  const tabs = STRATEGY_TABS[step] || [];
  try {
    const saved = localStorage.getItem(strategyTabKey(step));
    if (tabs.includes(saved)) return saved;
  } catch (_e) {}
  return tabs[0] || "";
}
function setStrategyTab(step, tab) {
  const tabs = STRATEGY_TABS[step] || [];
  const next = tabs.includes(tab) ? tab : tabs[0] || "";
  try {
    localStorage.setItem(strategyTabKey(step), next);
  } catch (_e) {}
  renderMain();
}
// goToStrategyTab moved to dashboard_decomp_row_model.js (ticket 290, to fit
// the size ratchet after its overlay-ordering fix) -- it is still reachable
// as a bare global via that file's own window bridge, matching every other
// cross-module onclick target in this codebase.
const SPENDING_WORKFLOW_STEPS = [
  { label: "Spending Model", stepId: "spending_core" },
  { label: "Import Transactions", stepId: "ytd_transactions" },
  { label: "Review vs Plan", stepId: "spending_dashboard" },
  { label: "Sync to Plan", stepId: null },
];
const SPENDING_WORKFLOW_INDEX = {
  spending_core: 0,
  actual_spending: 1,
  ytd_transactions: 1,
  spending_dashboard: 2,
};
function renderSpendingWorkflowBanner(stepId) {
  // ytd_transactions/spending_dashboard redirect onto actual_spending's two
  // tabs (navigation.js's WORKSPACE_TAB_REDIRECTS), so resolve the stage
  // from the current tab there.
  let effectiveStepId = stepId;
  if (stepId === "actual_spending")
    effectiveStepId = getStrategyTab(stepId) === "Analysis" ? "spending_dashboard" : "ytd_transactions";
  const activeIdx = SPENDING_WORKFLOW_INDEX[effectiveStepId] ?? -1;
  if (activeIdx < 0) return "";
  const parts = [];
  SPENDING_WORKFLOW_STEPS.forEach((s, i) => {
    if (i > 0) parts.push(`<span class="spending-step-arrow">›</span>`);
    const isDone = i < activeIdx;
    const isActive = i === activeIdx;
    const cls = `spending-step${isActive ? " active" : isDone ? " done" : ""}`;
    const icon = isDone ? "✓" : isActive ? "▶" : "○";
    const label = s.stepId
      ? `<button class="link-button" type="button" data-step-id="${esc(s.stepId)}">${esc(s.label)}</button>`
      : esc(s.label);
    parts.push(
      `<div class="${cls}"><span class="step-icon">${icon}</span>${label}</div>`,
    );
  });
  return `<div class="spending-workflow-banner">${parts.join("")}</div>`;
}
function pageStatusHtml(stepId) {
  const st = stepStats(stepId);
  if (!planLoaded)
    return '<span class="page-status not-started">○ Not Started</span>';
  if (st.missing && st.missing.length)
    return `<span class="page-status needs-work">● Needs ${st.missing.length}</span>`;
  if (st.dirty && st.dirty.length)
    return '<span class="page-status in-progress">● Edited</span>';
  if (st.required && st.required.length)
    return '<span class="page-status complete">✓ Complete</span>';
  return '<span class="page-status in-progress">● Has Data</span>';
}
function primaryActionForStep(stepId) {
  if (stepId === "reports_and_review") {
    const canBuild = reportsAndReviewCanBuild();
    const artifactsReady = planStateArtifactsReady();
    // data-requires-edit/data-requires-artifacts tell setAppControls()
    // (row_model.js) to keep enforcing these buttons' own disabled
    // conditions on every render, not just the initial one -- see its
    // comment for why the plain ${cond ? "" : " disabled"} string alone
    // doesn't survive that call.
    return (
      `<button class="btn primary" type="button" data-requires-app="1" data-requires-edit="1" onclick="runBuild(false)"${canBuild ? "" : " disabled"}>Build Reports</button>` +
      `<button class="btn" type="button" data-step-id="detailed_results">View Workbook</button>` +
      `<button class="btn" type="button" data-requires-app="1" data-requires-artifacts="1" onclick="reportsAndReviewDownloadWorkbook()"${artifactsReady ? "" : " disabled"}>Download Workbook</button>`
    );
  }
  if (stepId === "planning_workbench")
    return `<button class="btn primary" type="button" onclick="planningCaseCreate('manual')">Save Case</button>`;
  if (hasUnsavedPlanChanges())
    return '<button class="btn primary" type="button" onclick="saveAll(true)">Save Changes</button>';
  return '<button class="btn" type="button" data-step-id="reports_and_review">Open Build & Results</button>';
}
// #285: preserve focus (and, when safe, selection) across the innerHTML
// replace that renderMain() performs below. This is a GENERAL fix, not a
// Workbook-Formatting-only patch: every field in this app that autosaves on
// change and then calls renderMain() synchronously (there are many --
// Holdings' account filter, several spending/YTD fields, workbook column
// widths...) has the same trap armed, since `#mainPane.innerHTML = content`
// destroys and rebuilds every node in the pane, including whatever was just
// focused. Any element that wants to survive a re-render opts in with a
// stable `data-focus-key` attribute; nothing else is touched. This must be a
// no-op -- never steal focus somewhere the user did not ask for -- when
// nothing was focused inside #mainPane, when the focused node has no
// data-focus-key, or when that key does not resolve to anything after the
// render.
let renderMain = function() {
  renderSteps();
  renderMeta();
  updateUnsaved();
  // UX-008 (WI-508): one plan-independent list, shared with navigation.js's router.
  if ((!planLoaded && !planIndependentSteps().includes(activeStep)) || activeStep === "start") {
    document.getElementById("mainPane").innerHTML = renderWelcome();
    setAppControls(appReady);
    showStepHelp("start");
    return;
  }
  const st = STEPS.find((s) => s.id === activeStep) || STEPS[0];
  const _stIdx = visibleSteps().findIndex((x) => x.id === st.id) + 1;
  const _eyebrow = ["Track & Reconcile", "Settings", "Analyze"].includes(
    st.group,
  ) && !/^strategy_/.test(st.id)
    ? st.group
    : st.group === null
      ? "Compare & Decide"
      : `Step ${_stIdx} of ${visibleSteps().length}`;
  let content = `<div class="pane-head"><div class="eyebrow">${_eyebrow}</div><div class="page-title-row"><h2>${esc(st.title)}</h2>${window.pageHelpButtonHtml ? window.pageHelpButtonHtml(st.id) : ""}${pageStatusHtml(st.id)}</div>${pageSaveModeHtml(st.id)}<div class="pane-actions"><button class="btn" type="button" data-step-id="planning_workbench">Compare & Decide</button>${primaryActionForStep(st.id)}`;
  if (st.id === "review")
    content += `<button class="btn good" data-requires-app="1" onclick="downloadWithBuild('/api/xlsx','Workbook')">Download Workbook</button>`;
  content += `</div></div>`;
  content += inactiveValuesPanel(activeStep);
  content += pageRecommendationsHtml(activeStep);
  if (SPENDING_WORKFLOW_INDEX[activeStep] !== undefined) {
    content += renderSpendingWorkflowBanner(activeStep);
  }
  if (activeStep === "start") content += renderWelcome() + (window.renderYearEndBanner ? window.renderYearEndBanner() : "");
  else if (activeStep === "spending_core") content += renderCoreSpendingUnified();
  else if (activeStep === "actual_spending")
    content += window.renderActualSpendingWorkspace(STRATEGY_TABS.actual_spending);
  else if (activeStep === "lifestyle_spending")
    content += renderLargeDiscretionaryBudgetPage();
  else if (activeStep === "spending_travel")
    content += renderTravelBudgetPage();
  else if (activeStep === "spending_travel_extras")
    content += renderLargeDiscretionaryBudgetPage();
  else if (activeStep === "spending_setup") content += renderSpendingSetup();
  else if (activeStep === "income_work") content += renderIncomeWork();
  else if (activeStep === "income_retirement")
    content += renderRetirementIncome();
  else if (activeStep === "strategy_optimize") content += renderStrategyOptimize();
  else if (activeStep === "strategy_stress") content += renderStrategyStress();
  else if (activeStep === "strategy_scenarios")
    content += renderStrategyScenarios();
  else if (activeStep === "strategy_workbench")
    content += renderStrategyWorkbench();
  else if (activeStep === "reports_and_review")
    content += renderReportsAndReview();
  else if (activeStep === "scenarios")
    content += analysisFrame(renderScenarios(), "strategy");
  else if (activeStep === "monte_carlo_options")
    content += analysisFrame(renderMonteCarloOptions(), "stress");
  else if (activeStep === "divorce_options")
    content += analysisFrame(renderDivorceOptions(), "stress");
  else if (activeStep === "entity_charitable")
    content += analysisFrame(renderEntityCharitable(), "strategy");
  else if (activeStep === "survivor_stress")
    content += analysisFrame(renderSurvivorStress(), "stress");
  else if (activeStep === "ltc_stress") content += analysisFrame(renderLtcStress(), "stress");
  else if (activeStep === "cash_accounts") content += renderCashAccounts(); else if (activeStep === "holdings") content += renderHoldings();
  else if (activeStep === "assets_home_cash") content += renderAssetsCashReserves();
  else if (activeStep === "assets_special") content += renderAssetsSpecial();
  else if (activeStep === "rental_properties") content += renderRentalProperties();
  else if (activeStep === "monarch_reconciliation") content += renderMonarchReconciliation();
  else if (activeStep === "sales_ledger") content += renderSalesLedger(); else if (activeStep === "year_end") content += window.renderYearEnd();
  else if (activeStep === "family_business") content += renderFamilyBusiness(); else if (activeStep === "account_tax_basis") content += renderAccountTaxBasis();
  // #329/#330 W9: HELOC moved from Strategy → Assets & Protection (a plan
  // input against a held asset, not an optimizer). Same content, same
  // analysisFrame wrapper it always had inside Optimize's strategySection --
  // only the nav entry point changed, from an embedded section to a direct
  // step.
  else if (activeStep === "heloc_strategy")
    content += analysisFrame(renderHelocOptimizePanel(), "strategy");
  else if (activeStep === "estate") content += renderEstateWithAnnuityLink();
  else if (activeStep === "annuity_death_benefits")
    content += renderSpecialIncomeAnnuitiesInsurance();
  else if (activeStep === "roth_conversion")
    content += analysisFrame(renderRothConversion(), "strategy");
  else if (activeStep === "system_configuration")
    content += renderSystemConfiguration();
  else if (activeStep === "workbook_formatting")
    content += renderWorkbookFormatting();
  else if (activeStep === "optional_functions")
    content += renderOptionalFunctions();
  else if (activeStep === "review") content += renderReview();
  else if (activeStep === "allocation_policy")
    content += renderAllocationPolicy();
  else if (activeStep === "allocation_assets")
    content += analysisFrame(renderAllocationRecommendation(), "strategy") + `<details class="decide-embed-sub" open><summary>Allocation policy settings</summary>${renderAllocationPolicy()}</details>`;
  else if (activeStep === "build_impact") content += renderBuildImpactPage();
  else if (activeStep === "detailed_results")
    content += renderDetailedResults();
  else if (activeStep === "plan_data_report") content += renderPlanDataReport();
  else if (activeStep === "household_people" && !searchText.trim())
    content += renderHouseholdPeople();
  else content += renderFields(activeStep);
  content += offFeaturesLineHtml(activeStep);
  if (SPENDING_COMPLETION[activeStep])
    content += spendingFlowFooterHtml(activeStep);
  if (!SPENDING_COMPLETION[activeStep]) content += suggestedNext(activeStep);
  content += renderNav();
  const _dKey = function (d) {
    const dk = d.getAttribute("data-dkey");
    if (dk) return "k:" + dk;
    const b = d.querySelector("summary b");
    if (b) return "b:" + b.textContent.trim();
    const s = d.querySelector("summary");
    return s ? "s:" + s.textContent.trim() : "";
  };
  const _dOpen = {};
  document.querySelectorAll("#mainPane details").forEach(function (d) {
    const k = _dKey(d);
    if (k) _dOpen[k] = d.open;
  });
  // #285: preserve focus (and, when safe, selection) across the innerHTML
  // replace below -- see captureMainPaneFocus/restoreMainPaneFocus above for
  // the guards (no-op when nothing focused, when focus is outside
  // #mainPane, when the node has no data-focus-key, or when the key does
  // not resolve after re-render). Capture must happen BEFORE the innerHTML
  // write and restore AFTER it, synchronously within this call -- no await
  // may be introduced between them.
  const _mainPane = document.getElementById("mainPane");
  const _focusState = captureMainPaneFocus(_mainPane);
  _mainPane.innerHTML = content;
  document.querySelectorAll("#mainPane details").forEach(function (d) {
    const k = _dKey(d);
    if (k && Object.prototype.hasOwnProperty.call(_dOpen, k))
      d.open = _dOpen[k];
  });
  restoreMainPaneFocus(_focusState);
  setAppControls(appReady);
  showStepHelp(activeStep);
  window.RPHooks?.run("renderMain");
};

function wireStepNavigation() {
  return window.RetirementNavigation.wireStepNavigation(navigationContext());
}
function setNavSearch(q) {
  return window.RetirementNavigation.setNavSearch(navigationContext(), q);
}
function updateSearchToggle() {
  return window.RetirementNavigation.updateSearchToggle(navigationContext());
}
function setSearchScope(scope) {
  return window.RetirementNavigation.setSearchScope(navigationContext(), scope);
}
function setCombinedSearch(q) {
  return window.RetirementNavigation.setCombinedSearch(navigationContext(), q);
}
let statusTimer = null;

// Contextual help Phase 1: help_registry.js (RPHelp) decides the open state on arrival and keeps
// pinned field/section help across re-renders; force = an explicit "?" / Step Help request.
let showStepHelp = function(id, force) {
  if (!window.RPHelp) ensureHelpPanelVisible();
  else if (!window.RPHelp.arrive(id, force)) return;
  const link = stepHelpLinkHtml(STEPS.find((x) => x.id === id));
  document.getElementById("helpPanel").innerHTML =
    (window.RPHelp?.pageHtml(id) || window.RPHelp?.pageHtml("start") || "") + (link ? `<p class="small">${link.trim()}</p>` : "");
  window.RPHooks?.run("showStepHelp", id);
};
function fieldDefaultMeaning(row) {
  const label = humanLabel(row.label, row);
  const l = norm(row.label),
    s = norm(row.section),
    sub = norm(row.subsection),
    kind = valueKind(row),
    group = friendlyGroup(row);
  if (l.includes("name") || l.includes("beneficiary") || l.includes("owner"))
    return `Identifies the person, entity, account owner, or planning goal associated with ${label}. This label lets the workbook separate otherwise similar rows and attach cash flows, assets, taxes, or benefits to the right household context.`;
  if (l.includes("dob") || l.includes("birth"))
    return `Records the actual birth date used to calculate age-based rules such as retirement timing, Social Security, Medicare, RMDs, survivor periods, and planning horizon.`;
  if (l.includes("date") || l.includes("year") || l.includes("age"))
    return `Places ${label} on the model timeline so the projection knows when the related income, expense, benefit, tax rule, account change, or planning event starts, ends, or is evaluated.`;
  if (l.includes("filing_status"))
    return "Selects the tax filing status used to apply federal and state tax brackets, deductions, Medicare thresholds, and survivor-year tax treatment.";
  if (l.includes("state") || l.includes("residency"))
    return `Specifies the state or residency assumption used for state income tax, estate-tax exposure, relocation analysis, and report labeling.`;
  if (
    l.includes("salary") ||
    l.includes("w2") ||
    l.includes("self_employment") ||
    l.includes("income") ||
    l.includes("earnings") ||
    l.includes("benefit") ||
    s.includes("income")
  )
    return `Describes a cash inflow the household expects to receive. The projection uses it to fund spending before drawing portfolio assets and to calculate taxable income, payroll tax, Roth conversion room, Medicare thresholds, and lifetime taxes.`;
  if (
    l.includes("spending") ||
    l.includes("expense") ||
    l.includes("premium") ||
    l.includes("cost") ||
    l.includes("tax") ||
    l.includes("tuition") ||
    l.includes("travel") ||
    l.includes("vacation") ||
    l.includes("wedding") ||
    l.includes("home_project")
  )
    return `Describes a cash outflow the plan must fund. The projection uses it to determine annual withdrawal needs, interim liquidity pressure, Monte Carlo failures, terminal net worth, and lifetime-tax side effects.`;
  if (
    l.includes("asset") ||
    l.includes("account") ||
    l.includes("balance") ||
    l.includes("value") ||
    l.includes("basis") ||
    l.includes("holding") ||
    s.includes("assets")
  )
    return `Quantifies or classifies an asset, account, holding, or basis item. The model uses it to set starting net worth, liquidity, asset allocation, tax-lot gain/loss estimates, estate values, and account-level reporting.`;
  if (
    l.includes("debt") ||
    l.includes("loan") ||
    l.includes("mortgage") ||
    l.includes("liability") ||
    l.includes("principal")
  )
    return `Describes an amount owed, payment obligation, interest assumption, or payoff timing. It reduces net worth and can create recurring cash-flow needs until the liability is repaid.`;
  if (
    l.includes("contribution") ||
    l.includes("saving") ||
    l.includes("deferral")
  )
    return `Defines money expected to move into an account or savings vehicle. Contributions can improve future net worth but may reduce current cash flow and change taxable income or payroll deductions.`;
  if (
    l.includes("withdrawal") ||
    l.includes("distribution") ||
    l.includes("rmd")
  )
    return `Defines money expected to leave an account or the rule used to take required distributions. It can affect taxable income, cash-flow funding, account depletion, and Medicare thresholds.`;
  if (
    kind === "percent" ||
    l.includes("rate") ||
    l.includes("pct") ||
    l.includes("growth") ||
    l.includes("inflation") ||
    l.includes("return") ||
    l.includes("yield") ||
    l.includes("volatility") ||
    l.includes("correlation")
  )
    return `Sets a percentage-based assumption that scales a projection behavior such as growth, inflation, return, tax rate, allocation, volatility, correlation, or guardrail headroom.`;
  if (l.includes("roth") || sub.includes("roth"))
    return `Controls a Roth conversion or Roth-scoring assumption used to compare current taxes against future RMDs, survivor tax compression, Medicare thresholds, estate exposure, and Roth legacy value.`;
  if (
    l.includes("allocation") ||
    l.includes("target") ||
    l.includes("optimizer") ||
    s.includes("asset_class")
  )
    return `Controls how an asset class or optimizer rule participates in the recommended portfolio. It can change target allocation, drift, trade size, tax-aware rebalancing, and whether existing non-liquid assets cover a sleeve.`;
  if (
    l.includes("insurance") ||
    l.includes("ltc") ||
    l.includes("death_benefit") ||
    l.includes("survivor")
  )
    return `Describes a protection or survivor-planning assumption. It helps the workbook measure risk transfer, late-life care exposure, survivor income, estate value, and downside liquidity needs.`;
  if (
    l.includes("pricing") ||
    l.includes("ticker") ||
    l.includes("symbol") ||
    s.includes("market")
  )
    return `Identifies how a holding or market-data input should be valued. Accurate pricing supports account totals, allocation drift, tax-lot gain/loss estimates, and trade recommendations.`;
  if (s.includes("ytd"))
    return `Classifies year-to-date activity or an account balance so the YTD dashboard can compare actual transactions, prior-year balances, current values, income extrapolation, spending categories, and growth diagnostics.`;
  if (s.includes("monte_carlo") || l.includes("success_probability"))
    return `Controls how the model tests uncertain future returns and spending paths instead of relying only on the base projection. It influences probability of success, downside wealth, liquidity failure timing, and build duration.`;
  if (kind === "currency")
    return `Records a dollar amount used by ${group}. The model treats the amount as cash flow, asset value, liability, tax, benefit, or reserve depending on the surrounding page and row context.`;
  if (kind === "number")
    return `Records a numeric planning assumption used by ${group}. The number may represent a count, age, year, limit, ranking, or model setting depending on the label and nearby fields.`;
  return `Documents the ${label} assumption within ${group}. The projection reads it with nearby fields to classify, time, or quantify this part of the household plan and carry the result into workbook outputs.`;
}

function fieldConnection(row) {
  const l = norm(row.label),
    s = norm(row.section),
    sub = norm(row.subsection);
  if (l.includes("retirement"))
    return "This connects work income, savings, healthcare bridge costs, withdrawals, Social Security timing, and Monte Carlo sequence risk.";
  if (
    l.includes("spending") ||
    l.includes("expense") ||
    l.includes("travel") ||
    l.includes("vacation") ||
    l.includes("wedding")
  )
    return "This connects to annual cash-flow needs, withdrawals, YTD spending comparisons, Planning Levers, terminal net worth, and probability of success.";
  if (
    l.includes("income") ||
    l.includes("salary") ||
    l.includes("w2") ||
    l.includes("self_employment")
  )
    return "This connects to annual cash flow, payroll taxes, savings capacity, taxable income, Roth conversion room, and lifetime taxes.";
  if (l.includes("roth") || sub.includes("roth"))
    return "This connects to current taxable income, future RMDs, IRMAA guardrails, survivor tax compression, Roth legacy value, and the Roth comparison table.";
  if (l.includes("irmaa"))
    return "This connects MAGI to Medicare premium tiers and can limit Roth conversions or other income-triggering actions.";
  if (
    l.includes("allocation") ||
    l.includes("target") ||
    s.includes("asset_class") ||
    s.includes("asset_allocation")
  )
    return "This connects holdings, capital-market assumptions, user targets, optimizer targets, non-liquid coverage, drift, and trade recommendations.";
  if (l.includes("mortgage") || l.includes("real_estate"))
    return "This connects housing value, debt, property-tax spending, liquidity pressure, net worth, and possible home-sale scenarios.";
  if (l.includes("tax") || s.includes("tax"))
    return "This connects taxable income, deductions, brackets, estate exposure, Roth scoring, and lifetime-tax reporting.";
  if (
    l.includes("premium") ||
    s.includes("wellness") ||
    s.includes("insurance") ||
    s.includes("ltc")
  )
    return "This connects annual spending, survivor and LTC stress tests, protection analysis, and late-life liquidity needs.";
  if (s.includes("ytd"))
    return "This connects imported transactions, account mapping, current values, prior-year balances, spending charts, income extrapolation, and growth diagnostics.";
  if (s.includes("monte_carlo"))
    return "This connects simulation assumptions, build time, probability of success, downside wealth ranges, and liquidity-failure diagnostics.";
  return `This value sits in ${esc(friendlyGroup(row))}. Review nearby fields in the same page because they are usually read together when the projection, workbook, or recommendation is built.`;
}
function fieldLikelyImpact(row, g) {
  const base = String(g.impact || "");
  const consider = String(g.consider || "");
  const kind = valueKind(row);
  const l = norm(row.label);
  let directional = "";
  if (kind === "currency") {
    if (
      hasAny(l, [
        "expense",
        "spending",
        "premium",
        "tax",
        "mortgage",
        "debt",
        "liability",
      ])
    )
      directional =
        "Higher values generally reduce free cash flow, terminal net worth, and probability of success; lower values generally improve them, unless the reduction removes needed protection.";
    else if (
      hasAny(l, [
        "income",
        "salary",
        "benefit",
        "asset",
        "balance",
        "value",
        "contribution",
      ])
    )
      directional =
        "Higher values generally improve cash flow or net worth, though they may also increase taxes, IRMAA exposure, or concentration risk depending on the field.";
  } else if (kind === "percent") {
    directional =
      "Higher percentages magnify the related assumption. Higher return or contribution rates may improve TNW, while higher inflation, tax, volatility, spending growth, or premium growth usually hurts success and/or lifetime taxes.";
  } else if (
    /boolean/i.test(String(row.schema?.type || "")) ||
    /yes\/no/i.test(String(row.units || ""))
  ) {
    directional =
      "Changing No to Yes usually activates this assumption in the build; changing Yes to No usually removes it. Review the affected report section after rebuilding.";
  }
  if (!directional)
    directional =
      "Changing this value can affect cash flow, terminal net worth, lifetime taxes, interim liquidity, risk metrics, recommendations, or workbook narratives depending on how the field is used.";
  return [base, directional, consider].filter(Boolean).join(" ");
}
async function fetchWithTimeout(url, opts = {}, timeoutMs = 1200) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    return await fetch(url, { ...opts, signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}
let appCheckPromise = null;
function checkAppStatus(show = false) {
  // A concurrent caller must await the SAME in-flight check rather than
  // bailing out with whatever appReady happened to be at that instant --
  // returning the stale flag here starved every api() call made during the
  // brief window before the very first ping resolves (e.g. loadCanonicalGlossary's
  // api("/api/glossary") kicks off the first checkAppStatus(false); the explicit
  // startup checkAppStatus(true) two lines later, and everything chained off
  // it -- build/status, refreshLocalBackupStatus, prefs/autoload -- used to
  // see appCheckInFlight already true and each immediately throw "Application
  // is not available" instead of waiting the ~tens of ms for the real ping).
  if (appCheckPromise) return appCheckPromise;
  appCheckPromise = _checkAppStatusRun(show).finally(function () {
    appCheckPromise = null;
  });
  return appCheckPromise;
}
async function _checkAppStatusRun(show) {
  const wasOnline = appReady;
  if (!show && (detailedResultsLoading || detailedResultSheetLoading)) {
    const busy = document.getElementById("appStatus");
    if (busy && appReady) {
      busy.className = "status ok";
      busy.textContent = "Ready";
    }
    return appReady;
  }
  const s = document.getElementById("appStatus");
  if (s && show && !appReady) {
    s.className = "status";
    s.textContent = "Starting...";
  }
  const bases = [apiBase || "", ...(window.RetirementRemote?.enabled ? [] : ["http://127.0.0.1:5050"])].filter(
    (v, i, a) => a.indexOf(v) === i,
  );
  for (const b of bases) {
    try {
      const res = await fetchWithTimeout(
        b + "/api/ping",
        { cache: "no-store" },
        2500,
      );
      if (res && res.ok) {
        apiBase = b;
        window.__retirementApiBase = b;
        if (window.RetirementApiClient) window.RetirementApiClient.setBase(b);
        appReady = true;
        if (!csrfToken) try { const sj = await api("/api/auth/session"); if (sj && sj.csrf_token) csrfToken = sj.csrf_token; } catch (_e) {}
        const ok = document.getElementById("appStatus");
        if (ok) {
          ok.className = "status ok";
          ok.textContent = "Ready";
        }
        setAppControls(true);
        if (wasOnline !== true) {
          try {
            renderSteps();
          } catch (_e) {}
        }
        if (show) showMessage("Application is ready.");
        return true;
      }
    } catch (e) {}
  }
  appReady = false;
  const el = document.getElementById("appStatus");
  if (el) {
    el.className = "status bad";
    el.textContent = "Unavailable";
  }
  setAppControls(false);
  if (wasOnline !== false) {
    try {
      renderSteps();
    } catch (_e) {}
  }
  if (show)
    showMessage("Application is not available. Try restarting.", "error");
  return false;
}

function normalizeValueForSave(row, value) {
  return saveValueForRow(row, value);
}

async function saveChanges(sync = true) {
  if (dirty.size) {
    const sent = [...dirty.entries()].map(([idx, value]) => ({ idx, value }));
    const out = await api("/api/config/rows", {
      method: "POST",
      body: JSON.stringify({ updates: updates(), sync }),
    });
    sent.forEach(({ idx, value }) => {
      const row = rows.find((r) => r.row_index === idx);
      if (row) row.value = saveValueForRow(row, value);
    });
    dirty.clear();
    if (window.RetirementAppStore)
      window.RetirementAppStore.markDirty(unsavedChangeCount());
    return out;
  }
  return { updated: 0 };
}

function downloadBlob(name, text) {
  const blob = new Blob([text], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name || "plan_data.csv";
  document.body.appendChild(a);
  a.click();
  setTimeout(() => {
    URL.revokeObjectURL(url);
    a.remove();
  }, 500);
}

function showPlanDataFileManifest(title, names) {
  showMessage(title || "CSV adapter folder selected.");
  activeStep = planLoaded ? "review" : "start";
  renderMain();
}

async function saveYtdPending() {
  var _anyChanged = false;
  if (ytdTransactionsChanged) {
    await api("/api/ytd/transactions/bulk", {
      method: "PUT",
      body: JSON.stringify({
        transactions: (ytdData && ytdData.transactions) || [],
      }),
    });
    ytdTransactionsChanged = false;
    _anyChanged = true;
  }
  if (ytdAccountsChanged) {
    await api("/api/ytd/account-setup", {
      method: "POST",
      body: JSON.stringify({
        accounts: (ytdData && ytdData.account_setup) || [],
      }),
    });
    ytdAccountsChanged = false;
    _anyChanged = true;
  }
  if (_anyChanged) spendingData = null;
  return { updated: 0 };
}

async function buildWithDesktopProgress(buildBody) {
  const started = await api("/api/build/start", {
    method: "POST",
    body: JSON.stringify(buildBody),
  });
  if (!started || !started.job_id)
    throw new Error("Build progress endpoint did not return a job id.");
  setActiveBuildJob(started.job_id);
  const initPct = Math.max(0, Number(started.progress) || 0);
  updateBuildOverlay(
    started.phase || "Preparing build",
    "Build started.",
    initPct,
  );
  startSmoothProgress(initPct, 82, 22, 5000);
  return new Promise(function (resolve, reject) {
    window.__desktopBuildResolve = function (result) {
      stopSmoothProgress();
      resolve(result);
    };
    window.__desktopBuildReject = function (err) {
      stopSmoothProgress();
      reject(err);
    };
    window.__desktopBuildTimeout = setTimeout(
      function () {
        stopSmoothProgress();
        window.__desktopBuildResolve = null;
        window.__desktopBuildReject = null;
        reject(new Error("Build progress timed out after about 40 minutes."));
      },
      40 * 60 * 1000,
    );
  });
}

// WI-502/UX-004: focus Keep Editing, trap Tab, Escape keeps editing, restore focus (exitApp name kept for desktop_app.py).
function openExitModal() {
  openStaticDialog(document.getElementById("exitModal"), { initialFocus: ".exit-keep-editing", onEscape: closeExitModal });
}
function closeExitModal() {
  closeStaticDialog(document.getElementById("exitModal"));
}

async function exitApp() {
  if (window.RetirementRemote?.enabled) return window.RetirementRemote.signOutFlow();
  if (unsavedChangeCount()) {
    openExitModal();
    return;
  }
  await shutdownAndClose();
}
async function saveAndExit() {
  try {
    const ok = await saveAll(true);
    if (!ok) return;
    await api("/api/plan/exit-snapshot", {
      method: "POST",
      body: JSON.stringify({}),
    });
    closeExitModal();
    await shutdownAndClose();
  } catch (e) {
    showMessage("Error saving before exit: " + e.message, "error");
  }
}
async function discardAndExit() {
  dirty.clear();
  window.holdingsChanged = false;
  travelExtrasChanged = false;
  liquidityChanged = false;
  forcedConversionsChanged = false;
  ytdTransactionsChanged = false;
  ytdAccountsChanged = false;
  closeExitModal();
  await shutdownAndClose();
}

function focusableEntries() {
  return window.RetirementNavigation.focusableEntries();
}
function openNextCollapsedSectionFrom(el) {
  const details = el.closest("details");
  if (!details) return;
  const visible = Array.from(
    details.querySelectorAll("input,select,textarea,button"),
  ).filter(
    (x) =>
      !x.classList.contains("helpbtn") &&
      !x.disabled &&
      x.offsetParent !== null,
  );
  if (visible[visible.length - 1] !== el) return;
  let n = details.nextElementSibling;
  while (n) {
    if (n.tagName && n.tagName.toLowerCase() === "details" && !n.open) {
      n.open = true;
      return;
    }
    n = n.nextElementSibling;
  }
}
// Enter advances between plan-data fields. UX-001 (WI-501): acts ONLY on focusableEntries() inputs/selects
// outside dialogs; buttons, textareas, nav/search and dialog controls keep native keys (no preventDefault).
// UX-003 (WI-021): Tab is native again, so the help badges and in-row buttons between fields are reachable.
function moveToNextEntry(e) {
  const el = e.target;
  if (!el || typeof el.matches !== "function" || e.defaultPrevented) return;
  if (!el.matches("input,select")) return;
  if (el.classList.contains("helpbtn")) return;
  // Workbook Formatting's width fields have their own dedicated Tab handler
  // (wfWidthInputKeydown) that jumps specifically between width inputs,
  // opening only the Sheet/Table sections in that path. Leaving this generic
  // handler active too would race it via this function's deferred setTimeout
  // focus-move, sometimes stealing focus to an unrelated element.
  if (el.closest(".wf-col-width")) return;
  if (el.closest('[role="dialog"],[aria-modal="true"]')) return; // dialogs trap their own focus
  if (e.key === "Enter") {
    const current = focusableEntries();
    const at = current.indexOf(el);
    if (at < 0 || at >= current.length - 1) return;
    e.preventDefault();
    openNextCollapsedSectionFrom(el);
    setTimeout(() => {
      const f = focusableEntries(); // re-read: a collapsed section may have opened
      let i = f.indexOf(el);
      if (i < 0) i = at;
      const next = f[Math.min(f.length - 1, i + 1)];
      if (next) {
        next.focus();
        if (next.select && next.tagName.toLowerCase() === "input")
          next.select();
      }
    }, 0);
  }
}
document.addEventListener("keydown", moveToNextEntry, true);

window.addEventListener("beforeunload", function (e) {
  if (appExiting) return;
  if (unsavedChangeCount()) {
    e.preventDefault();
    e.returnValue = "You have unsaved changes. Save before leaving.";
    return e.returnValue;
  }
});

function loadCanonicalGlossary() {
  // Single source of truth (system review 2026-07-21, D3): src/glossary.py
  // is also what the workbook's Glossary sheet renders from. ACRONYM_DEFINITIONS
  // stays as a local fallback for the brief window before this resolves (or if
  // it fails) -- merging the fetched terms over it, rather than replacing it,
  // means a fetch failure degrades to the previously-shipped definitions
  // instead of blanking help panels.
  return api("/api/glossary")
    .then(function (r) {
      if (r && r.success && r.terms) Object.assign(ACRONYM_DEFINITIONS, r.terms);
    })
    .catch(function () {});
}

// Deferred via queueMicrotask, not called inline: this file's own bottom-of-
// file window bridge (below) hasn't run yet at this point in top-level
// evaluation, and wireStepNavigation() calls into dashboard_decomp_row_
// model.js's navigationContext(), which reads window.renderMain (this
// file's renderMain is a reassignable `let`, so cross-module code cannot
// see it directly -- only via the bridge's get/set pair). The codemod that
// generates that bridge always appends it at the literal end of the file
// (tools/js_codemod/convert_dashboard.mjs), so this can't be fixed by
// reordering text -- a microtask is the only ordering that survives
// regeneration regardless of where in the file this call sits.
queueMicrotask(function () {
wireStepNavigation();
restoreWorkbookViewState();
loadCanonicalGlossary();
// Restore lastBuildOk if build artifacts are current
checkAppStatus(true).then(function (ok) {
  api("/api/build/status")
    .then(function (r) {
      if (r) {
        buildPreflight = r;
        if (r.current) {
          lastBuildOk = true;
        }
        updatePlanStateBanner();
        renderMain();
      }
    })
    .catch(function () {});
  // Dynamic import, not a bare global call: the local-backups and monarch-autoupdate modules install their
  // window bridges at evaluation time, and re-importing the same specifier (byte-identical to the <script src>
  // in index.html, ?v= included) awaits that evaluation without re-running the file. See
  // test_dashboard_startup_race_and_script_order.py (test_dynamic_import_specifiers_match_script_tags).
  import("./dashboard_decomp_local_backups.js?v=1").then(function () {
    return refreshLocalBackupStatus(true);
  }).catch(function () {});
  import("./dashboard_decomp_monarch_autoupdate.js?v=1").then(function () {
    return refreshMonarchAutoUpdateStatus(true);
  }).catch(function () {});
  refreshWorkbookDownloadSettings(true);
  api("/api/prefs")
    .then(function (p) {
      var fromServer =
        p && p.prefs && typeof p.prefs.rpAutoLoad !== "undefined"
          ? !!p.prefs.rpAutoLoad
          : null;
      var fromLocal = null;
      try {
        var v = localStorage.getItem("rpAutoLoad");
        if (v !== null) fromLocal = v === "1";
      } catch (_e) {}
      var autoLoad =
        fromServer !== null
          ? fromServer
          : fromLocal !== null
            ? fromLocal
            : false;
      _autoLoadPref = autoLoad;
      if (autoLoad) {
        loadAll({ source: "Local database", preferLocal: false });
      } else {
        renderMain();
      }
    })
    .catch(function () {
      var autoLoad = false;
      try {
        autoLoad = localStorage.getItem("rpAutoLoad") === "1";
      } catch (_e) {}
      _autoLoadPref = autoLoad || false;
      if (autoLoad) {
        loadAll({ source: "Local database", preferLocal: false });
      } else {
        renderMain();
      }
    });
}).catch(function (e) {
  console.error("startup chain failed", e);
  renderMain();
});
setInterval(function () {
  checkAppStatus(false);
}, 15000);
});

// AUTO-GENERATED by tools/js_codemod/convert_dashboard.mjs
// Regenerate: node tools/js_codemod/census.mjs && node tools/js_codemod/convert_dashboard.mjs
// get+set accessors: reassigned functions (monkey-patch decorator chains) and
// externally read/written state variables. Object.assign below: every other
// top-level function, safe as a one-time value copy since it's never reassigned.
// Deliberately NO `export` statement anywhere in this file: nothing today
// does `import {x} from './dashboard.js'`, and several tests eval() the
// whole file (or a large slice of it) as a plain non-module script to
// smoke-test its runtime behavior -- any `export` keyword anywhere is a
// SyntaxError in that context. type="module" on the script tag alone (not
// any export statement) is what makes this file's top-level bindings
// private; the bridge below is the entire backward-compat mechanism.
Object.defineProperty(window, "BUILD_HISTORY_LS_KEY", { get: () => BUILD_HISTORY_LS_KEY, configurable: true });
Object.defineProperty(window, "BUILD_HISTORY_MAX", { get: () => BUILD_HISTORY_MAX, configurable: true });
Object.defineProperty(window, "BUILD_HISTORY_SCHEMA_VERSION", { get: () => BUILD_HISTORY_SCHEMA_VERSION, configurable: true });
Object.defineProperty(window, "BUILD_IMPACT_SOURCE_STEP_IDS", { get: () => BUILD_IMPACT_SOURCE_STEP_IDS, configurable: true });
Object.defineProperty(window, "DEFAULT_TRAVEL_TYPES", { get: () => DEFAULT_TRAVEL_TYPES, configurable: true });
Object.defineProperty(window, "IRMAA_OFF_MODES", { get: () => IRMAA_OFF_MODES, configurable: true });
Object.defineProperty(window, "LIABILITY_HEADER", { get: () => LIABILITY_HEADER, configurable: true });
Object.defineProperty(window, "PERSON_VALUE_TOKEN_RE", { get: () => PERSON_VALUE_TOKEN_RE, configurable: true });
Object.defineProperty(window, "RECOMMENDATION_ENGINE_VERSION", { get: () => RECOMMENDATION_ENGINE_VERSION, configurable: true });
Object.defineProperty(window, "RECOMMENDATION_STEP_IDS", { get: () => RECOMMENDATION_STEP_IDS, configurable: true });
Object.defineProperty(window, "ROTH_WINDOW_LABELS", { get: () => ROTH_WINDOW_LABELS, configurable: true });
Object.defineProperty(window, "SCENARIO_SET_STORAGE_KEY", { get: () => SCENARIO_SET_STORAGE_KEY, configurable: true });
Object.defineProperty(window, "STEPS", { get: () => STEPS, configurable: true });
Object.defineProperty(window, "STRATEGY_TABS", { get: () => STRATEGY_TABS, configurable: true });
Object.defineProperty(window, "SYSTEM_CONFIG_FIELD_HELP", { get: () => SYSTEM_CONFIG_FIELD_HELP, configurable: true });
Object.defineProperty(window, "YTD_ACTUALS_PERIOD_LS_KEY", { get: () => YTD_ACTUALS_PERIOD_LS_KEY, configurable: true });
Object.defineProperty(window, "YTD_TX_PAGE_SIZE", { get: () => YTD_TX_PAGE_SIZE, configurable: true });
Object.defineProperty(window, "_autoLoadPref", { get: () => _autoLoadPref, set: (v) => { _autoLoadPref = v; }, configurable: true });
Object.defineProperty(window, "_smoothCap", { get: () => _smoothCap, set: (v) => { _smoothCap = v; }, configurable: true });
Object.defineProperty(window, "_smoothDelayTimer", { get: () => _smoothDelayTimer, set: (v) => { _smoothDelayTimer = v; }, configurable: true });
Object.defineProperty(window, "_smoothFromPct", { get: () => _smoothFromPct, set: (v) => { _smoothFromPct = v; }, configurable: true });
Object.defineProperty(window, "_smoothIntervalTimer", { get: () => _smoothIntervalTimer, set: (v) => { _smoothIntervalTimer = v; }, configurable: true });
Object.defineProperty(window, "_smoothSpeed", { get: () => _smoothSpeed, set: (v) => { _smoothSpeed = v; }, configurable: true });
Object.defineProperty(window, "_smoothStart", { get: () => _smoothStart, set: (v) => { _smoothStart = v; }, configurable: true });
Object.defineProperty(window, "activeDetailedSheet", { get: () => activeDetailedSheet, set: (v) => { activeDetailedSheet = v; }, configurable: true });
Object.defineProperty(window, "activePlanReportSection", { get: () => activePlanReportSection, set: (v) => { activePlanReportSection = v; }, configurable: true });
Object.defineProperty(window, "activeStep", { get: () => activeStep, set: (v) => { activeStep = v; }, configurable: true });
Object.defineProperty(window, "allocationPreview", { get: () => allocationPreview, set: (v) => { allocationPreview = v; }, configurable: true });
Object.defineProperty(window, "allocationPreviewError", { get: () => allocationPreviewError, set: (v) => { allocationPreviewError = v; }, configurable: true });
Object.defineProperty(window, "allocationPreviewKey", { get: () => allocationPreviewKey, set: (v) => { allocationPreviewKey = v; }, configurable: true });
Object.defineProperty(window, "allocationPreviewLoading", { get: () => allocationPreviewLoading, set: (v) => { allocationPreviewLoading = v; }, configurable: true });
Object.defineProperty(window, "allocationPreviewSeq", { get: () => allocationPreviewSeq, set: (v) => { allocationPreviewSeq = v; }, configurable: true });
Object.defineProperty(window, "apiBase", { get: () => apiBase, set: (v) => { apiBase = v; }, configurable: true });
Object.defineProperty(window, "appExiting", { get: () => appExiting, set: (v) => { appExiting = v; }, configurable: true });
Object.defineProperty(window, "appReady", { get: () => appReady, set: (v) => { appReady = v; }, configurable: true });
Object.defineProperty(window, "budgetLines", { get: () => budgetLines, set: (v) => { budgetLines = v; }, configurable: true });
Object.defineProperty(window, "budgetLinesChanged", { get: () => budgetLinesChanged, set: (v) => { budgetLinesChanged = v; }, configurable: true });
Object.defineProperty(window, "budgetLinesLoaded", { get: () => budgetLinesLoaded, set: (v) => { budgetLinesLoaded = v; }, configurable: true });
Object.defineProperty(window, "budgetSectionMode", { get: () => budgetSectionMode, set: (v) => { budgetSectionMode = v; }, configurable: true });
Object.defineProperty(window, "buildHistory", { get: () => buildHistory, set: (v) => { buildHistory = v; }, configurable: true });
Object.defineProperty(window, "buildOverlayDepth", { get: () => buildOverlayDepth, set: (v) => { buildOverlayDepth = v; }, configurable: true });
Object.defineProperty(window, "buildOverlayLastPct", { get: () => buildOverlayLastPct, set: (v) => { buildOverlayLastPct = v; }, configurable: true });
Object.defineProperty(window, "buildOverlayLastTitle", { get: () => buildOverlayLastTitle, set: (v) => { buildOverlayLastTitle = v; }, configurable: true });
Object.defineProperty(window, "buildOverlayStartedAt", { get: () => buildOverlayStartedAt, set: (v) => { buildOverlayStartedAt = v; }, configurable: true });
Object.defineProperty(window, "buildOverlayTimer", { get: () => buildOverlayTimer, set: (v) => { buildOverlayTimer = v; }, configurable: true });
Object.defineProperty(window, "buildPreflight", { get: () => buildPreflight, set: (v) => { buildPreflight = v; }, configurable: true });
Object.defineProperty(window, "buildProgressTicker", { get: () => buildProgressTicker, set: (v) => { buildProgressTicker = v; }, configurable: true });
Object.defineProperty(window, "categoryBudgetMode", { get: () => categoryBudgetMode, set: (v) => { categoryBudgetMode = v; }, configurable: true });
Object.defineProperty(window, "chartCache", { get: () => chartCache, set: (v) => { chartCache = v; }, configurable: true });
Object.defineProperty(window, "chartCacheSeq", { get: () => chartCacheSeq, set: (v) => { chartCacheSeq = v; }, configurable: true });
Object.defineProperty(window, "csrfToken", { get: () => csrfToken, set: (v) => { csrfToken = v; }, configurable: true });
Object.defineProperty(window, "demoModeActive", { get: () => demoModeActive, set: (v) => { demoModeActive = v; }, configurable: true });
Object.defineProperty(window, "detailResultsSearchText", { get: () => detailResultsSearchText, set: (v) => { detailResultsSearchText = v; }, configurable: true });
Object.defineProperty(window, "detailedColumnGroupsOpen", { get: () => detailedColumnGroupsOpen, set: (v) => { detailedColumnGroupsOpen = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheetError", { get: () => detailedResultSheetError, set: (v) => { detailedResultSheetError = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheetInFlight", { get: () => detailedResultSheetInFlight, set: (v) => { detailedResultSheetInFlight = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheetLoading", { get: () => detailedResultSheetLoading, set: (v) => { detailedResultSheetLoading = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheetLoadingName", { get: () => detailedResultSheetLoadingName, set: (v) => { detailedResultSheetLoadingName = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheetSeq", { get: () => detailedResultSheetSeq, set: (v) => { detailedResultSheetSeq = v; }, configurable: true });
Object.defineProperty(window, "detailedResultSheets", { get: () => detailedResultSheets, set: (v) => { detailedResultSheets = v; }, configurable: true });
Object.defineProperty(window, "detailedResultsData", { get: () => detailedResultsData, set: (v) => { detailedResultsData = v; }, configurable: true });
Object.defineProperty(window, "detailedResultsError", { get: () => detailedResultsError, set: (v) => { detailedResultsError = v; }, configurable: true });
Object.defineProperty(window, "detailedResultsLoading", { get: () => detailedResultsLoading, set: (v) => { detailedResultsLoading = v; }, configurable: true });
Object.defineProperty(window, "detailedResultsNavOpen", { get: () => detailedResultsNavOpen, set: (v) => { detailedResultsNavOpen = v; }, configurable: true });
Object.defineProperty(window, "detailedResultsProgress", { get: () => detailedResultsProgress, set: (v) => { detailedResultsProgress = v; }, configurable: true });
Object.defineProperty(window, "dirty", { get: () => dirty, set: (v) => { dirty = v; }, configurable: true });
Object.defineProperty(window, "estateStateOptions", { get: () => estateStateOptions, set: (v) => { estateStateOptions = v; }, configurable: true });
Object.defineProperty(window, "forcedConversionAccounts", { get: () => forcedConversionAccounts, set: (v) => { forcedConversionAccounts = v; }, configurable: true });
Object.defineProperty(window, "forcedConversions", { get: () => forcedConversions, set: (v) => { forcedConversions = v; }, configurable: true });
Object.defineProperty(window, "forcedConversionsChanged", { get: () => forcedConversionsChanged, set: (v) => { forcedConversionsChanged = v; }, configurable: true });
Object.defineProperty(window, "groupBudgetMode", { get: () => groupBudgetMode, set: (v) => { groupBudgetMode = v; }, configurable: true });
Object.defineProperty(window, "homeSaleSplitAccounts", { get: () => homeSaleSplitAccounts, set: (v) => { homeSaleSplitAccounts = v; }, configurable: true });
Object.defineProperty(window, "homeSaleSplits", { get: () => homeSaleSplits, set: (v) => { homeSaleSplits = v; }, configurable: true });
Object.defineProperty(window, "homeSaleSplitsChanged", { get: () => homeSaleSplitsChanged, set: (v) => { homeSaleSplitsChanged = v; }, configurable: true });
Object.defineProperty(window, "inactiveEditReveals", { get: () => inactiveEditReveals, set: (v) => { inactiveEditReveals = v; }, configurable: true });
Object.defineProperty(window, "lastBuildCompare", { get: () => lastBuildCompare, set: (v) => { lastBuildCompare = v; }, configurable: true });
Object.defineProperty(window, "lastBuildOk", { get: () => lastBuildOk, set: (v) => { lastBuildOk = v; }, configurable: true });
Object.defineProperty(window, "lastBuildSummary", { get: () => lastBuildSummary, set: (v) => { lastBuildSummary = v; }, configurable: true });
Object.defineProperty(window, "liabilitiesChanged", { get: () => liabilitiesChanged, set: (v) => { liabilitiesChanged = v; }, configurable: true });
Object.defineProperty(window, "liabilitiesText", { get: () => liabilitiesText, set: (v) => { liabilitiesText = v; }, configurable: true });
Object.defineProperty(window, "liabilityRowsCache", { get: () => liabilityRowsCache, set: (v) => { liabilityRowsCache = v; }, configurable: true });
Object.defineProperty(window, "liquidityBuffers", { get: () => liquidityBuffers, set: (v) => { liquidityBuffers = v; }, configurable: true });
Object.defineProperty(window, "liquidityChanged", { get: () => liquidityChanged, set: (v) => { liquidityChanged = v; }, configurable: true });
Object.defineProperty(window, "mappingRules", { get: () => mappingRules, set: (v) => { mappingRules = v; }, configurable: true });
Object.defineProperty(window, "moduleGates", { get: () => moduleGates, set: (v) => { moduleGates = v; }, configurable: true });
Object.defineProperty(window, "moduleStatus", { get: () => moduleStatus, set: (v) => { moduleStatus = v; }, configurable: true });
Object.defineProperty(window, "navSearchText", { get: () => navSearchText, set: (v) => { navSearchText = v; }, configurable: true });
Object.defineProperty(window, "planChatMessages", { get: () => planChatMessages, set: (v) => { planChatMessages = v; }, configurable: true });
Object.defineProperty(window, "planLoaded", { get: () => planLoaded, set: (v) => { planLoaded = v; }, configurable: true });
Object.defineProperty(window, "planSource", { get: () => planSource, set: (v) => { planSource = v; }, configurable: true });
Object.defineProperty(window, "planningLeverInputs", { get: () => planningLeverInputs, set: (v) => { planningLeverInputs = v; }, configurable: true });
Object.defineProperty(window, "renderMain", { get: () => renderMain, set: (v) => { renderMain = v; }, configurable: true });
Object.defineProperty(window, "residencySchedule", { get: () => residencySchedule, set: (v) => { residencySchedule = v; }, configurable: true });
Object.defineProperty(window, "residencyScheduleChanged", { get: () => residencyScheduleChanged, set: (v) => { residencyScheduleChanged = v; }, configurable: true });
Object.defineProperty(window, "rows", { get: () => rows, set: (v) => { rows = v; }, configurable: true });
Object.defineProperty(window, "rulesChanged", { get: () => rulesChanged, set: (v) => { rulesChanged = v; }, configurable: true });
Object.defineProperty(window, "runtime", { get: () => runtime, set: (v) => { runtime = v; }, configurable: true });
Object.defineProperty(window, "searchScope", { get: () => searchScope, set: (v) => { searchScope = v; }, configurable: true });
Object.defineProperty(window, "searchText", { get: () => searchText, set: (v) => { searchText = v; }, configurable: true });
Object.defineProperty(window, "sessionBaselineCaptured", { get: () => sessionBaselineCaptured, set: (v) => { sessionBaselineCaptured = v; }, configurable: true });
Object.defineProperty(window, "sessionBaselineSummary", { get: () => sessionBaselineSummary, set: (v) => { sessionBaselineSummary = v; }, configurable: true });
Object.defineProperty(window, "sessionChanges", { get: () => sessionChanges, set: (v) => { sessionChanges = v; }, configurable: true });
Object.defineProperty(window, "sessionSpecialChanges", { get: () => sessionSpecialChanges, set: (v) => { sessionSpecialChanges = v; }, configurable: true });
Object.defineProperty(window, "showStepHelp", { get: () => showStepHelp, set: (v) => { showStepHelp = v; }, configurable: true });
Object.defineProperty(window, "spendingModelData", { get: () => spendingModelData, set: (v) => { spendingModelData = v; }, configurable: true });
Object.defineProperty(window, "spendingModelError", { get: () => spendingModelError, set: (v) => { spendingModelError = v; }, configurable: true });
Object.defineProperty(window, "spendingModelLoading", { get: () => spendingModelLoading, set: (v) => { spendingModelLoading = v; }, configurable: true });
Object.defineProperty(window, "statusTimer", { get: () => statusTimer, set: (v) => { statusTimer = v; }, configurable: true });
Object.defineProperty(window, "taxBudget", { get: () => taxBudget, set: (v) => { taxBudget = v; }, configurable: true });
Object.defineProperty(window, "taxBudgetChanged", { get: () => taxBudgetChanged, set: (v) => { taxBudgetChanged = v; }, configurable: true });
Object.defineProperty(window, "taxBudgetLoaded", { get: () => taxBudgetLoaded, set: (v) => { taxBudgetLoaded = v; }, configurable: true });
Object.defineProperty(window, "taxFreshnessData", { get: () => taxFreshnessData, set: (v) => { taxFreshnessData = v; }, configurable: true });
Object.defineProperty(window, "taxFreshnessLoading", { get: () => taxFreshnessLoading, set: (v) => { taxFreshnessLoading = v; }, configurable: true });
Object.defineProperty(window, "taxonomyData", { get: () => taxonomyData, set: (v) => { taxonomyData = v; }, configurable: true });
Object.defineProperty(window, "taxonomyError", { get: () => taxonomyError, set: (v) => { taxonomyError = v; }, configurable: true });
Object.defineProperty(window, "taxonomyFlat", { get: () => taxonomyFlat, set: (v) => { taxonomyFlat = v; }, configurable: true });
Object.defineProperty(window, "taxonomyLoading", { get: () => taxonomyLoading, set: (v) => { taxonomyLoading = v; }, configurable: true });
Object.defineProperty(window, "travelExtras", { get: () => travelExtras, set: (v) => { travelExtras = v; }, configurable: true });
Object.defineProperty(window, "travelExtrasChanged", { get: () => travelExtrasChanged, set: (v) => { travelExtrasChanged = v; }, configurable: true });
Object.defineProperty(window, "travelTypes", { get: () => travelTypes, set: (v) => { travelTypes = v; }, configurable: true });
Object.defineProperty(window, "ytdAccountFilter", { get: () => ytdAccountFilter, set: (v) => { ytdAccountFilter = v; }, configurable: true });
Object.defineProperty(window, "ytdAccountsChanged", { get: () => ytdAccountsChanged, set: (v) => { ytdAccountsChanged = v; }, configurable: true });
Object.defineProperty(window, "ytdActualsPeriod", { get: () => ytdActualsPeriod, set: (v) => { ytdActualsPeriod = v; }, configurable: true });
Object.defineProperty(window, "ytdCategoryFilter", { get: () => ytdCategoryFilter, set: (v) => { ytdCategoryFilter = v; }, configurable: true });
Object.defineProperty(window, "ytdData", { get: () => ytdData, set: (v) => { ytdData = v; }, configurable: true });
Object.defineProperty(window, "ytdDuplicateGroups", { get: () => ytdDuplicateGroups, set: (v) => { ytdDuplicateGroups = v; }, configurable: true });
Object.defineProperty(window, "ytdDuplicateSelected", { get: () => ytdDuplicateSelected, set: (v) => { ytdDuplicateSelected = v; }, configurable: true });
Object.defineProperty(window, "ytdTransactionsChanged", { get: () => ytdTransactionsChanged, set: (v) => { ytdTransactionsChanged = v; }, configurable: true });
Object.defineProperty(window, "ytdTxColsCollapsed", { get: () => ytdTxColsCollapsed, set: (v) => { ytdTxColsCollapsed = v; }, configurable: true });
Object.defineProperty(window, "ytdTxPage", { get: () => ytdTxPage, set: (v) => { ytdTxPage = v; }, configurable: true });
Object.defineProperty(window, "ytdTxSearch", { get: () => ytdTxSearch, set: (v) => { ytdTxSearch = v; }, configurable: true });
Object.defineProperty(window, "ytdTxSort", { get: () => ytdTxSort, set: (v) => { ytdTxSort = v; }, configurable: true });
Object.assign(window, {
  _checkAppStatusRun, addManualYtdAccount, addParentheticals, allocationPreviewFingerprint,
  allocationPreviewRowsForPost, allocationTargetsValid, artifactHashFromPreflight,
  assetActionForSubsection, baseHomeSaleYearRow, blurYtdAccountMoney, boolishValue,
  buildWithDesktopProgress, catEffectiveBudget, changeImpactScope, changeKey, chatMessageHtml,
  checkAppStatus, chooseDefaultDetailedSheet, cloneSummary, closeChartModal, closeExitModal,
  closeNavDrawer, collapseAllDetailGroups, decimalsFromText, deleteYtdAccount, dependencyRank,
  deriveTotalRothConversions, detailProgressState, detailedProgressHtml, detailedSheetByName,
  discardAndExit, dismissMessage, downloadBlob, exitApp, expandAllDetailColumnsOnPage,
  expandAllDetailGroups, fetchWithTimeout, fieldConnection, fieldDefaultMeaning,
  fieldFinderCategoryName, fieldFinderCategoryOrder, fieldLabelNoteHtml, fieldLikelyImpact,
  fieldSizeClass, fieldTooltipHtml, fieldTooltipPreview, finiteOrNull, focusYtdAccountMoney,
  focusableEntries, getStrategyTab, groupModelData, hideSpendingModelLoadOverlay,
  hideUnusedTemplateCategories, hideYtdLoadOverlay, humanizeGroupKey, leverPctPoints,
  loadCanonicalGlossary, loadDetailedResults, makeYtdAccountRow, mergeDetailedSheetMeta,
  moneyNegativeClass, moveToNextEntry, normalizePlanningCaseRunType, normalizePlanningCaseSource,
  normalizeValueForSave, noteSessionFieldChange, noteSpecialSessionChange, numberDisplayDecimals,
  openExitModal, openNavDrawer, openNextCollapsedSectionFrom, optionalModuleState, pageHelp,
  pageSaveMode, pageSaveModeHtml, pageStatusHtml, parseCsvLine, parseDollarLike,
  percentDisplayDecimals, percentRaw, personCellInput, personNickPlaceholder, personTokenLabel,
  planningCaseActiveId, planningCaseAdopt, planningCaseArchive, planningCaseBaseSnapshotId,
  planningCaseCardsHtml, planningCaseCreate, planningCaseDelete, planningCaseId,
  planningCaseMatrixHtml, planningCaseMetricSummary, planningCaseNowIso, planningCaseOverrideFromRow,
  planningCaseOverrideTable, planningCaseOverridesForSource, planningCaseReadAll,
  planningCaseSaveAll, planningCaseSourceButtons, planningWorkbenchBuildImpactHtml,
  planningWorkbenchStressSelectorHtml, primaryActionForStep, promotePlanningCase,
  recoverPriorSpendingBudget, recoverYtdAccountSetup, rememberBuildCompare, renderAssetsCashReserves,
  renderDetailedResultsNav, renderDetailedResultsProgressTick, renderEstateWithAnnuityLink,
  renderFieldFinderGroups, renderHouseholdPeople, renderMeta, renderNav,
  renderSpendingDashboardOrLoad, renderSpendingWorkflowBanner, renderStrategyTabs,
  renderWithdrawalOrderTable, renderWorkspaceSubtabsNav, resetAllocationPreview,
  restoreGroupBudgetModes, restoreWorkbookViewState, revertLastBuildChanges, rollForwardYtdAccounts,
  rowConfigValue, rowIsRetirementWellness, saveAndExit, saveChanges, saveValueForRow,
  saveYtdAccountSetup, saveYtdPending, scenarioRowKeyFromParts, sectionFlagEnabled,
  setAllDetailColumnGroups, setCombinedSearch, setDetailedResultSheet, setDetailedResultsNavOpen,
  setNavSearch, setPlanningCaseActive, setSearchScope, setStrategyTab, showPlanDataFileManifest,
  showSpendingModelLoadOverlay, showYtdLoadOverlay, sleep, startDetailedResultsProgress,
  stepHelpLinkHtml, stepIdForRow, stepSearchText, stopDetailedResultsProgress, stressHomeSaleYearRow,
  stripUiLabelPrefix, summaryFromApiPayload, takeBuildSnapshot, toggleDetailColGroup,
  toggleDetailColumnGroup, toggleHelpSheet, toggleNavDrawer, translatePersonValueLabel,
  updateSearchToggle, updateYtdAccountMoney, validateAllocationTargetsOrMessage, wireStepNavigation,
  withdrawalOtherRows, ytdAccountMoneyDisplay, ytdAccountRoleOptions, ytdInvestmentHoldingAccounts,
  ytdInvestmentOptions, ytdIsGrowthRole, ytdMappableAccounts, ytdRolloverBannerHtml,
  ytdStaleGrowthAccounts,
});
