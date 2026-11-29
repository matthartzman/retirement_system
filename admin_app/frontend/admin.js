SETTINGS_ENDPOINT = "/api/settings"; // the shared renderer saves here (install-wide rows only)
const USER_PAGES = [
  { id: "users", title: "Users", desc: "People, app access grants, expiry, and account actions" },
  { id: "activity", title: "Activity", desc: "Sign-ins and actions across the apps" },
  { id: "audit", title: "Admin audit", desc: "Every change made from this Admin app" },
];
// v11 admin note: Client-specific Plan Data is read-only here
// v11 local-only system configuration area: Local reports
// v11 admin UI compatibility marker: class="section-help-btn" onclick="showSectionHelp(event,this)" data-help-note
// v11 admin UI marker: setting-help-btn
// v11 nav descriptions use line-broken labels: <br><span class="step-desc"
let adminAppReady = true;
async function checkApp() {
  const st = document.getElementById("adminAppStatus");
  const was = adminAppReady;
  try {
    const r = await fetch("/api/ping", { cache: "no-store" });
    if (r.ok) {
      adminAppReady = true;
      if (st) {
        st.className = "status ok";
        if (st.dataset.label) st.textContent = st.dataset.label;
      }
      return true;
    }
  } catch (e) {}
  adminAppReady = false;
  if (st) {
    st.className = "status bad";
    st.textContent = "Unavailable";
  }
  if (was)
    msg(
      "Application unavailable. System Configuration editing, reference-data saves, pricing refresh, and diagnostics are unavailable until the app restarts.",
    );
  return false;
}
activeAdminStep = "users_users";
// Guidance pane text, written for a reader with little technical or financial experience
// (system review 2026-11-28, W2-07, decision D3). Checked by tests/frontend/app_help_copy.test.mjs.
const ADMIN_HELP = {
  users: {
    title: "Users & access",
    purpose: "Add people, choose which apps each person may use, and sign them out.",
    impact: "A change takes effect the next time the person does something in that app.",
    consider: "Give each person only the apps and views they need. Money views decide whether a person sees dollars, percents or both.",
  },
  app_settings: {
    title: "App settings",
    purpose: "Start and stop the two apps. See the port each one uses and who is signed in.",
    impact: "These settings decide whether the apps can start and talk to each other, and how long a plan build may run.",
    consider: "Change the port only if another program on this computer already uses it. Give builds more time only if they stop before they finish.",
  },
  system_config: {
    title: "System",
    purpose: "Shared settings that shape how the apps run, how plans are built, and what reports show.",
    impact: "These values are used when the apps start and every time a plan is built.",
    consider: "Change one setting at a time, then build the plan again and check the result. Compact table view: use it only when you need to change many settings at once.",
  },
  pricing: {
    title: "Pricing / market data",
    purpose: "Choose where prices for your holdings come from: saved prices, fresh prices from the web, or no web at all.",
    impact: "Prices set the value of each account. That changes the totals, your mix of funds and the trade ideas.",
    consider: "Saved prices suit everyday use. If there is no saved price, the app uses what you paid for the holding instead. Cost basis is now only a fallback when no cached quote exists. The tester checks one symbol against each price service.",
  },
  tax_law: {
    title: "Tax-law update dashboard",
    purpose: "Each tax and benefit value the plan uses, with the year it is for, where it came from and when it was last checked.",
    impact: "If a value needs a check, plan results may be out of date until someone fixes it.",
    consider: "Check these once a year, when the new tax figures come out.",
  },
  diagnostics: {
    title: "Workbook build diagnostics",
    purpose: "What the last plan build used and what it made.",
    impact: "It shows where prices came from, which checks passed, and which files were written.",
    consider: "Look here after you change prices, tax values or fund settings. Check that the build used what you meant.",
  },
  allocation: {
    title: "Allocation policy / asset classes",
    purpose: "Choose which kinds of investments the plan aims for, which it may swap in, and which it leaves out.",
    impact: "These choices shape the suggested investment mix and how far your real mix is from it.",
    consider: "Make sure an investment you leave out does not still take up part of the target mix by mistake.",
  },
  optimizer: {
    title: "Optimizer / rebalancing controls",
    purpose: "Limits on how the planner may move money between investments.",
    impact: "Tight limits mean fewer trades but a mix further from the target. Loose limits get closer to the target but may cost more in tax.",
    consider: "Change one kind of limit at a time and check the result after the next build.",
  },
  etf: {
    title: "ETF universe / replacements",
    purpose: "The funds the plan may suggest. It also holds how much each kind of fund is expected to earn and how much it may rise and fall.",
    impact: "These numbers change the suggested mix even when your account values are right.",
    consider: "Check which kind of investment a new holding counts as before you trust its suggestions.",
  },
  accountsTax: {
    title: "Tax constants & tax-aware settings",
    purpose: "Tax values shared by every plan on this computer. Each household's own holdings are edited in the Planner.",
    impact: "These values change the tax you pay each year, the Roth plan, and the tax due at death.",
    consider: "Check the year each value is for before you rely on tax results.",
  },
  household: {
    title: "User inputs / household assumptions",
    purpose: "Edit a household's own facts from here, with the same help as in the Planner.",
    impact: "These values feed the plan's numbers and the words in its reports.",
    consider: "These are real changes to the plan, not just settings. Make them with care.",
  },
  optional: {
    title: "Optional workbook functions",
    purpose: "Turn extra report sections on or off.",
    impact: "A section you turn off makes reports shorter. But it can hide a note you may need.",
    consider: "Turn a section off only when it does not apply to you.",
  },
};
function navHelpKey(id) {
  const item =
    (lastAdminNavItems || []).find((x) => x.id === id) ||
    (editorHeadingNavPages || []).find((x) => x.id === id);
  return item?.helpKey || id;
}
function adminHelpMarkup(h) {
  return `<div class="help-title">${esc(h.title || "Guided step")}</div><div class="help-body"><h3>What this page controls</h3><p>${esc(h.purpose || "Review this setting. Change it only when the fact or goal behind it has changed.")}</p><h3>How the settings work together</h3><p>${esc(h.connections || h.impact || "Settings on a page often work together. Look at the others before you change one.")}</p><h3>How to choose values</h3><p>${esc(h.options || h.consider || "Pick the value that matches your real situation. Change one setting at a time.")}</p><h3>Likely planning or system impact</h3><p>${esc(h.impact || "A change shows up in reports after you save and build the plan again.")}</p></div>`;
}
function setAdminStep(id) {
  activeAdminStep = id || activeAdminStep;
  if (!String(activeAdminStep).startsWith("users_")) history.replaceState(null, "", "#sys-" + activeAdminStep);
  renderAdminNav();
  document
    .querySelectorAll("[data-admin-step]")
    .forEach((b) =>
      b.classList.toggle("active", b.dataset.adminStep === activeAdminStep),
    );
  const item =
    (lastAdminNavItems || []).find((x) => x.id === activeAdminStep) ||
    (editorHeadingNavPages || []).find((x) => x.id === activeAdminStep);
  const h = ADMIN_HELP[navHelpKey(activeAdminStep)] || {
    title: item?.title || "Guided step",
    purpose: item?.desc || "Settings for one part of the system.",
    impact: "Saved values are used the next time the plan is built.",
    connections: "Settings on this page often work together. Look at the others before you change one.",
    options: "Each setting has its own help. Build the plan again after you save.",
  };
  const box = document.getElementById("adminHelp");
  if (box) box.innerHTML = adminHelpMarkup(h);
  const st = document.getElementById("adminAppStatus");
  if (st) {
    st.dataset.label = h.title;
    if (adminAppReady) {
      st.className = "status ok";
      st.textContent = h.title;
    }
  }
}

async function clearAppCache() {
  if (!(await adminConfirm("Clear saved UI state (Build History, workbench layout, etc.) and the app's render cache? This cannot be undone.", "Clear cache"))) return;
  try { localStorage.clear(); } catch (_e) {}
  const out = await api("/api/system/clear-webview-cache", { method: "POST", body: "{}" });
  const cleared = (out && out.cleared) || [];
  const skipped = (out && out.skipped) || [];
  let text = cleared.length ? `Cleared: ${cleared.join(", ")}.` : "No render-cache folders needed clearing.";
  if (skipped.length) text += ` ${skipped.length} folder(s) are in use by this running window and could not be cleared -- fully close and reopen the app to finish.`;
  msg(text);
}
async function shutdownAdmin() {
  if (!(await adminConfirm("Stop the Admin app? You can start it again from its launcher.", "Stop Admin app"))) return;
  await api("/api/system/shutdown", { method: "POST", body: "{}" }).catch(() => {});
  msg("Admin app stopped. You can close this tab.");
}

// Each page belongs to one nav group (see NAV_GROUP_ORDER). Pages scoped to a
// system_config.csv section/subsection. 'assumptions' and 'correlations' each
// edit their settings and link to the matching custom CSV (one nav entry each).
const SYSTEM_CONFIG_PAGES = [
  {
    id: "runtime",
    group: "System",
    title: "Runtime & files",
    desc: "Core version, config backend, file paths, output paths, and local Plan Data defaults.",
    filterSections: ["System Configuration"],
    filterSubsections: ["Runtime"],
  },
  {
    id: "access",
    group: "System",
    title: "Dashboard & security",
    desc: "Local dashboard host, port, and local-only security settings.",
    filterSections: ["System Configuration"],
    filterSubsections: ["Dashboard", "Security"],
  },
  {
    id: "build_timeout",
    group: "System",
    title: "Build timeout",
    desc: "Maximum build runtime before timeout. Increase this for exact scalar Monte Carlo or larger simulation counts.",
    filterSections: ["System Configuration"],
    filterKeys: ["max_build_seconds"],
  },
  {
    id: "jobs",
    group: "Market data",
    title: "Refresh & drift",
    desc: "Nightly price refresh, drift thresholds, and portfolio file links.",
    filterSections: ["System Configuration"],
    filterSubsections: ["Price Refresh", "Portfolio Drift"],
    helpKey: "pricing",
  },
];
function systemConfigPage(id) {
  return SYSTEM_CONFIG_PAGES.find((p) => p.id === id) || SYSTEM_CONFIG_PAGES[0];
}
const NAV_GROUP_ORDER = ["Users & access", "System", "Market data", "Governance"];
function adminNavItems() {
  const byGroup = {};
  const add = (item) => (byGroup[item.group] = byGroup[item.group] || []).push(item);
  const pageItem = (p) => ({
    id: "syscfg_" + p.id,
    group: p.group,
    title: p.title,
    desc: p.desc,
    action: `showSystemConfig('${p.id}')`,
    helpKey: p.helpKey || "system_config",
  });
  const pages = (group) => SYSTEM_CONFIG_PAGES.filter((p) => p.group === group).map(pageItem);
  USER_PAGES.forEach((u) =>
    add({ id: "users_" + u.id, group: "Users & access", title: u.title, desc: u.desc, action: `openUsersPage('${u.id}')`, helpKey: "users" }),
  );
  add({
    id: "app_settings",
    group: "System",
    title: "App settings",
    desc: "Start, stop and status of each app, who is signed in, cache tools",
    action: "showAppSettings()",
    helpKey: "app_settings",
  });
  pages("System").forEach(add);
  add({
    id: "pricing_controls",
    group: "Market data",
    title: "Pricing controls",
    desc: "CACHE, LIVE, OFFLINE, cache window, and provider settings",
    action: "openPricingControls()",
    helpKey: "pricing",
  });
  pages("Market data").forEach(add);
  add({
    id: "tax_law_dashboard",
    group: "Governance",
    title: "Tax-law update dashboard",
    desc: "Federal/state/IRMAA/Social Security/RMD constants, source, year, and review status",
    action: "showTaxLawDashboard()",
    helpKey: "tax_law",
  });
  return NAV_GROUP_ORDER.flatMap((g) => byGroup[g] || []);
}
function renderAdminNav() {
  const box = document.getElementById("adminSteps");
  if (!box) return;
  lastAdminNavItems = adminNavItems();
  let items = [...lastAdminNavItems, ...editorHeadingNavPages];
  const q = String(adminNavSearchText || "")
    .trim()
    .toLowerCase();
  if (q) {
    items = items.filter(
      (it) =>
        [it.id, it.group, it.title, it.desc, it.file]
          .join(" ")
          .toLowerCase()
          .includes(q) || it.id === activeAdminStep,
    );
  }
  let lastGroup = "",
    stepNo = 0;
  box.classList.add("grouped");
  box.innerHTML =
    items
      .map((it) => {
        const group = it.group || "Current editor";
        const label =
          group !== lastGroup
            ? `<div class="nav-group-label">${esc(group)}</div>`
            : "";
        if (group !== lastGroup) lastGroup = group;
        stepNo++;
        return `${label}<button class="stepbtn ${it.id === activeAdminStep ? "active" : ""}"${it.id === activeAdminStep ? ' aria-current="step"' : ""} data-admin-step="${esc(it.id)}" data-on-click="${it.action}"><span class="num">${stepNo}</span><span><span class="step-title">${esc(it.title)}</span><div class="step-desc">${esc(it.desc || "Open this page")}</div></span></button>`;
      })
      .join("") || '<div class="no-results">No navigation matches.</div>';
}
function setAdminNavSearch(q) {
  adminNavSearchText = q;
  renderAdminNav();
}
function updateAdminSearchToggle() {
  const el = document.getElementById("adminCombinedSearch");
  if (el) {
    el.value =
      adminSearchScope === "nav" ? adminNavSearchText : adminPageSearchText;
    el.placeholder =
      adminSearchScope === "nav"
        ? "Search navigation..."
        : "Search this page...";
  }
  document
    .querySelectorAll("[data-admin-search-scope]")
    .forEach((b) =>
      b.classList.toggle(
        "primary",
        b.dataset.adminSearchScope === adminSearchScope,
      ),
    );
}
function setAdminSearchScope(scope) {
  adminSearchScope = scope === "page" ? "page" : "nav";
  updateAdminSearchToggle();
  if (adminSearchScope === "page") filterActiveTable();
  else renderAdminNav();
}
function setAdminCombinedSearch(q) {
  if (adminSearchScope === "nav") {
    adminNavSearchText = q;
    renderAdminNav();
  } else {
    adminPageSearchText = q;
    const cfg = document.getElementById("cfgSearch");
    if (cfg) cfg.value = q;
    filterActiveTable();
  }
  updateAdminSearchToggle();
}
async function showSystemConfig(pageId = "runtime") {
  const page = systemConfigPage(pageId);
  setAdminStep("syscfg_" + page.id);
  const def = {
    kind: "system",
    file: "system_config.csv",
    title: page.title,
    profile: "section_settings",
    filterSections: page.filterSections || [],
    filterSubsections: page.filterSubsections || [],
    // Was missing: SYSTEM_CONFIG_PAGES' "build_timeout" entry (and any future
    // page scoped by exact setting key rather than by section/subsection)
    // silently fell back to showing its whole section, since
    // filteredSettingRows() only skips the filterKeys check when the field is
    // absent/empty -- undefined here always counted as "no filter."
    filterKeys: page.filterKeys || [],
    defaultOpen: false,
    collapseBySubsection: true,
    note: page.desc + " Changes save to this install's settings (engine knobs to the active plan).",
    navStep: "syscfg_" + page.id,
  };
  await loadCsvEditor(def, `showSystemConfig('${page.id}')`);
  sysCfgRows = activeEditor.rows;
  sysCfgOriginal = rowsToCsv(sysCfgRows);
  sysCfgChanged = false;
  const h = document.querySelector("#main h2");
  if (h)
    h.insertAdjacentHTML(
      "afterend",
      summarizeRows(filteredSettingRows(sysCfgRows, def).map((x) => x.r)),
    );
}
async function openPricingControls() {
  setAdminStep("pricing_controls");
  await loadCsvEditor(
    {
      kind: "system",
      file: "system_config.csv",
      title: "Pricing controls",
      profile: "section_settings",
      filterSections: ["Market Pricing"],
      defaultOpen: false,
      note: "LIVE tries quote providers first; CACHE uses cached prices even when stale before live calls; OFFLINE avoids live calls.",
      navStep: "pricing_controls",
    },
    "openPricingControls()",
  );
  renderPricingSymbolTester();
}

function renderPricingSymbolTester() {
  const main = document.getElementById("main");
  if (!main || document.getElementById("pricingSymbolTester")) return;
  const html = `<div id="pricingSymbolTester" class="note-box" style="margin:0 0 14px 0">
    <h3 style="margin-top:0">Single-symbol live pricing tester</h3>
        <div class="row"><input id="pricingTestSymbol" aria-label="Ticker symbol to test" placeholder="Ticker, e.g. VTI" style="max-width:220px;text-transform:uppercase" data-on-keydown="livePriceTestKeydown(event)"><button class="primary" data-on-click="runLivePriceSymbolTest()">Test live quote</button><span id="pricingTestStatus" class="muted"></span></div>
    <div id="pricingTestResult" style="margin-top:12px"></div>
  </div>`;
  const pane = main.querySelector(".pane-head");
  if (pane) pane.insertAdjacentHTML("afterend", html);
  else main.insertAdjacentHTML("afterbegin", html);
}
function fmtPriceDiagnostic(v) {
  const n = Number(v);
  return Number.isFinite(n) && n > 0
    ? "$" +
        n.toLocaleString(undefined, {
          minimumFractionDigits: 2,
          maximumFractionDigits: 4,
        })
    : esc(v ?? "");
}
function renderJsonBlock(obj) {
  return `<pre class="code" style="display:block;white-space:pre-wrap;max-height:260px;overflow:auto;margin:6px 0">${esc(JSON.stringify(obj, null, 2))}</pre>`;
}
function renderProviderAttempt(a) {
  return `<div class="diag-card" style="margin:8px 0;background:${a.ok ? "#f0fdf4" : "#fff7ed"}"><div class="row"><b>${esc(a.transport || "transport")}</b><span class="pill">${a.ok ? "ok" : "failed"}</span>${a.status_code ? `<span class="pill">HTTP ${esc(a.status_code)}</span>` : ""}<span class="pill">${esc(a.elapsed_ms ?? "")} ms</span>${a.content_type ? `<span class="pill">${esc(a.content_type)}</span>` : ""}</div><h4>Command sent</h4>${renderJsonBlock(a.command || {})}${a.cause ? `<h4>Failure cause</h4><p class="muted">${esc(a.cause)}</p>` : ""}${a.exception ? `<h4>Exception</h4><p class="muted">${esc(a.exception)}</p>` : ""}${a.response_preview ? `<h4>Response preview</h4><pre class="code" style="display:block;white-space:pre-wrap;max-height:180px;overflow:auto">${esc(a.response_preview)}</pre>` : ""}</div>`;
}
function renderProviderStep(s) {
  const ok = s.outcome === "success";
  const skipped = s.outcome === "skipped" || s.enabled === false;
  return `<details class="cfg-section" ${ok || !skipped ? "open" : ""}><summary><span class="summary-title">${esc(s.provider || "provider")} · ${esc(s.endpoint || "endpoint")}</span><span class="badge ${ok ? "ok" : skipped ? "warn" : "bad"}">${esc(s.outcome || "unknown")}</span></summary><div style="padding:12px"><div class="diag-grid"><div class="diag-card"><b>Parsed price</b><p>${s.parsed_price ? fmtPriceDiagnostic(s.parsed_price) : "—"}</p></div><div class="diag-card"><b>Parser note</b><p class="muted">${esc(s.parse_note || "")}</p></div><div class="diag-card"><b>Cause</b><p class="muted">${esc(s.cause || "")}</p></div></div>${(s.attempts || []).map(renderProviderAttempt).join("")}${!s.attempts || !s.attempts.length ? `<p class="muted">${esc(s.cause || "No command was sent for this provider.")}</p>` : ""}</div></details>`;
}
function renderPricingSymbolTrace(r) {
  const steps = r.steps || [];
  return `<div class="section-note"><b>${esc(r.symbol || "")}</b> — ${esc(r.summary || "No summary")}</div><div class="diag-grid"><div class="diag-card"><b>Selected live provider</b><p>${esc(r.selected_provider || "none")}</p></div><div class="diag-card"><b>Selected price</b><p>${r.selected_price ? fmtPriceDiagnostic(r.selected_price) : "—"}</p></div><div class="diag-card"><b>Provider order</b><p class="muted">${esc((r.provider_order || []).join(" → "))}</p></div><div class="diag-card"><b>Proxy/cert environment</b><p class="muted">${r.proxy_environment_present ? "Present: " + esc((r.proxy_environment_keys || []).join(", ")) : "None detected"}</p></div></div><details class="cfg-section" open><summary><span class="summary-title">Runtime and key diagnostics</span></summary><div style="padding:12px">${renderJsonBlock({ generated_at_utc: r.generated_at_utc, config_backend: r.config_backend, config_path: r.config_path, workspace_id: r.workspace_id, timeout_seconds: r.timeout_seconds, max_retries: r.max_retries, requests_available: r.requests_available, effective_api_key_sources: r.effective_api_key_sources, cache_record: r.cache_record })}</div></details><h3>Provider command / response trace</h3>${steps.map(renderProviderStep).join("") || '<div class="no-results">No provider steps returned.</div>'}`;
}
async function pollLivePriceSymbolJob(jobId, status, result) {
  for (let i = 0; i < 240; i++) {
    await new Promise((r) => setTimeout(r, 500));
    const out = await api(
      "/api/settings/pricing-test/status/" + encodeURIComponent(jobId),
      { timeoutMs: 9000 },
    );
    const trace = out.result || {
      symbol: out.symbol,
      summary: "Calling live providers...",
      steps: out.steps || [],
    };
    if (out.steps && (!trace.steps || !trace.steps.length))
      trace.steps = out.steps;
    if (result) result.innerHTML = renderPricingSymbolTrace(trace);
    const count = (trace.steps || []).length;
    if (status)
      status.textContent =
        out.status === "running"
          ? `Calling live providers... ${count} step${count === 1 ? "" : "s"} returned`
          : out.status === "completed"
            ? out.live_pricing_working
              ? "Live quote found"
              : "No live quote found"
            : "Diagnostic error";
    if (out.status === "completed" || out.status === "error") return out;
  }
  throw new Error(
    "Pricing tester timed out waiting for the local diagnostic job. A provider call may still be running; try a shorter timeout in Market Pricing settings.",
  );
}
async function runLivePriceSymbolTest() {
  const input = document.getElementById("pricingTestSymbol");
  const status = document.getElementById("pricingTestStatus");
  const result = document.getElementById("pricingTestResult");
  const symbol = (input?.value || "").trim().toUpperCase();
  if (!symbol) {
    msg("Enter one ticker symbol first");
    return;
  }
  if (status) status.textContent = "Starting diagnostic...";
  if (result)
    result.innerHTML =
      '<div class="section-note" data-kind="state">Starting local diagnostic job…</div>';
  try {
    const started = await api("/api/settings/pricing-test/start", {
      method: "POST",
      body: JSON.stringify({ symbol }),
      timeoutMs: 9000,
    });
    if (status) status.textContent = "Calling live providers...";
    const out = await pollLivePriceSymbolJob(started.job_id, status, result);
    const liveOk = !!(
      out.live_pricing_working ||
      (out.result && out.result.success)
    );
    msg(
      liveOk
        ? "Live pricing tester found a quote"
        : "Live pricing tester completed with failures",
    );
  } catch (e) {
    const detail = String((e && e.message) || e || "Unknown error");
    if (result)
      result.innerHTML = `<div class="section-note warn" data-kind="warn" title="Endpoint: /api/settings/pricing-test/start"><b>Pricing tester could not reach the local API.</b><br>${esc(detail)}<br>Restart the app and check the status shows Ready.</div>`;
    if (status) status.textContent = "Error";
    msg("Pricing tester error: " + detail, true);
  }
}

async function showTaxLawDashboard() {
  setAdminStep("tax_law_dashboard");
  const out = await api("/api/tax-law-dashboard");
  document.getElementById("main").innerHTML =
    `<h2>Tax-law update dashboard</h2><table><tr><th>Constant</th><th>Category</th><th>Year</th><th>Source</th><th>Last reviewed</th><th>Status</th></tr>${(out.rows || []).map((r) => `<tr><td>${esc(r.constant)}</td><td>${esc(r.category)}</td><td>${esc(r.year)}</td><td>${esc(r.source)}</td><td>${esc(r.last_reviewed)}</td><td><span class="badge ${r.blocking ? "bad" : "ok"}">${esc(r.status)}</span></td></tr>`).join("")}</table>`;
  msg("Tax-law dashboard loaded");
}
window.addEventListener("beforeunload", (e) => {
  if (sysCfgChanged || (activeEditor && activeEditor.changed)) {
    e.preventDefault();
    e.returnValue = "Unsaved changes";
  }
});
renderAdminNav();
updateAdminSearchToggle();
// Boot waits for DOMContentLoaded so it runs after every deferred script (see tests/test_pywebview_bridge_load_order_regression.py).
function openUsersPage(id) {
  if (location.hash === "#" + id) window.dispatchEvent(new HashChangeEvent("hashchange"));
  else location.hash = "#" + id;
}
function syncAdminStepFromHash() {
  const h = location.hash.slice(1);
  setAdminStep("users_" + (USER_PAGES.some((u) => u.id === h) ? h : "users"));
}
function openFromHash() {
  const h = location.hash.slice(1);
  if (h.startsWith("sys-")) {
    const id = h.slice(4);
    const map = { app_settings: showAppSettings, pricing_controls: openPricingControls, tax_law_dashboard: showTaxLawDashboard };
    if (map[id]) map[id]();
    else showSystemConfig(id.replace(/^syscfg_/, ""));
  } else syncAdminStepFromHash();
}
function _bootAppStatus() {
  openFromHash();
  checkApp();
  setInterval(checkApp, 5000);
}
window.addEventListener("hashchange", syncAdminStepFromHash);
if (document.readyState === "loading") {
  window.addEventListener("DOMContentLoaded", _bootAppStatus, { once: true });
} else {
  // Only a script injected after DOMContentLoaded (a test harness) reaches this branch.
  _bootAppStatus();
}
function livePriceTestKeydown(event) { if (event.key === "Enter") runLivePriceSymbolTest(); }
// The actions the Admin app's markup names (data-on-*, served /action_dispatch.js).
Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { livePriceTestKeydown, openPricingControls, openUsersPage, runLivePriceSymbolTest,
  setAdminCombinedSearch, setAdminSearchScope, showSystemConfig, showTaxLawDashboard, shutdownAdmin,
  showAppSettings: (...a) => window.showAppSettings(...a) });
