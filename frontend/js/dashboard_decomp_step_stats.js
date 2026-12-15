import { updateUndoButton } from "./dashboard_decomp_field_undo.js";
// One status vocabulary for the left nav (W3-03): Missing (red count), Edited, Over budget (! >3%), Out of date, OK, and
// the amber "! N" Needs your action tag (dashboard_decomp_attention.js). Each is spoken in full, not just shown.
const navTag = (cls, shown, spoken, title) =>
  `<span class="${cls}"${title ? ` title="${esc(title)}"` : ""}><span aria-hidden="true">${shown}</span><span class="sr-only">${esc(spoken)}</span></span>`;
export function missingBadgeHtml(n) { return n ? navTag("badge bad", n, `${n} required ${n === 1 ? "field" : "fields"} missing`) : ""; }
export function stepBadgeHtml({ missing, edited, overBudget, stale, ok }) {
  let out = missingBadgeHtml(missing); // the state badge: the first that applies
  if (!out && edited) out = navTag("badge dirty", "Edited", "Edited: unsaved changes on this page");
  if (!out && stale) out = navTag("badge warn", "Out of date", "Out of date: build again to refresh the reports");
  if (!out && ok) out = navTag("badge ok", "OK", "All required fields are complete");
  // Over budget is a second badge, so editing the step no longer hides it.
  const over = overBudget ? navTag("nav-badge nav-badge--warn", "! &gt;3%", "Over budget: annualized spending is more than 3% over the annual budget", "Annualized spending is more than 3% over the annual budget (details at the top of Actual Spending)") : "";
  return out + over;
}
// ── Step stats, plan-state banner, unsaved tracking and renderSteps (W4-06): extracted verbatim from row_model ──
export function stepStats(id) {
  const rs = rowsForStep(id);
  const req = rs.filter(isRequired);
  const missing = req.filter(isMissing);
  const d = rs.filter((r) => dirty.has(r.row_index));
  if (id === "spending_travel_extras" && travelExtrasChanged) d.push({});
  if (id === "assets_home_cash" && liquidityChanged) d.push({});
  if (id === "roth_conversion" && forcedConversionsChanged) d.push({});
  if (id === "holdings" && window.holdingsChanged) d.push({});
  if (
    [
      "spending_core",
      "spending_setup",
      "spending_travel",
      "spending_travel_extras",
      "spending_mortgage_events",
      "retirement_wellness",
    ].includes(id) &&
    (rulesChanged || taxBudgetChanged || budgetLinesChanged)
  )
    d.push({});
  // #323 gap S7.6: the State residency over time table is now a collapsible
  // on the Housing page. Its own edit-tracking flag was already read by the
  // global unsaved-changes guard (unsavedChangeCount()) but was never wired
  // into ANY step's stepStats() -- editing the table has never raised an
  // "Edited" nav badge on its own page. The gap moved with the table onto
  // spending_mortgage_events; it does not fix itself.
  if (
    (id === "spending_mortgage_events" || id === "spending_core") &&
    residencyScheduleChanged
  )
    d.push({});
  if (
    (id === "ytd_transactions" || id === "actual_spending") &&
    (ytdTransactionsChanged || ytdAccountsChanged)
  )
    d.push({});
  if (id === "ytd_transactions" && ytdTransactionsChanged) d.push({});
  return { required: req, missing, dirtY: d, dirty: d };
}

export function overallStats() {
  const req = rows
    .filter(isEditable)
    .filter((r) => rowBuildUsageState(r, "all_assumptions").active)
    .filter(isRequired);
  const missing = req.filter(isMissing);
  return { total: req.length, missing, done: req.length - missing.length };
}

export function unsavedChangeCount() {
  return (
    dirty.size +
    (window.holdingsChanged ? 1 : 0) +
    (liabilitiesChanged ? 1 : 0) +
    (travelExtrasChanged ? 1 : 0) +
    (liquidityChanged ? 1 : 0) +
    (forcedConversionsChanged ? 1 : 0) +
    (ytdTransactionsChanged ? 1 : 0) +
    (ytdAccountsChanged ? 1 : 0) +
    (rulesChanged ? 1 : 0) +
    (taxBudgetChanged ? 1 : 0) +
    (budgetLinesChanged ? 1 : 0)
  );
}

export function planStateArtifactsReady() {
  const a = (buildPreflight && buildPreflight.artifacts) || {};
  return !!(
    a.workbook &&
    a.workbook.exists &&
    a.results_model &&
    a.results_model.exists &&
    a.summary &&
    a.summary.exists
  );
}

export function planStateFresh() {
  return !!(
    buildPreflight &&
    buildPreflight.current &&
    !unsavedChangeCount() &&
    lastBuildOk
  );
}

// Why the reports are stale, in words. The preflight says whether the plan data changed, the app's calculation code
// changed, or both (``stale_because``); a person editing the plan and an app update are different things to act on.
export function planStaleReason() {
  const b = (buildPreflight && buildPreflight.stale_because) || {};
  if (b.app && b.plan) {
    return { title: "Plan data and app changed since last build",
      detail: "Your plan data changed and the app's calculations were updated after the last build. Build again to bring the reports up to date.",
      short: "The plan data and the app's calculations changed since the last build." };
  }
  if (b.app) {
    return { title: "App updated since last build",
      detail: "The app's calculation code changed after the last build; your plan data did not. Build again so the reports use the current calculations.",
      short: "The app's calculations were updated since the last build; your plan data did not change." };
  }
  return { title: "Plan data changed since last build",
    detail: "The plan data changed after the last build (an edit, an import or the daily balance sync). Build again to bring the reports up to date.",
    short: "The plan data changed since the last build." };
}

export function updatePlanStateBanner() {
  const el = document.getElementById("planStateBanner");
  if (!el) return;
  const unsaved = unsavedChangeCount();
  const stats = planLoaded ? overallStats() : { missing: [] };
  let cls = "plan-state-banner";
  let title = "Open a plan";
  let detail = "Start a new plan or open the saved local database.";
  let action = "";
  if (planLoaded) {
    if (runtime && runtime.allow_csv_write === false) { cls += " warn"; title = "Read-only mode"; detail = "Plan changes are turned off, so saving is refused. You can still view, build and export."; }
    else if (unsaved) {
      cls += " warn";
      title = "Unsaved edits";
      detail = `${unsaved} change${unsaved === 1 ? " is" : "s are"} not saved yet. Save so the reports match your plan.`;
      action = `<button class="btn primary" type="button" data-requires-app="1" data-on-click="saveAll(true)">Save Changes</button>`;
    } else if (stats.missing && stats.missing.length) {
      cls += " warn";
      title = "Answers missing";
      detail = `${stats.missing.length} required value${stats.missing.length === 1 ? " still needs" : "s still need"} an answer before the reports are ready.`;
      action = `<button class="btn" type="button" data-step-id="review">Review</button>`;
    } else if (!planStateArtifactsReady()) {
      cls += " warn";
      title = "No reports yet";
      detail = "Build the reports to make the workbook and the results pages.";
      action = `<button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build</button>`;
    } else if (!planStateFresh()) {
      cls += " warn";
      const why = planStaleReason();
      title = "Reports may be stale";
      detail = why.detail;
      action = `<button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build again</button>`;
    } else {
      cls += " ok";
      title = "Reports up to date";
      detail = "The reports match the saved plan.";
      action = `<button class="btn" type="button" data-step-id="detailed_results">Open Results</button>`;
    }
  }
  const snooze = planLoaded && !unsaved && !(runtime && runtime.allow_csv_write === false) // unsaved edits are never snoozed: hiding them could lose work
    ? `<button class="btn" type="button" data-on-click="snoozeNotice('planStateBanner')">Remind me tomorrow</button>` : "";
  el.className = cls;
  el.innerHTML = `<div><b>${esc(title)}</b><span>${esc(detail)}</span></div><div class="plan-state-actions"><span>${esc(planSource || "Local database")}</span>${action}${snooze}</div>`;
  layoutStatusRegion();
}

// ── Per-notice snooze (W2-03 follow-up, Wave 5). The notices live in the header notice panel (Wave 6,
// notice_tray.js), whose chip already shows one notice with "+n more"; here a notice can be put off for a day.
// A snoozed notice comes back early when its text changes. Unsaved edits are never offered a snooze.
const SNOOZE_KEY = "statusRegionSnooze";
function noticeSig(el) {
  return `${el.className.replace(/\s*sr-snoozed/g, "")}|${(el.textContent || "").trim().slice(0, 80)}`;
}
function readSnoozes() {
  try { return JSON.parse(localStorage.getItem(SNOOZE_KEY) || "{}") || {}; } catch (e) { return {}; }
}
export function snoozeNotice(id) {
  const el = document.getElementById(id);
  if (!el) return;
  const all = readSnoozes();
  all[id] = { sig: noticeSig(el), until: Date.now() + 24 * 3600 * 1000 };
  try { localStorage.setItem(SNOOZE_KEY, JSON.stringify(all)); } catch (e) { /* page-only snooze */ }
  layoutStatusRegion();
}
export function layoutStatusRegion() {
  const region = document.getElementById("noticePanel");
  if (!region || !region.children) return;
  const snoozes = readSnoozes();
  const now = Date.now();
  for (const el of region.children) {
    if (!el.id) continue;
    const s = snoozes[el.id];
    el.classList.toggle("sr-snoozed", !!(s && s.until > now && s.sig === noticeSig(el)));
  }
}

export async function refreshBuildStatus() {
  try {
    const r = await api("/api/build/status");
    if (r && r.success !== false) {
      buildPreflight = r;
      lastBuildOk = !!r.current && !unsavedChangeCount();
      updatePlanStateBanner();
      setAppControls(appReady);
      return r;
    }
  } catch (_e) {}
  updatePlanStateBanner();
  return null;
}

export function updateUnsaved() {
  const u = document.getElementById("unsavedStatus");
  const has = !!unsavedChangeCount();
  u.classList.toggle("hidden", !has);
  lastBuildOk = lastBuildOk && !has;
  document.getElementById("planSource").textContent = planSource;
  const sb = document.getElementById("saveChangesBtn");
  if (sb) sb.disabled = !has;
  updateUndoButton();
  updatePlanStateBanner();
}

export function reportsUiContext() {
  return {
    esc: esc,
    getActiveStep: () => activeStep,
    getDetailedResultsNavOpen: () => detailedResultsNavOpen,
    setDetailedResultsNavOpenValue: (v) => {
      detailedResultsNavOpen = !!v;
    },
    getDetailedResultsData: () => detailedResultsData,
    getDetailedResultsLoading: () => detailedResultsLoading,
    getDetailedResultsError: () => detailedResultsError,
    getDetailedResultSheetLoading: () => detailedResultSheetLoading,
    getDetailedResultSheetError: () => detailedResultSheetError,
    getActiveDetailedSheet: () => activeDetailedSheet,
    getDetailResultsSearchText: () => detailResultsSearchText,
    loadDetailedResults: loadDetailedResults,
    loadDetailedResultSheet: loadDetailedResultSheet,
    detailedProgressHtml: detailedProgressHtml,
    chooseDefaultDetailedSheet: chooseDefaultDetailedSheet,
    detailedSheetByName: detailedSheetByName,
    getColumnGroupOpen: (key) => detailedColumnGroupsOpen[key],
    cacheChart: cacheChart,
  };
}

// UX-008 / WI-021: nav groups the user opened stay open across the re-renders an edit triggers
// (scheduleStatusUpdate), and a focused nav button keeps focus.
const navGroupsOpenedByUser = new Set();
let navGroupListenerBox = null;
// Only groups the USER opened or closed are remembered: a group that is open merely because it
// holds the active step is ignored here, so it still collapses when the user moves elsewhere.
function watchNavGroupToggles(box) {
  if (!box || navGroupListenerBox === box || !box.addEventListener) return;
  navGroupListenerBox = box;
  box.addEventListener(
    "toggle",
    (e) => {
      const d = e.target;
      const name = d && d.getAttribute && d.getAttribute("data-group");
      if (!name) return;
      const holdsActive = !!(d.querySelector && d.querySelector('[aria-current="step"]'));
      if (d.open) {
        if (!holdsActive) navGroupsOpenedByUser.add(name);
      } else navGroupsOpenedByUser.delete(name);
    },
    true,
  );
}
export function renderSteps() {
  const box = document.getElementById("steps");
  watchNavGroupToggles(box);
  const focusedStepId =
    box && box.contains && document.activeElement && box.contains(document.activeElement)
      ? document.activeElement.getAttribute && document.activeElement.getAttribute("data-step-id")
      : null;
  let html = "";
  const stats = overallStats();
  const pct = stats.total ? Math.round(100 * (stats.done / stats.total)) : 0;
  document.getElementById("progressBar").style.width = pct + "%";
  const _mpb = document.getElementById("mobileProgressBar");
  if (_mpb) _mpb.style.width = pct + "%";
  const navMode = window.RPNav ? window.RPNav.currentMode(stats.missing.length, planLoaded) : "setup";
  const progressText = window.RPNav
    ? window.RPNav.progressTexts(navMode, pct, stats.missing.length, planLoaded)
    : { progress: planLoaded ? `${pct}% complete` : "Open local plan", required: planLoaded ? `${stats.missing.length} required missing` : "" };
  document.getElementById("progressLabel").textContent = progressText.progress;
  document.getElementById("requiredLabel").textContent = progressText.required;
  const q = String(navSearchText || "")
    .trim()
    .toLowerCase();
  let stepNumber = 0;
  const allSteps = visibleSteps();
  const statsMemo = new Map(); // each step's stats once per render: nav search re-renders on every typing pause
  const statsOf = (id) => statsMemo.get(id) || (statsMemo.set(id, stepStats(id)), statsMemo.get(id));
  function stepButton(s) {
    stepNumber += 1;
    const st = statsOf(s.id);
    const cls =
      s.id === activeStep
        ? "active"
        : st.missing.length
          ? "missing"
          : st.required.length
            ? "complete"
            : "";
    // #323 / UX-008 (WI-508): the steps usable before a plan is open come
    // from navigation.js's PLAN_INDEPENDENT_STEPS -- the same list setStep()
    // routes by -- so the nav, the router and renderMain cannot disagree.
    const navDisabled = !planLoaded && !planIndependentSteps().includes(s.id);
    const at = window.attention?.badge([s.id]) || "";
    const reportStale =
      ["review", "build_impact", "detailed_results", "reports_and_review"].includes(s.id) && planLoaded && !planStateFresh();
    const spendingWarn =
      s.id === "actual_spending" &&
      typeof window.getSpendingDivergencePct === "function" &&
      Number(window.getSpendingDivergencePct()) > 0.03;
    const badge = stepBadgeHtml({ missing: st.missing.length, edited: st.dirty.length, overBudget: spendingWarn, stale: reportStale, ok: st.required.length && !at }) + at;
    // UX-010 (WI-509): the current step is announced, not shown by colour only.
    const current = s.id === activeStep ? ' aria-current="step"' : "";
    return `<button class="stepbtn ${cls}" type="button" data-step-id="${s.id}"${current} ${navDisabled ? "disabled" : ""} ><span class="num">${stepNumber}</span><span class="step-title">${esc(s.title)}</span>${badge && `<span class="step-tags">${badge}</span>`}</button>`; // one line per step; the description is in page help (W2-00)
  }
  const groups = [];
  let cg = null;
  allSteps.forEach((s) => {
    if (!s.group) return;
    if (!cg || cg.name !== s.group) {
      cg = { name: s.group, steps: [] };
      groups.push(cg);
    }
    cg.steps.push(s);
  });
  const orderedGroups = window.RPNav ? window.RPNav.orderGroups(groups, navMode) : groups;
  if (window.RPNav && !q)
    window.RPNav.seedOpenGroup(
      navGroupsOpenedByUser,
      orderedGroups,
      navMode,
      (g) => g.steps.reduce((n, s) => n + statsOf(s.id).missing.length, 0),
      planLoaded,
    );
  orderedGroups.forEach((g) => {
    // Plan Status is a pinned link, not a one-page heading.
    if (g.name === "Plan Status") {
      html += g.steps.map(stepButton).join("");
      return;
    }
    const isActive = g.steps.some((s) => s.id === activeStep);
    const gMissing = g.steps.reduce(
      (n, s) => n + statsOf(s.id).missing.length,
      0,
    );
    const badge = missingBadgeHtml(gMissing) +
      (window.attention?.badge(g.steps.map((s) => s.id), "at-group") || "");
    const todo = g.steps.filter((s) => statsOf(s.id).missing.length).length;
    const countWord = todo ? " to do" : g.steps.length === 1 ? " page" : " pages";  // the word hides in a narrow sidebar (CSS)
    const count = `<span class="nav-group-count">${todo || g.steps.length}<span class="ngc-word">${countWord}</span></span>`;
    const open = isActive || navGroupsOpenedByUser.has(g.name) ? "open" : "";
    html += `<details class="nav-group" data-group="${esc(g.name)}" ${open}><summary class="nav-group-summary"><span class="nav-group-name">${esc(g.name)}${badge}</span>${count}${window.RPNav ? window.RPNav.iconHtml(g.name) : ""}</summary><div class="nav-group-steps">`;
    g.steps.forEach((s) => {
      html += stepButton(s);
      // Workspace tabs (e.g. Actual Spending's This year / Analysis) are
      // switched inside the page itself, so they no longer get left-nav
      // children. detailed_results is a hidden step (only appears in this
      // loop when it IS activeStep, see the `s.hidden && s.id !== activeStep`
      // filter above), so its sheet-picker nav only renders while viewing it.
      if (s.id === "detailed_results") {
        html += renderDetailedResultsNav();
      }
    });
    html += `</div></details>`;
  });
  box.innerHTML = html;
  if (window.RPNav) window.RPNav.afterRender(navMode);
  if (focusedStepId && box.querySelector) {
    const again = box.querySelector('[data-step-id="' + focusedStepId + '"]');
    if (again && again.focus) again.focus({ preventScroll: true });
  }
  updateUnsaved();
}
Object.assign(window, {
  overallStats, planStateArtifactsReady, planStateFresh, refreshBuildStatus, renderSteps,
  missingBadgeHtml, reportsUiContext, stepBadgeHtml, stepStats, unsavedChangeCount, updatePlanStateBanner, updateUnsaved,
});
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { refreshBuildStatus, snoozeNotice });
