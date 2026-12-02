import { firstRunHtml, firstRunShouldShow } from "./dashboard_decomp_first_run.js";
import { showFailure } from "./dashboard_decomp_save_errors.js";
import { planStaleReason } from "./dashboard_decomp_step_stats.js";
// Extracted from dashboard.js by tools/js_codemod/extract_module.mjs.

export function showConfigCardHelp(key) {
  // Contextual help Phase 1: these cards call this on focus AND click. Opening the closed panel on
  // focus (mousedown) reflows the grid mid-click, so the button moves and the click is lost; focus
  // updates the panel text only and a click opens it, as with field help.
  const ev = window.event;
  if (window.RPHelp) window.RPHelp.pinned("config", key);
  if (!window.RPHelp || (ev && ev.type === "click")) ensureHelpPanelVisible();
  document.getElementById("helpPanel").innerHTML =
    SYSTEM_CONFIG_FIELD_HELP[key] || window.RPHelp?.pageHtml("system_configuration") || "";
}

// ── Workbook download (Settings → Data & Backups → Workbook download) ──
// Configurable filename root and desktop-only save folder for the workbook
// download, so "Download Workbook" stops handing back a same-name-every-time
// file (browser) or a cryptic OS-temp-file path (desktop app) -- see
// report_service.workbook_download_filename() and desktop_api.py's
// DesktopApi._convert() for the server/desktop halves of this fix.
let workbookDownloadSettings = null;
export function workbookDownloadControlsHtml() {
  const s = Object.assign(
    { filename_root: "Retirement Workbook", desktop_download_folder: "" },
    workbookDownloadSettings || {},
  );
  return `<div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('workbook_download')" data-on-focus="showConfigCardHelp('workbook_download')" data-help-scope><h3>Workbook download <button type="button" class="section-help-btn" aria-controls="helpPanel" aria-label="Help for Workbook download" data-on-click="showConfigCardHelp('workbook_download')">?</button></h3><label class="small">Filename <input id="workbookFilenameRoot" type="text" value="${esc(s.filename_root)}" style="width:220px"></label><label class="small">Desktop download folder <input id="workbookDownloadFolder" type="text" value="${esc(s.desktop_download_folder)}" placeholder="Default: OS Downloads folder" style="width:260px"></label><div class="table-actions"><button class="btn" type="button" data-on-click="event.stopPropagation();saveWorkbookDownloadSettings()" data-on-focus="event.stopPropagation();showConfigCardHelp('workbook_download')">Save</button> <button class="btn" type="button" data-on-click="event.stopPropagation();refreshWorkbookDownloadSettings()" data-on-focus="event.stopPropagation();showConfigCardHelp('workbook_download')">Refresh</button></div></div>`;
}
export async function refreshWorkbookDownloadSettings(silent = false) {
  try {
    workbookDownloadSettings = await api("/api/settings/workbook-download");
    if (!silent) showMessage("Workbook download settings refreshed.", "success");
    if (activeStep === "system_configuration") renderMain();
    return workbookDownloadSettings;
  } catch (e) {
    if (!silent)
      showMessage(
        "Workbook download settings unavailable: " + (e && e.message ? e.message : e),
        "error",
      );
    return null;
  }
}
export async function saveWorkbookDownloadSettings() {
  try {
    const filename_root =
      (document.getElementById("workbookFilenameRoot") || {}).value || "";
    const desktop_download_folder =
      (document.getElementById("workbookDownloadFolder") || {}).value || "";
    const out = await api("/api/settings/workbook-download", {
      method: "POST",
      body: JSON.stringify({ filename_root, desktop_download_folder }),
    });
    if (out && out.success === false) {
      showMessage(out.error || "Save failed.", "error");
      return;
    }
    workbookDownloadSettings = out;
    showMessage("Workbook download settings saved.", "success");
    renderMain();
  } catch (e) {
    showFailure("Could not save the workbook download settings.", "Check the choices, then save again.", e);
  }
}

export function recentChangesLogHtml() {
  const changes = [...sessionChanges.values()];
  const specials = [...sessionSpecialChanges];
  if (!changes.length && !specials.length)
    return '<p class="small" data-kind="state" style="margin:4px 0;color:var(--muted)">No field changes in this session yet.</p>';
  let html =
    '<div class="recent-changes-log"><table class="change-table"><thead><tr><th>Field</th><th>Source</th><th>Before</th><th>After</th><th></th></tr></thead><tbody>';
  changes.slice(0, 20).forEach((c) => {
    const src = c.sourceStep
      ? `<button class="btn tiny" type="button" data-step-id="${esc(c.sourceStep)}">${esc(c.sourceTitle || c.sourceStep)}</button>`
      : esc(c.group || "—");
    html += `<tr><td>${esc(c.label)}</td><td>${src}</td><td>${esc(c.before || "blank")}</td><td>${esc(c.after || "blank")}</td><td><button class="btn tiny" type="button" data-on-click="undoSessionFieldChange(${c.row_index})">Undo</button></td></tr>`;
  });
  if (changes.length > 20)
    html += `<tr><td colspan="5" class="small">${changes.length - 20} more changes.</td></tr>`;
  if (specials.length)
    html += `<tr><td colspan="5" class="small"><b>Table edits:</b> ${specials.map((s) => esc(s)).join(", ")}</td></tr>`;
  html += "</tbody></table></div>";
  return html;
}

export function undoSessionFieldChange(rowIndex) {
  const entry = [...sessionChanges.values()].find(
    (c) => c.row_index === Number(rowIndex),
  );
  if (!entry) {
    showMessage("Cannot undo: change not found in this session.", "error");
    return;
  }
  editValue(entry.row_index, entry.beforeStorage || entry.before, null);
  showMessage("Undone: " + entry.label);
  renderMain();
  renderSteps();
}

export function showYtdBlendChoiceModal(summary) {
  return new Promise(function (resolve) {
    const actual = (summary && summary.actual) || {};
    const spend = Number(actual.spending || 0);
    const earned = Number(actual.earned_income || 0);
    const asOf = summary && summary.ytd_end ? summary.ytd_end : "today";
    const parts = [];
    if (spend > 0)
      parts.push(
        "$" +
          spend.toLocaleString(undefined, { maximumFractionDigits: 0 }) +
          " of actual spending",
      );
    if (earned > 0)
      parts.push(
        "$" +
          earned.toLocaleString(undefined, { maximumFractionDigits: 0 }) +
          " of actual earned income",
      );
    const figures = parts.length
      ? parts.join(" and ")
      : "real transaction activity";
    const body =
      "<p>This workspace has " +
      esc(figures) +
      " tracked through <b>" +
      esc(asOf) +
      "</b>, independent of any plan you build here.</p>" +
      "<p><b>Use real actuals (recommended):</b> the new plan's current-year projection blends this real activity in for the remainder of the year — matches how the app models your actual ongoing plan.</p>" +
      '<p><b>Model as fully hypothetical:</b> ignores the real activity above and projects the whole current year from your entered assumptions only — use this for a detached "what-if" scenario that should not inherit real bank/brokerage activity.</p>' +
      '<p class="small" data-kind="state">You can change this later from the YTD Account Setup page.</p>';
    const previouslyFocused = document.activeElement;
    const overlay = document.createElement("div");
    overlay.className = "inapp-modal-overlay";
    overlay.innerHTML =
      '<div class="inapp-modal" role="dialog" aria-modal="true" aria-labelledby="ytd-choice-modal-title"><b class="inapp-modal-title" id="ytd-choice-modal-title">New plan and real year-to-date actuals</b><div class="inapp-modal-body">' +
      body +
      '</div><div class="inapp-modal-actions"><button class="btn ytd-choice-cancel" type="button">Cancel</button><button class="btn ytd-choice-hypothetical" type="button">Model as fully hypothetical</button><button class="btn primary ytd-choice-blend" type="button">Use real actuals (recommended)</button></div></div>';
    document.body.appendChild(overlay);
    function close(v) {
      overlay.remove();
      document.removeEventListener("keydown", onKey);
      if (previouslyFocused && typeof previouslyFocused.focus === "function") previouslyFocused.focus();
      resolve(v);
    }
    overlay.querySelector(".ytd-choice-blend").onclick = function () {
      close("blend");
    };
    overlay.querySelector(".ytd-choice-hypothetical").onclick = function () {
      close("hypothetical");
    };
    overlay.querySelector(".ytd-choice-cancel").onclick = function () {
      close(null);
    };
    overlay.onclick = function (e) {
      if (e.target === overlay) close(null);
    };
    function onKey(e) {
      if (e.key === "Escape") {
        close(null);
        return;
      }
      if (e.key === "Tab") {
        const focusable = overlay.querySelectorAll(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
        );
        if (!focusable.length) return;
        const first = focusable[0];
        const last = focusable[focusable.length - 1];
        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    }
    document.addEventListener("keydown", onKey);
    setTimeout(function () {
      const b = overlay.querySelector(".ytd-choice-blend");
      if (b) b.focus();
    }, 30);
  });
}

export function nbaPanelHtml() {
  let state,
    msg,
    action,
    cls = "nba-panel";
  if (!planLoaded) {
    state = "No plan loaded";
    msg =
      "Use Start New Plan or load a saved plan from the welcome page below to begin.";
    action = "";
    cls += " nba-idle";
  } else {
    const unsaved = unsavedChangeCount();
    const stats = overallStats();
    const artifacts = planStateArtifactsReady();
    const fresh = planStateFresh();
    const p = buildPreflight || {};
    if (unsaved) {
      state = "Unsaved changes";
      msg =
        unsaved +
        " pending change" +
        (unsaved === 1 ? "" : "s") +
        " — save before building again.";
      action =
        '<button class="btn primary" type="button" data-requires-app="1" data-on-click="saveAll(true)">Save Changes</button>';
      cls += " nba-warn";
    } else if (stats.missing && stats.missing.length) {
      const n = stats.missing.length;
      state = "Required fields missing";
      msg =
        n +
        " required field" +
        (n === 1 ? " is" : " are") +
        " blank — complete before building advisor-ready reports.";
      action =
        '<button class="btn" type="button" data-step-id="all_assumptions">Review Fields</button>';
      cls += " nba-warn";
    } else if (!artifacts) {
      state = "Ready to build";
      msg =
        "All required fields are complete. Build outputs to generate the workbook and results.";
      action =
        '<button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build</button>';
      cls += " nba-action";
    } else {
      const wbMtime = ((p.artifacts || {}).workbook || {}).mtime;
      const daysSince = wbMtime ? (Date.now() / 1000 - wbMtime) / 86400 : null;
      if (daysSince !== null && daysSince > 30) {
        const d = Math.round(daysSince);
        state = "Reports are stale";
        msg =
          "Last build was " +
          d +
          " day" +
          (d === 1 ? "" : "s") +
          " ago — build again to reflect any recent changes.";
        action =
          '<button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build again</button>';
        cls += " nba-warn";
      } else if (!fresh) {
        const why = planStaleReason();
        state = why.title;
        msg = why.detail;
        action =
          '<button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build again</button>';
        cls += " nba-warn";
      } else {
        state = "Reports are current";
        msg =
          "Plan is saved, required fields complete, and reports match the latest build.";
        action =
          '<button class="btn" type="button" data-step-id="detailed_results">View Results</button> <button class="btn" type="button" data-step-id="reports_and_review">Download</button>';
        cls += " nba-ok";
      }
    }
  }
  return (
    '<div class="' +
    cls +
    '"><div class="nba-status">' +
    esc(state) +
    '</div><div class="nba-message">' +
    esc(msg) +
    '</div><div class="nba-action">' +
    action +
    "</div></div>"
  );
}

export function renderWelcome() {
  if (firstRunShouldShow()) return firstRunHtml();
  var _autoLoad = _autoLoadPref !== null ? _autoLoadPref : false;
  try {
    if (_autoLoadPref === null)
      _autoLoad = localStorage.getItem("rpAutoLoad") === "1";
  } catch (_e) {}
  return `<div class="pane-head"><div class="eyebrow">Welcome</div><h2>Retirement planning workspace</h2><p>Enter source facts first, then model strategy and stress tests, run preflight, build, and review the workbook results.</p>${demoModeActive ? `<div class="section-note" data-kind="warn" data-help-section="start.demo_plan" style="margin:6px 0">You are viewing the demo plan (Alex &amp; Morgan). Your plan is unchanged. Click <b>Open Current Plan</b> to go back. ${window.RPHelp?.sectionButtonHtml("start.demo_plan") || ""}</div>` : ""}<div class="pane-actions"><button class="btn primary" data-requires-app="1" data-on-click="openCurrentPlan()">Open Current Plan</button><button class="btn" data-requires-app="1" data-on-click="openDemoPlan()">Open Demo Plan</button></div><details class="more-plan-actions"><summary>More plan actions</summary><div class="pane-actions"><button class="btn" data-on-click="loadSavedPlan()">Load Saved Plan</button><button class="btn" data-on-click="savePlanAs()">Save Plan As</button><button class="btn destructive" data-requires-app="1" data-on-click="startNewPlan()">Start New Plan</button><button class="btn destructive" data-on-click="resetDemoToDefaults()">Reset Demo to Defaults</button><button class="btn destructive remote-only" data-on-click="uploadRemotePlan('restore')">Restore From File</button></div></details><div style="margin:8px 0 4px;font-size:13px" data-help-section="start.auto_load"><label style="cursor:pointer;user-select:none"><input type="checkbox" id="autoLoadCheck"${_autoLoad ? " checked" : ""} data-on-change="setAutoLoad(this.checked)"> Auto-load plan on next start</label> ${window.RPHelp?.sectionButtonHtml("start.auto_load") || ""}</div></div>${nbaPanelHtml()}${taxFreshnessBannerHtml()}${planKpiMetricsHtml()}${firstRunChecklistHtml(false)}<div class="feature-grid"><div class="feature-card"><h3>Your plan</h3><ul><li><b>The saved plan</b> is the active source for all projections.</li><li><b>Plan files</b> can be exported for backup, sharing, or recovery.</li><li><b>Reports</b> are generated snapshots — edit the plan, then build again to update them.</li></ul></div><div class="feature-card"><h3>Save and build</h3><ul><li><b>Save Changes</b> stores ordinary fields, tables, category budgets, transaction edits, holdings, liabilities, and strategy-table edits.</li><li><b>Build</b> and <b>Download Workbook</b> save first, run preflight, then build again.</li><li>Use page-level reload buttons only when discarding unsaved page edits.</li></ul></div><div class="feature-card"><h3>Spending flow</h3><ul><li>Spending Model defines the Tracking Type, Group, and Category model, and holds the Housing, Wellness, and Travel detail.</li><li>Track &amp; Reconcile &gt; Actual Spending feeds spending analysis and actual-vs-model review.</li></ul></div><div class="feature-card"><h3>Final review</h3><ol><li>Open Analyze &gt; Build &amp; Results.</li><li>Check the readiness list for missing fields.</li><li>Resolve blockers, then build.</li><li>Review Impact and Results, then download the workbook.</li></ol></div></div>${closeoutChecklistHtml()}`;
}

export function renderSystemConfiguration() {
  return `<div class="system-config-panel"><section class="system-config-section"><div class="system-config-grid"><div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('pricing_mode')" data-on-focus="showConfigCardHelp('pricing_mode')"><h3>Pricing mode</h3><p class="small" data-kind="warn"><b>Privacy:</b> LIVE sends ticker symbols of your holdings and your IP to price services; OFFLINE mode makes no outside calls.</p><button class="btn" type="button" data-step-id="build_impact" data-on-focus="event.stopPropagation();showConfigCardHelp('pricing_mode')">Open Build History</button> <button class="btn primary" type="button" data-on-click="event.stopPropagation();refreshLivePrices()" data-on-focus="event.stopPropagation();showConfigCardHelp('pricing_mode')">Refresh Prices</button> <button class="btn" type="button" data-on-click="event.stopPropagation();freezePricingSnapshot()" data-on-focus="event.stopPropagation();showConfigCardHelp('pricing_mode')">Freeze latest prices</button> <button class="btn" type="button" data-on-click="event.stopPropagation();unfreezePricingSnapshot()" data-on-focus="event.stopPropagation();showConfigCardHelp('pricing_mode')">Unfreeze prices</button></div>${localBackupControlsHtml()}${monarchAutoUpdateControlsHtml()}${workbookDownloadControlsHtml()}<div class="feature-card" tabindex="0"><h3>Help: Concepts Guide</h3><p class="small" data-kind="state"><a href="/frontend/concepts.html" target="_blank" rel="noopener">Open the Concepts Guide</a>: plain-English help for every page, with a glossary.</p></div><div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('session_changes')" data-on-focus="showConfigCardHelp('session_changes')"><h3>Session changes</h3>${recentChangesLogHtml()}</div><div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('system_config_console')" data-on-focus="showConfigCardHelp('system_config_console')"><h3>System configuration console</h3><button class="btn primary" type="button" data-on-click="event.stopPropagation();openSystemConfigurationConsole()" data-on-focus="event.stopPropagation();showConfigCardHelp('system_config_console')">Open System Configuration Console</button> <a class="btn" href="/plan-assumptions" data-on-click="event.stopPropagation()">Plan assumptions</a></div><div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('annualized_actuals')" data-on-focus="showConfigCardHelp('annualized_actuals')"><h3>Annualized actuals</h3><p class="small" data-kind="warn">Overwrites <b>every</b> category budget. No undo — export a backup first.</p><button class="btn" type="button" data-on-click="event.stopPropagation();loadAnnualizedActuals()" data-on-focus="event.stopPropagation();showConfigCardHelp('annualized_actuals')">Load annualized current spend</button></div><div class="feature-card" tabindex="0" data-on-click="showConfigCardHelp('csv_backup')" data-on-focus="showConfigCardHelp('csv_backup')"><h3>CSV backup</h3><p class="small" data-kind="state">Importing a folder of CSV files shows a preview first.</p><button class="btn" type="button" data-on-click="event.stopPropagation();exportCsvBackup()" data-on-focus="event.stopPropagation();showConfigCardHelp('csv_backup')">Export CSV backup</button> <button class="btn" type="button" data-on-click="event.stopPropagation();exportPlanFolder()">Export to folder</button> <button class="btn" type="button" data-on-click="event.stopPropagation();importPlanFolder()">Import from folder</button></div></div></section></div>`;
}

export async function refreshLivePrices() {
  try {
    showMessage("Refreshing prices from live providers...");
    const out = await api("/api/prices/refresh", {
      method: "POST",
      body: JSON.stringify({}),
    });
    const r = out.result || {};
    const resolved = Number(r.prices_resolved || 0);
    const requested = Number(r.symbols_requested || 0);
    const live = Number(r.live_prices_resolved || 0);
    showMessage(
      out.success
        ? `Prices refreshed: ${live} live quote${live === 1 ? "" : "s"}, ${resolved}/${requested} symbols resolved.`
        : "Price refresh completed with warnings — open Build History or pricing diagnostics to review.",
      out.success ? "success" : "error",
    );
    buildPreflight = null;
    await refreshPreflightForReview();
  } catch (e) {
    showMessage(
      "Price refresh failed: " + (e && e.message ? e.message : e),
      "error",
    );
  }
}

export async function freezePricingSnapshot() {
  try {
    const out = await api("/api/prices/freeze", {
      method: "POST",
      body: JSON.stringify({}),
    });
    showMessage(
      `Frozen pricing snapshot with ${Number(out.symbol_count || 0)} symbol${Number(out.symbol_count || 0) === 1 ? "" : "s"}.`,
      "success",
    );
    buildPreflight = null;
    await refreshPreflightForReview();
  } catch (e) {
    showMessage(
      "Pricing freeze failed: " + (e && e.message ? e.message : e),
      "error",
    );
  }
}

export async function unfreezePricingSnapshot() {
  try {
    await api("/api/prices/unfreeze", {
      method: "POST",
      body: JSON.stringify({}),
    });
    showMessage(
      "Pricing snapshot freeze removed. Future builds will use the configured pricing mode.",
      "success",
    );
    buildPreflight = null;
    await refreshPreflightForReview();
  } catch (e) {
    showMessage(
      "Pricing unfreeze failed: " + (e && e.message ? e.message : e),
      "error",
    );
  }
}

export function exportCsvBackup() {
  const url = "/api/admin/csv-backup";
  showMessage("Exporting CSV backup...");
  if (window.__is_desktop_app__) {
    fetch(apiUrl(url))
      .then(function (r) {
        return r.json ? r.json() : r;
      })
      .then(function (out) {
        if (out && out.success === false)
          showMessage(
            "CSV backup failed: " + (out.error || "unknown error"),
            "error",
          );
        else showMessage("CSV backup exported.", "success");
      })
      .catch(function (e) {
        showMessage(
          "CSV backup error: " + (e && e.message ? e.message : e),
          "error",
        );
      });
    return;
  }
  window.location.href = apiUrl(url);
}

export function openSystemConfigurationConsole() {
  if (window.__is_desktop_app__) {
    // Call the pywebview bridge directly instead of relying on
    // location.href interception: WebView2/EdgeChromium does not always
    // allow pywebview_bridge.js to override Location.prototype.href (see
    // the try/catch there), so that path can silently fall through to a
    // real file:// navigation to a URL that doesn't exist on disk.
    if (window.pywebview && window.pywebview.api) {
      window.pywebview.api.navigate("/system-configuration");
    } else {
      window.addEventListener(
        "pywebviewready",
        function () {
          window.pywebview.api.navigate("/system-configuration");
        },
        { once: true },
      );
    }
    return;
  }
  location.href = "/system-configuration";
}

export function setAutoLoad(v) {
  try {
    localStorage.setItem("rpAutoLoad", v ? "1" : "0");
  } catch (_e) {}
  // Also persist server-side so the preference survives WebView2 session resets.
  fetch("/api/prefs", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ rpAutoLoad: v }),
  }).catch(function () {});
}

export function checklistItemStatus(stepIds) {
  if (!planLoaded) return { cls: "todo", label: "Open plan" };
  let missing = 0,
    required = 0,
    dirtyCount = 0;
  stepIds.forEach((id) => {
    const st = stepStats(id);
    missing += st.missing.length;
    required += st.required.length;
    dirtyCount += st.dirty.length;
  });
  if (dirtyCount) return { cls: "warn", label: "Edited" };
  if (missing) return { cls: "warn", label: missing + " missing" };
  if (required) return { cls: "done", label: "Ready" };
  return { cls: "todo", label: "Optional" };
}

export function firstRunChecklistHtml(compact = false) {
  const items = [
    {
      title: "Household foundation",
      desc: "People, dates, filing status, state, retirement timing, and planning horizon.",
      steps: ["household_people"],
      next: "household_people",
    },
    {
      title: "Income",
      desc: "Work income, Social Security, pensions, annuities, and retirement income streams.",
      steps: ["income_work", "income_retirement"],
      next: "income_work",
    },
    {
      title: "Spending and actuals",
      desc: "Spending Model (categories, housing, wellness, travel, large discretionary items); current-year transactions are under Track & Reconcile > Actual Spending.",
      steps: ["spending_core", "actual_spending"],
      next: "spending_core",
    },
    {
      title: "Assets and protection",
      desc: "Investment Holdings, Checking & Savings, Cash Reserves, Insurance, Other Assets & Debts, and Estate Inputs.",
      steps: [
        "holdings",
        "cash_accounts",
        "assets_home_cash",
        "annuity_death_benefits",
        "assets_special",
        "estate",
      ],
      next: "holdings",
    },
    {
      title: "Strategy",
      desc: "Taxes > Roth Conversion, Account Tax Basis and Charitable Giving; Analyze > Optimize for allocation and withdrawal strategy; and the optional Home Equity Line.",
      steps: [
        "roth_conversion",
        "account_tax_basis",
        "entity_charitable",
        "strategy_optimize",
        "heloc_strategy",
      ],
      next: "roth_conversion",
    },
    {
      title: "Stress tests",
      desc: "Analyze > Stress Test: Monte Carlo, survivor, long-term care, and optional divorce/QDRO stress.",
      steps: ["strategy_stress"],
      next: "strategy_stress",
    },
    {
      title: "Review and build",
      // Item 2.19 (finding U6): "Run preflight, build reports, ..." used to
      // describe Preflight as its own step before this checklist card
      // rendered on the Build tab too (it previously only appeared on the
      // now-retired separate Preflight tab). Rewritten for the merged flow
      // -- also avoids an accessible-name collision: this card's text
      // containing the substring "build reports" made Playwright's
      // getByRole('button', {name:'Build Reports'}) in the E2E suite match
      // this card instead of the real Build Reports button once both
      // rendered on the same tab (tests/e2e/helpers.js's
      // triggerBuildAndWaitForOverlay).
      desc: "Check readiness, run the build, review impact and results, and download the final workbook.",
      steps: ["reports_and_review", "detailed_results"],
      next: "reports_and_review",
    },
  ];
  let html = `<div class="first-run-checklist ${compact ? "compact" : ""}"><div class="first-run-head"><div><h3>${compact ? "Workflow checklist" : "Recommended workflow"}</h3></div>${compact ? "" : '<button class="btn primary" type="button" data-step-id="reports_and_review">Open Build &amp; Results</button>'}</div><div class="first-run-items">`;
  items.forEach((item) => {
    const st = checklistItemStatus(item.steps);
    html += `<button class="first-run-item ${st.cls}" type="button" data-step-id="${esc(item.next)}"><span class="check-status">${esc(st.label)}</span><b>${esc(item.title)}</b><small>${esc(item.desc)}</small></button>`;
  });
  html += "</div></div>";
  return html;
}

export async function savePlanAs() {
  if (window.RetirementRemote?.enabled) return window.RetirementRemote.downloadPlan();
  if (!window.pywebview) {
    showMessage("File dialogs require the desktop app.", "error");
    return;
  }
  try {
    const result = await window.pywebview.api.show_save_dialog("myplan.rpx");
    if (!result || result.cancelled) return;
    if (hasUnsavedPlanChanges()) {
      showMessage("Saving current changes before exporting...");
      const ok = await saveWorkingCopy();
      if (!ok) {
        showMessage(
          "Could not save current changes before exporting. Plan file not saved.",
          "error",
        );
        return;
      }
    }
    const resp = await api("/api/plan/save-as", {
      method: "POST",
      body: JSON.stringify({ path: result.path }),
    });
    if (resp && resp.success) {
      showMessage("Plan saved to: " + result.path + (resp.activated ? " (now the active plan)" : ""));
      if (typeof refreshPlanSwitcher === "function") refreshPlanSwitcher();
    } else
      showMessage(
        "Save failed: " + ((resp && resp.error) || "unknown error"),
        "error",
      );
  } catch (e) {
    showFailure("Could not save the plan file.", "Check the name and folder, then try Save Plan As again.", e);
  }
}

export async function openDemoPlan() {
  if (hasUnsavedPlanChanges()) {
    const choice = await showSaveDiscardStayModal(
      "You have unsaved changes. Save them before opening the demo plan, discard them, or stay here?",
      { title: "Open Demo Plan" },
    );
    if (choice === "stay") return;
    if (choice === "save") {
      const ok = await saveAll(true);
      if (!ok) return;
    }
  }
  if (
    !(await showInAppConfirm(
      'This switches to the demo plan, a fictional household (Alex & Morgan) kept in its own plan file, so you can explore the app. Your own plan file is not changed — use "Exit demo" to switch back anytime.',
      { title: "Open Demo Plan", confirmLabel: "Open Demo Plan", variant: "warn" },
    ))
  )
    return;
  try {
    const resp = await api("/api/plan/open-demo", {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (resp && resp.success) {
      showMessage("Demo plan loaded.", "success");
      await loadAll({ source: "Demo plan", preferLocal: false });
      renderMain();
    } else
      showMessage(
        "Could not open demo plan: " + ((resp && resp.error) || "unknown error"),
        "error",
      );
  } catch (e) {
    showFailure("Could not open the demo plan.", "Reload the page and try again.", e);
  }
}

export async function openCurrentPlan() {
  try {
    if (demoModeActive) {
      const resp = await api("/api/plan/exit-demo", {
        method: "POST",
        body: JSON.stringify({}),
      });
      if (!resp || !resp.success) {
        showMessage(
          "Could not switch back to your plan: " + ((resp && resp.error) || "unknown error"),
          "error",
        );
        return;
      }
      if (resp.restored) showMessage("Your plan is back.", "success");
    }
    await loadAll({ source: "Local database", preferLocal: false });
    renderMain();
  } catch (e) {
    showFailure("Could not open your plan.", "Reload the page, or use Load Saved Plan to pick the file.", e);
  }
}

export async function resetDemoToDefaults() {
  if (
    !(await showInAppConfirm(
      "This discards any edits made in the demo plan and recreates it from the shipped Alex & Morgan fixtures. Your own plan is not affected. This cannot be undone.",
      { title: "Reset Demo to Defaults", confirmLabel: "Reset Demo", variant: "warn" },
    ))
  )
    return;
  try {
    const resp = await api("/api/plan/reset-demo", {
      method: "POST",
      body: JSON.stringify({}),
    });
    if (resp && resp.success) {
      showMessage("Demo reset to defaults.", "success");
      if (demoModeActive) {
        await loadAll({ source: "Demo plan", preferLocal: false });
        renderMain();
      }
    } else
      showMessage(
        "Could not reset demo: " + ((resp && resp.error) || "unknown error"),
        "error",
      );
  } catch (e) {
    showFailure("Could not reset the demo plan.", "Reload the page and try again.", e);
  }
}

export async function loadSavedPlan() {
  if (window.RetirementRemote?.enabled) return window.RetirementRemote.uploadPlan("open");
  if (hasUnsavedPlanChanges()) {
    const choice = await showSaveDiscardStayModal(
      "You have unsaved changes. Save them before loading a different plan, discard them, or stay here?",
      { title: "Load Saved Plan" },
    );
    if (choice === "stay") return;
    if (choice === "save") {
      const ok = await saveAll(true);
      if (!ok) return;
    }
  }
  if (!window.pywebview) {
    showMessage("File dialogs require the desktop app.", "error");
    return;
  }
  if (
    !(await showInAppConfirm(
      "This opens the chosen plan file and makes it the active plan. Your current plan file is not changed; switch back to it from the Plan list in the header.",
      { title: "Load Saved Plan", confirmLabel: "Load Plan", variant: "warn" },
    ))
  )
    return;
  try {
    const result = await window.pywebview.api.show_open_dialog();
    if (!result || result.cancelled) return;
    const resp = await api("/api/plan/load-file", {
      method: "POST",
      body: JSON.stringify({ path: result.path }),
    });
    if (resp && resp.success) {
      showMessage("Plan loaded from " + result.path);
      await loadAll({ source: "Loaded from file", preferLocal: false });
      renderMain();
    } else
      showMessage(
        "Load failed: " + ((resp && resp.error) || "unknown error"),
        "error",
      );
  } catch (e) {
    showFailure("Could not load the plan file.", "Check that it is a saved plan (.rpx), then try again.", e);
  }
}

export async function loadTaxFreshnessStatus() {
  if (taxFreshnessLoading || taxFreshnessData) return;
  taxFreshnessLoading = true;
  try {
    const out = await api("/api/admin/tax-law-dashboard");
    taxFreshnessData = out;
  } catch (e) {
    taxFreshnessData = { success: false, rows: [] };
  }
  taxFreshnessLoading = false;
  renderMain();
}

// "state_tax" -> "State tax"; status codes become a sentence (system review 2026-11-28, UX-04).
const plainConstantName = (n) => String(n || "A reference value").replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());
function plainFreshness(r) {
  const s = String(r.status || "").toUpperCase(), when = r.last_reviewed ? `Last checked ${r.last_reviewed}. ` : "";
  return when + (s.includes("BY_STATE") ? "Check it against your state's current rules." : s.includes("STALE") ? `The value is out of date for ${r.year || "this year"}.` : "Check it against this year's official figure.");
}
export function taxFreshnessBannerHtml() {
  if (!taxFreshnessData) {
    if (!taxFreshnessLoading) setTimeout(loadTaxFreshnessStatus, 0);
    return "";
  }
  const rows = (taxFreshnessData.rows || []).filter((r) => {
    const status = String(r.status || "").toUpperCase();
    if (status.includes("UNTIL_LAW_CHANGE")) return false;
    return r.blocking || status.includes("STALE") || status.includes("REVIEW");
  });
  if (!rows.length) return "";
  const items = rows
    .slice(0, 6)
    .map(
      (r) =>
        `<li><b>${esc(plainConstantName(r.constant))}</b> (${esc(r.category || "")}): ${esc(plainFreshness(r))}</li>`,
    )
    .join("");
  return `<div class="section-note warning" data-kind="warn" title="These constants drive tax brackets, IRMAA, Social Security, state tax, and capital market return calculations. Confirm before relying on projections."><b>${rows.length} tax or benefit value${rows.length === 1 ? " needs" : "s need"} a yearly check.</b> Confirm each against this year's official source.<ul class="inapp-modal-list">${items}</ul><button class="btn tiny" type="button" data-page="system_configuration" data-on-click="openSystemConfigurationConsoleAt(this.dataset.page)">Open tax-law dashboard</button></div>`;
}

export function renderDetailedResults() {
  return window.RetirementReportsUI.renderDetailedResults(reportsUiContext());
}

export function renderBuildPreflightPanel() {
  const p = buildPreflight || {};
  const blockers = p.blockers || [],
    warnings = p.warnings || [],
    recs = p.recommendations || [];
  let cls = blockers.length
    ? "bad"
    : warnings.length
      ? "warn"
      : p.current
        ? "ok"
        : "warn";
  let title = blockers.length
    ? "Build preflight blocked"
    : warnings.length
      ? "Build preflight warnings"
      : p.current
        ? "Report package current"
        : "Build preflight ready";
  let body = "";
  if (!buildPreflight) {
    body =
      '<p class="small" data-kind="state">Preflight runs automatically before build; Refresh Preflight checks again now.</p>';
  } else {
    body += `<p class="small">Readiness: <b>${esc(p.readiness || "unknown")}</b>. Saved rows checked: ${Number(p.row_count || 0)}. Required missing: ${Number(p.missing_required_count || 0)}. Schema issues: ${Number(p.schema_error_count || 0)}.</p>`;
    const items = [
      ...blockers.map((x) => ["Blocker", x]),
      ...warnings.map((x) => ["Warning", x]),
      ...recs.map((x) => ["Next", x]),
    ];
    if (items.length) {
      body +=
        "<ul>" +
        items
          .slice(0, 10)
          .map(([k, v]) => `<li><b>${esc(k)}:</b> ${esc(v)}</li>`)
          .join("") +
        "</ul>";
    } else
      body +=
        '<p class="small" data-kind="state">No preflight warnings found for the saved local plan.</p>';
    // WI-010 / WI-010a: limitation notices (display only; they never change readiness).
    const notices = p.limitation_notices || [];
    if (notices.length) {
      body += '<p class="small" data-kind="state"><b>Limitations of this plan</b></p><ul class="limitation-notices">';
      notices.forEach((n) => {
        body += `<li data-notice="${esc(n.id)}"><b>${esc(n.severity === "warning" ? "Warning" : "Note")}:</b> ${esc(n.text)}`;
        if ((n.families || []).length)
          body += "<ul>" + n.families.map((f) => `<li>${esc(f.family)}: ${esc(f.status)}</li>`).join("") + "</ul>";
        body += "</li>";
      });
      body += "</ul>";
    }
  }
  return `<div class="preflight-panel ${cls}"><div><h3>${esc(title)}</h3>${body}</div><div class="preflight-actions"><button class="btn" type="button" data-on-click="refreshPreflightForReview()">Refresh Preflight</button></div></div>`;
}

export function renderReview() {
  const fresh = planStateFresh();
  const arts = planStateArtifactsReady();
  const unsaved = unsavedChangeCount();
  let statusHtml = "";
  if (unsaved)
    statusHtml = `<div class="section-note warning"><b>${unsaved} unsaved change${unsaved === 1 ? "" : "s"}.</b> Changes are saved automatically before download. <button class="btn tiny" type="button" data-requires-app="1" data-on-click="saveAll(true)">Save Now</button></div>`;
  else if (!fresh)
    statusHtml = `<div class="section-note warning" data-kind="warn"><b>Outputs may be stale.</b> ${esc(planStaleReason().short)} <button class="btn tiny" type="button" data-step-id="reports_and_review">Go to Build &amp; Results →</button></div>`;
  else if (arts)
    statusHtml =
      '<div class="section-note ok" data-kind="state">Report outputs are current.</div>';
  else
    statusHtml =
      '<div class="section-note" data-kind="state">No report outputs yet — build first, then download.</div>';
  return `<div class="reports-panel"><h3>Downloads</h3><p class="small" data-kind="state">Downloads build again automatically if outputs are not current.</p>${statusHtml}<div class="pane-actions"><button class="btn good" data-requires-app="1" data-on-click="downloadWithBuild('/api/xlsx','Workbook')">Download Workbook</button></div></div>`;
}

// The actual file-fetch mechanism, with no readiness gate of its own --
// separated out so a caller with its own gating logic (e.g.
// reportsAndReviewDownloadWorkbook(), row_model.js, which deliberately
// allows downloading a stale-but-real build after an explicit warning,
// something lastBuildOk's dirty-coupled semantics below would otherwise
// always block) can perform the download without going through
// downloadFile()'s lastBuildOk check.
export function performFileDownload(url) {
  if (window.__is_desktop_app__) {
    fetch(apiUrl(url))
      .then(function (r) {
        return (r.json ? r.json() : Promise.resolve({})).then(function (out) {
          if (!r.ok || (out && out.success === false)) {
            showMessage(
              "Download error: " + ((out && out.error) || "Unknown error"),
              "error",
            );
          }
        });
      })
      .catch(function (e) {
        showMessage("Download error: " + e.message, "error");
      });
    return;
  }
  window.location.href = apiUrl(url);
}

export function downloadFile(url) {
  // lastBuildOk is forced false by updateUnsaved() as soon as ANY input is
  // dirty (row_model.js), regardless of whether an earlier build in this
  // session actually succeeded -- so this gate really means "the saved plan
  // has unsaved edits or nothing has ever built successfully," not
  // specifically "no build exists." That's the right gate for this
  // function's callers (which all want a fresh build first), but wrong for
  // reportsAndReviewDownloadWorkbook()'s deliberate stale-download path --
  // see performFileDownload() above.
  if (!lastBuildOk) {
    showMessage(
      "Download is available after a successful build in this session. Click Build first.",
      "error",
    );
    return;
  }
  performFileDownload(url);
}

export function renderPlanDataReport() {
  var REPORT_SECS = [
    {
      id: "household",
      label: "Household & Timing",
      stepIds: ["household_people"],
    },
    {
      id: "income",
      label: "Income",
      stepIds: ["income_work", "income_retirement"],
    },
    {
      id: "spending",
      label: "Spending",
      // Wellness and Housing each have their own dedicated tab below, so
      // they're intentionally not repeated here. Other Spending's DAF
      // settings are field-based (Travel and Large Discretionary are
      // matrix/table data not shown on this flat summary page).
      stepIds: [
        "spending_core",
        "spending_travel",
        "spending_travel_extras",
        "entity_charitable",
        "ytd_transactions",
      ],
    },
    { id: "healthcare", label: "Wellness", stepIds: ["retirement_wellness"] },
    { id: "housing", label: "Housing", stepIds: ["spending_mortgage_events"] },
    {
      id: "assets",
      label: "Assets & Holdings",
      stepIds: [
        "holdings",
        "assets_home_cash",
        "assets_special",
        "annuity_death_benefits",
      ],
    },
    { id: "estate", label: "Estate", stepIds: ["estate"] },
    {
      id: "risk",
      label: "Risk & Assumptions",
      stepIds: ["monte_carlo_options", "scenarios", "allocation_policy"],
    },
  ];
  var active = activePlanReportSection || "household";
  var sec =
    REPORT_SECS.find(function (s) {
      return s.id === active;
    }) || REPORT_SECS[0];

  var nav = '<div class="plan-report-nav">';
  REPORT_SECS.forEach(function (s) {
    var cls = s.id === active ? "plan-report-tab active" : "plan-report-tab";
    nav +=
      '<button class="' +
      cls +
      '" type="button" data-on-click="setPlanReportSection(\'' +
      s.id +
      "')\">" +
      esc(s.label) +
      "</button>";
  });
  nav += "</div>";
  var tools =
    '<div class="plan-data-preview-tools"><div><b>Plan Summary preview</b><span>Read-only saved input packet for final review. Print or save this section as PDF before sharing reports.</span></div><div class="pane-actions"><button class="btn primary" type="button" data-on-click="printPage()">Print / Save PDF</button></div></div>';

  var body = "";

  if (sec.id === "assets") {
    body += '<div class="plan-report-section">';
    body += '<h3 class="group-title">Investment Holdings</h3>';
    if (window.holdingsPriceData === null) {
      if (!window.holdingsPriceLoading) setTimeout(loadHoldingsPriceData, 0);
      body += '<div class="section-note" data-kind="state">Loading current prices...</div>';
    }
    var holdingData = (ensureHoldingRows().data || []).slice();
    holdingData.sort(function (a, b) {
      var t = String(a.symbol || "").localeCompare(String(b.symbol || ""));
      if (t !== 0) return t;
      return String(a.purchase_date || "").localeCompare(
        String(b.purchase_date || ""),
      );
    });
    var byAccount = {};
    var acctOrder = [];
    var anyEstimate = false;
    holdingData.forEach(function (h) {
      var acct = String(h.account || "Unknown").trim();
      if (!byAccount[acct]) {
        byAccount[acct] = { byTicker: {}, tickerOrder: [] };
        acctOrder.push(acct);
      }
      var tk = String(h.symbol || "").trim() || "(no ticker)";
      if (!byAccount[acct].byTicker[tk]) {
        byAccount[acct].byTicker[tk] = [];
        byAccount[acct].tickerOrder.push(tk);
      }
      byAccount[acct].byTicker[tk].push(h);
    });
    if (acctOrder.length) {
      // Alphabetize accounts by their display (nickname) label for the review.
      acctOrder.sort(function (a, b) {
        return accountDisplayLabel(a).localeCompare(accountDisplayLabel(b));
      });
      body += '<div class="holdings-report">';
      acctOrder.forEach(function (acct) {
        var acctData = byAccount[acct];
        // Per-symbol totals and the account total up front so both are shown in
        // the collapsed <summary> lines, not only when the group is expanded.
        // Totals use current market value (last cached/live price), not cost basis.
        var tickerTotals = {};
        var acctTotal = 0;
        acctData.tickerOrder.forEach(function (tk) {
          var t = 0;
          acctData.byTicker[tk].forEach(function (h) {
            var lv = holdingLotCurrentValue(h);
            t += lv.value;
            if (lv.isEstimate) anyEstimate = true;
          });
          tickerTotals[tk] = t;
          acctTotal += t;
        });
        // Alphabetize symbols within the account, but always sort CASH last.
        var tickers = acctData.tickerOrder.slice().sort(function (a, b) {
          var ca = /^cash$/i.test(a),
            cb = /^cash$/i.test(b);
          if (ca !== cb) return ca ? 1 : -1;
          return String(a).localeCompare(String(b));
        });
        body +=
          '<details class="holdings-account-group"><summary>' +
          esc(accountDisplayLabel(acct)) +
          ' <span class="small holdings-group-total">' +
          esc(currencyDisplay(acctTotal)) +
          '</span></summary><div class="holdings-ticker-list">';
        tickers.forEach(function (tk) {
          var lots = acctData.byTicker[tk];
          var tickerTotal = tickerTotals[tk];
          body +=
            '<details class="holdings-ticker-group"><summary>' +
            esc(tk) +
            ' <span class="small holdings-group-total">' +
            esc(currencyDisplay(tickerTotal)) +
            "</span></summary>";
          body +=
            '<div class="lot-table-wrap"><table class="lot-table"><thead><tr><th>Date</th><th>Shares</th><th>Cost Basis/sh</th><th>Current Value</th><th>Lot Type</th></tr></thead><tbody>';
          lots.forEach(function (h) {
            var lv = holdingLotCurrentValue(h);
            var estMark = lv.isEstimate
              ? ' <span class="small" title="No cached/live price found for this symbol; showing cost basis as a fallback estimate.">≈</span>'
              : "";
            body +=
              "<tr><td>" +
              esc(h.purchase_date || "") +
              "</td><td>" +
              esc(h.shares || "") +
              "</td><td>" +
              esc(currencyDisplay(h.purchase_price || 0)) +
              "</td><td>" +
              esc(currencyDisplay(lv.value)) +
              estMark +
              "</td><td>" +
              esc(h.lot_type || "") +
              "</td></tr>";
          });
          body += "</tbody></table></div></details>";
        });
        body +=
          '</div><div class="holdings-account-subtotal"><b>' +
          esc(accountDisplayLabel(acct)) +
          " total: " +
          esc(currencyDisplay(acctTotal)) +
          "</b></div></details>";
      });
      body += "</div>";
      if (anyEstimate)
        body +=
          '<div class="section-note small" data-kind="warn">≈ No cached or live price for some symbols; their cost basis is a fallback estimate.</div>';
    } else {
      body +=
        '<p class="small" data-kind="state">No holdings loaded. Add holdings on the Investment Holdings tab.</p>';
    }
    body += "</div>";
  }

  (sec.stepIds || []).forEach(function (stepId) {
    if (stepId === "holdings") return;
    var stepRows = rowsForStep(stepId);
    // For the estate step: hide Special Needs rows unless the Special Needs
    // Planning optional workbook module is enabled.
    if (
      stepId === "estate" &&
      !optionalFunctionEnabled("special_needs_planning")
    ) {
      stepRows = stepRows.filter(function (r) {
        return !norm(r.subsection || "").startsWith("sn_");
      });
    }
    if (!stepRows.length) return;
    var stepDef = STEPS.find(function (s) {
      return s.id === stepId;
    });
    var stepTitle = stepDef ? stepDef.title : stepId;
    body += '<div class="plan-report-section">';
    body += '<h3 class="group-title">' + esc(stepTitle) + "</h3>";

    function renderReportRowGroup(groupRows, tight) {
      var out = '<div class="plan-report-rows' + (tight ? " plan-report-rows-tight" : "") + '">';
      groupRows.forEach(function (r) {
        var val = valOf(r);
        var display = String(val || "");
        if (typeof displayValueForInput === "function")
          try {
            display = displayValueForInput(r, val) || display;
          } catch (e) {}
        var isEmpty =
          !display || display.trim() === "" || display.trim() === "0";
        out +=
          '<div class="plan-report-row' +
          (isEmpty ? " plan-report-empty" : "") +
          '">';
        out +=
          '<span class="plan-report-label">' +
          esc(humanLabel(r.label, r)) +
          "</span>";
        out +=
          '<span class="plan-report-value' +
          (isEmpty ? " muted" : "") +
          '">' +
          esc(isEmpty ? "—" : display) +
          "</span>";
        out += "</div>";
      });
      out += "</div>";
      return out;
    }

    if (stepId === "household_people") {
      // One row per person (member 1 / member 2), plus a third row for
      // household-level fields neither person owns (residence state, filing
      // status, survivor assumptions) -- rather than one flat grid that
      // interleaves both people's fields depending on how many columns
      // happen to fit at the viewport's current width.
      var personGroups = [1, 2]
        .map(function (n) {
          var prefix = "member_" + n + "_";
          var pRows = stepRows.filter(function (r) {
            return norm(r.label || "").indexOf(prefix) === 0;
          });
          return { n: n, rows: pRows };
        })
        .filter(function (g) {
          return g.rows.length;
        });
      var personLabels = new Set();
      personGroups.forEach(function (g) {
        g.rows.forEach(function (r) {
          personLabels.add(norm(r.label));
        });
      });
      var otherRows = stepRows.filter(function (r) {
        return !personLabels.has(norm(r.label));
      });
      personGroups.forEach(function (g) {
        body +=
          '<div class="plan-report-subsection">' +
          esc(personDisplayName(g.n)) +
          "</div>";
        body += renderReportRowGroup(g.rows, true);
      });
      if (otherRows.length) {
        body += '<div class="plan-report-subsection">Other</div>';
        body += renderReportRowGroup(otherRows, true);
      }
      body += "</div>";
      return;
    }

    if (stepId === "spending_mortgage_events") {
      // Current Home comes first (right under the "Housing" title, no
      // subsection label of its own -- this page is already about the
      // current home) and absorbs the current-home value/basis/appreciation
      // fields that otherwise live under a separate "Home" (Other Assets)
      // group at the end. Mortgage and any planned-move scenarios keep
      // their own labeled groups after it, in their existing order.
      var currentHomeRows = stepRows.filter(function (r) {
        return (
          (r.section === "Housing" && norm(r.subsection) === "current_home") ||
          (r.section === "Other Assets" && norm(r.subsection) === "home")
        );
      });
      var chSet = new Set(currentHomeRows);
      var housingRestRows = stepRows.filter(function (r) {
        return !chSet.has(r);
      });
      if (currentHomeRows.length) body += renderReportRowGroup(currentHomeRows, false);
      var byHousingSub = {};
      var housingSubOrder = [];
      housingRestRows.forEach(function (r) {
        var sub = r.subsection || "";
        if (!byHousingSub[sub]) {
          byHousingSub[sub] = [];
          housingSubOrder.push(sub);
        }
        byHousingSub[sub].push(r);
      });
      housingSubOrder.forEach(function (sub) {
        var subRows = byHousingSub[sub];
        if (sub) {
          var subLabel = humanLabel(sub, null);
          if (subLabel && subLabel !== sub)
            body +=
              '<div class="plan-report-subsection">' + esc(subLabel) + "</div>";
        }
        body += renderReportRowGroup(subRows, false);
      });
      body += "</div>";
      return;
    }

    var bySub = {};
    var subOrder = [];
    stepRows.forEach(function (r) {
      var sub = r.subsection || "";
      if (!bySub[sub]) {
        bySub[sub] = [];
        subOrder.push(sub);
      }
      bySub[sub].push(r);
    });
    subOrder.forEach(function (sub) {
      var subRows = bySub[sub];
      if (sub) {
        var subLabel = humanLabel(sub, null);
        if (subLabel && subLabel !== sub)
          body +=
            '<div class="plan-report-subsection">' + esc(subLabel) + "</div>";
      }
      body += renderReportRowGroup(subRows, false);
    });
    body += "</div>";
  });

  if (!body && sec.id !== "assets") {
    body =
      '<div class="section-note" data-kind="state">No data found for this section. Fill in the input tabs and save.</div>';
  }

  return (
    '<div class="holdings plan-report-wrap">' + tools + nav + body + "</div>"
  );
}

export function renderReportsBuild() {
  const fresh = planStateFresh();
  const arts = planStateArtifactsReady();
  let statusHtml = "";
  if (lastBuildSummary) {
    const ts =
      lastBuildSummary.timestamp || lastBuildSummary.build_timestamp || "";
    const qc = lastBuildSummary.qc_result || "not reviewed";
    statusHtml = `<div class="section-note ${fresh ? "ok" : "warn"}" data-kind="${fresh ? "state" : "warn"}">Last build${ts ? " — " + esc(ts) : ""} — QC: ${esc(qc)}. ${fresh ? "Outputs are current." : planStaleReason().short + " Rebuild for current outputs."}</div>`;
  } else if (arts) {
    statusHtml =
      '<div class="section-note ok" data-kind="state">Report outputs are present but no build summary is on record.</div>';
  } else {
    statusHtml =
      '<div class="section-note" data-kind="state">No build on record. Build creates the workbook and the Results page.</div>';
  }
  return `<div class="reports-panel"><h3>Build</h3><div class="pane-actions"><button class="btn primary" type="button" data-requires-app="1" data-on-click="runBuild(false)">Build</button><button class="btn" type="button" data-on-click="refreshBuildStatus()">Refresh Status</button></div>${statusHtml}</div>`;
}

// Reports & Review redesign: no tab strip -- Build/Download/Compare live in
// the persistent page header (primaryActionForStep(), dashboard.js) instead,
// and this page always shows Impact (unchanged content, extracted into
// renderImpactSectionContent() -- see dashboard_decomp_row_model.js) and
// Plan Data Review together. Preflight's blockers fold into a compact note
// instead of their own tab; Results links out to its own standalone page
// instead of embedding the full detailed-workbook dashboard inline.
export function renderReportsAndReview() {
  const stats = overallStats();
  const missing = stats.missing || [];
  const preflightNote = missing.length
    ? `<div class="section-note warn"><b>${missing.length} required field${missing.length === 1 ? "" : "s"} missing.</b> ${missing
        .slice(0, 5)
        .map((r) => esc(humanLabel(r.label, r)))
        .join(", ")}${missing.length > 5 ? ", …" : ""}</div>`
    : "";
  const impactSection =
    '<div class="build-impact"><div class="impact-panel">' +
    unsavedChangesPromptBar() +
    renderImpactSectionContent() +
    "</div></div>";
  // Collapsed by default: this is a full read-only dump of every plan input,
  // useful for a final review pass but not something to land open on every
  // visit to this page (the View Workbook link in the header, not this
  // section, is the "check my results" affordance).
  const planDataSection =
    '<details class="plan-data-review-section"><summary class="section-header">Plan Review</summary>' +
    renderPlanDataReport() +
    "</details>";
  return (
    '<div class="reports-and-review">' +
    preflightNote +
    impactSection +
    planDataSection +
    "</div>"
  );
}

export async function startNewPlan() {
  if (hasUnsavedPlanChanges()) {
    const choice = await showSaveDiscardStayModal(
      "You have unsaved changes. Save them before starting a new plan, discard them, or stay here?",
      { title: "Start New Plan" },
    );
    if (choice === "stay") return;
    if (choice === "save") {
      const ok = await saveAll(true);
      if (!ok) return;
    }
  } else if (!(await showInAppConfirm("This clears the household facts in your plan so you can start again. The app backs up the plan first, and you can get it back with Load Saved Plan.",
    { title: "Start New Plan", confirmLabel: "Start New Plan", variant: "warn" }))) return;
  let ytdBlendChoice = null;
  try {
    const status = await api("/api/ytd/status");
    const summary = (status && status.summary) || {};
    const actual = summary.actual || {};
    if (
      summary.enabled &&
      (Number(actual.spending || 0) > 0 ||
        Number(actual.earned_income || 0) > 0)
    ) {
      const choice = await showYtdBlendChoiceModal(summary);
      if (choice === null) return;
      ytdBlendChoice = choice === "blend";
    }
  } catch (e) {
    /* YTD status unavailable — proceed with default blend-on behavior */
  }
  try {
    await api("/api/plan/blank", {
      method: "POST",
      body: JSON.stringify(
        ytdBlendChoice === null ? {} : { ytd_blend_enabled: ytdBlendChoice },
      ),
    });
    sessionChanges.clear();
    sessionSpecialChanges.clear();
    dirty.clear();
    window.holdingsChanged = false;
    liabilitiesChanged = false;
    travelExtrasChanged = false;
    liquidityChanged = false;
    forcedConversionsChanged = false;
    ytdTransactionsChanged = false;
    ytdAccountsChanged = false;
    taxonomyData = null;
    taxonomyFlat = {};
    taxonomyError = "";
    if (window.resetSpendingAdjustments) window.resetSpendingAdjustments();
    spendingModelData = null;
    spendingModelError = "";
    mappingRules = null;
    rulesChanged = false;
    taxBudget = {};
    taxBudgetChanged = false;
    taxBudgetLoaded = false;
    budgetLines = [];
    budgetLinesChanged = false;
    budgetLinesLoaded = false;
    budgetSectionMode = {};
    categoryBudgetMode = {};
    groupBudgetMode = {};
    ytdData = null;
    sessionBaselineSummary = null;
    sessionBaselineCaptured = false;
    await loadAll({
      source: "New blank plan",
      preferLocal: false,
      silent: true,
    });
    activeStep = "household_people";
    lastBuildOk = false;
    planChatMessages = [];
    showMessage(
      "New blank plan started in the local database. User data is blank; option defaults are retained." +
        (ytdBlendChoice === false
          ? " This plan is modeled as fully hypothetical — real YTD actuals are excluded from the current-year projection."
          : ""),
    );
    renderMain();
    window.scrollTo({ top: 0 });
  } catch (e) {
    showFailure("Could not start a new plan.", "Reload the page and try again.", e);
  }
}

// Every export above is also on window for callers that still use bare globals (W3-02 removes entries as
// callers move to import). The markup reaches actions through the action registry at the end of the file.
Object.assign(window, {
  showConfigCardHelp,
  recentChangesLogHtml,
  showYtdBlendChoiceModal,
  renderWelcome,
  renderSystemConfiguration,
  freezePricingSnapshot,
  exportCsvBackup,
  openSystemConfigurationConsole,
  checklistItemStatus,
  firstRunChecklistHtml,
  savePlanAs,
  openCurrentPlan,
  loadSavedPlan,
  renderDetailedResults,
  renderBuildPreflightPanel,
  renderReview,
  renderPlanDataReport,
  renderReportsBuild,
  renderReportsAndReview,
  performFileDownload,
  downloadFile,
  workbookDownloadControlsHtml,
  refreshWorkbookDownloadSettings,
  saveWorkbookDownloadSettings,
  startNewPlan,
});
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { exportCsvBackup, freezePricingSnapshot, loadSavedPlan, openCurrentPlan, openDemoPlan,
  openSystemConfigurationConsole, refreshLivePrices, refreshWorkbookDownloadSettings, resetDemoToDefaults, savePlanAs, saveWorkbookDownloadSettings,
  setAutoLoad, showConfigCardHelp, startNewPlan, undoSessionFieldChange, unfreezePricingSnapshot,
  openSystemConfigurationConsoleAt: (page) => navigateTo(page).then((ok) => ok && openSystemConfigurationConsole()),
  setPlanReportSection: (...a) => window.setPlanReportSection(...a) });
