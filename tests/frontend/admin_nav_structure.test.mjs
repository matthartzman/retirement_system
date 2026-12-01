// Admin app navigation and the shared settings editor, run against the real admin.js and
// settings_renderer.js (replaces the source greps in tests/test_admin_nav_structure_functional.py).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const FRONTEND = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend");
const ADMIN = path.join(FRONTEND, "..", "admin_app", "frontend");
const src = [path.join(FRONTEND, "js", "settings_renderer.js"), path.join(ADMIN, "admin.js")].map((f) => fs.readFileSync(f, "utf8")).join("\n");
const indexHtml = fs.readFileSync(path.join(ADMIN, "index.html"), "utf8");

function load() {
  const noop = () => {};
  const el = () => ({ style: {}, dataset: {}, innerHTML: "", classList: { add: noop, remove: noop, toggle: noop, contains: () => false }, setAttribute: noop, hasAttribute: () => false, addEventListener: noop, querySelectorAll: () => [], querySelector: () => null });
  const steps = el();
  const sandbox = {
    document: { getElementById: (id) => (id === "adminSteps" ? steps : null), querySelector: () => null, querySelectorAll: () => [], addEventListener: noop, createElement: el, body: el() },
    localStorage: { getItem: () => null, setItem: noop }, fetch: () => Promise.reject(new Error("no")),
    setTimeout: noop, setInterval: noop, console,
  };
  sandbox.addEventListener = noop;
  sandbox.location = { hash: "" };
  sandbox.history = { replaceState: noop };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(src, sandbox);
  const run = (c) => JSON.parse(vm.runInContext(`JSON.stringify(${c})`, sandbox) ?? "null");
  return { sandbox, steps, run, exec: (c) => vm.runInContext(c, sandbox), el };
}

function navGroups(run) {
  const groups = {};
  for (const [g, t] of run("adminNavItems().map((i) => [i.group, i.title])")) (groups[g] ||= []).push(t);
  return groups;
}

test("the nav has four groups with each page in its place, and no engine pages", () => {
  const { run } = load();
  const groups = navGroups(run);
  assert.deepEqual(Object.keys(groups), ["Users & access", "System", "Market data", "Governance"]);
  const ids = run("adminNavItems().map((i) => i.id)");
  assert.equal(ids.length, new Set(ids).size, "duplicate nav ids");
  const titles = Object.values(groups).flat();
  assert.equal(titles.length, new Set(titles).size, "duplicate nav titles");
  assert.deepEqual(groups["Users & access"], ["Users", "Activity", "Admin audit"]);
  for (const t of ["App settings", "Runtime & files", "Dashboard & security", "Build timeout"]) assert.ok(groups.System.includes(t), t);
  for (const t of ["Pricing controls", "Refresh & drift"]) assert.ok(groups["Market data"].includes(t), t);
  assert.deepEqual(groups.Governance, ["Tax-law update dashboard"]);
  for (const t of ["Capital market assumptions", "Asset correlations", "Tax modeling", "Global rebalancing controls", "Annuity calibration", "Pricing & market data", "All settings"]) {
    assert.ok(!titles.some((x) => x.includes(t)), t);
  }
  assert.ok(!titles.some((t) => t.includes("Plan Chat")));
});

test("system configuration pages are nav steps under the syscfg_ prefix", () => {
  const { run } = load();
  const pageIds = run("SYSTEM_CONFIG_PAGES.map((p) => p.id)");
  const navIds = run("adminNavItems().map((i) => i.id)");
  for (const id of pageIds) assert.ok(navIds.includes("syscfg_" + id), id);
});

test("the left nav renders non-clickable group labels and step buttons, with no section titles", () => {
  const { exec, steps } = load();
  exec("renderAdminNav()");
  const labels = [...steps.innerHTML.matchAll(/<div class="nav-group-label">([^<]+)<\/div>/g)].map((m) => m[1]);
  assert.deepEqual(labels, ["Users &amp; access", "System", "Market data", "Governance"]);
  assert.match(steps.innerHTML, /<button class="stepbtn[^"]*"[^>]*data-admin-step="users_users"/);
  assert.doesNotMatch(steps.innerHTML, /nav-section-title/);
});

test("the page has the step-nav shell and the retired area editors are gone", () => {
  const { sandbox } = load();
  assert.match(indexHtml, /<input id="adminCombinedSearch"[^>]*placeholder="Search navigation/);
  assert.match(indexHtml, /<div class="steps" id="adminSteps">/);
  assert.equal(typeof sandbox.openPricingControls, "function");
  assert.equal(typeof sandbox.openAreaFile, "undefined"); // WP9.4
  assert.equal(typeof sandbox.openSecurityMaster, "undefined");
});

test("every data-on-* handler names a function the page defines", () => {
  const { sandbox } = load();
  const allowed = new Set(["location", "document", "querySelectorAll", "forEach", "Math", "JSON", "encodeURIComponent", "esc"]);
  const missing = [];
  for (const [, call] of (src + indexHtml).matchAll(/data-on-[a-z]+="([^"]+)"/g)) {
    if (call === "${it.action}") continue;
    for (const [, name] of call.matchAll(/\b([A-Za-z_$][\w$]*)\s*\(/g)) {
      if (vm.runInContext(`typeof ${name}`, sandbox) !== "function" && !allowed.has(name)) missing.push(`${call} -> ${name}`);
    }
  }
  assert.deepEqual(missing, []);
});

const ROWS = [
  ["section", "subsection", "label", "value", "units", "notes"],
  ["Runtime", "Files", "output_dir", "out", "", "Where outputs go"],
  ["Runtime", "Files", "keep_days", "30", "days", ""],
  ["Runtime", "Logs", "log_level", "INFO", "", ""],
];

test("settings group by subsection, closed by default, with the help note on each heading", () => {
  const { run } = load();
  const html = run(`buildSectionSettings(${JSON.stringify(ROWS)}, { collapseBySubsection: true })`);
  const sections = [...html.matchAll(/<details class="cfg-section"[^>]*>/g)].map((m) => m[0]);
  assert.equal(sections.length, 2, "one heading per subsection");
  for (const s of sections) {
    assert.doesNotMatch(s, /\sopen\b/, "headings start closed");
    assert.match(s, /data-help-note=/);
  }
  assert.doesNotMatch(html, /<span class="hint">/);
});

test("a view with one heading renders it as a plain section, not a disclosure", () => {
  const { run } = load();
  const one = ROWS.slice(0, 3);
  const html = run(`buildSectionSettings(${JSON.stringify(one)}, { collapseBySubsection: true })`);
  assert.match(html, /<div class="cfg-section single-section"/);
  assert.doesNotMatch(html, /<details/);
});

test("more than 8 headings split into extra left-nav pages of 8", () => {
  const { sandbox, run, exec, el } = load();
  const details = Array.from({ length: 20 }, el);
  sandbox.editorDetails = () => details;
  sandbox.renderAdminNav = () => {};
  exec('lastAdminNavItems = [{ id: "syscfg_runtime", group: "System", title: "Runtime & files" }]; activeAdminStep = "syscfg_runtime";');
  exec("applyEditorHeadingPage(1, false)");
  const pages = run("editorHeadingNavPages");
  assert.equal(pages.length, 3);
  assert.deepEqual(pages.map((p) => p.action), ["showEditorHeadingPage(0)", "showEditorHeadingPage(1)", "showEditorHeadingPage(2)"]);
  assert.equal(pages[1].title, "Runtime & files · headings 9-16");
  assert.equal(pages[0].desc, "Additional collapsible heading page in the left navigation");
  assert.deepEqual(details.map((d) => d.style.display !== "none").map((v, i) => (v ? i : -1)).filter((i) => i >= 0), [8, 9, 10, 11, 12, 13, 14, 15]);

  details.length = 8;
  exec("applyEditorHeadingPage(0, false)");
  assert.deepEqual(run("editorHeadingNavPages"), [], "8 or fewer headings need no extra pages");
});

test("field labels keep financial acronyms upper case", () => {
  const { run } = load();
  for (const acronym of ["LTCG", "STCG", "PDIA", "ETF", "NIIT", "IRA", "RMD", "HSA", "CMA"]) {
    const label = run(`titleCaseLabel(${JSON.stringify(acronym.toLowerCase() + "_limit")})`);
    assert.match(label, new RegExp(`\\b${acronym}\\b`), `${acronym}: ${label}`);
  }
});

// Was tests/test_admin_all_compact_functional.py (source text; W4-04): every settings page edits this install's
// system_config.csv in the compact editor, never a client plan file or a retired reference file.
test("every system configuration page opens the compact system_config.csv editor, never a plan file", async () => {
  const { exec, run } = load();
  exec("globalThis.__defs = []; loadCsvEditor = async (def) => { __defs.push(def); activeEditor = { rows: [] }; };");
  for (const id of run("SYSTEM_CONFIG_PAGES.map((p) => p.id)")) await exec(`showSystemConfig(${JSON.stringify(id)})`);
  const defs = run("__defs.map((d) => [d.kind, d.file, d.profile, d.navStep])");
  assert.ok(defs.length >= 4);
  for (const [kind, file, profile, navStep] of defs) {
    assert.deepEqual([kind, file, profile], ["system", "system_config.csv", "section_settings"]);
    assert.match(navStep, /^syscfg_/);
  }
});

// Was tests/test_admin_system_config_compact_functional.py's source greps (W4-04): each row of the compact editor
// has a help button and an impact note, and the pricing, optimizer and startup settings explain their choices.
test("each compact-editor row has a help button, and key settings explain their options", () => {
  const { run } = load();
  const html = run(`buildConfigTable(${JSON.stringify(ROWS)})`);
  const rows = ROWS.length - 1;
  assert.equal([...html.matchAll(/<button type="button" class="setting-help-btn"[^>]*data-on-click="showSettingHelpFromControl\(this\)">\?<\/button>/g)].length, rows);
  const note = (section, label) => run(`impactNote(${JSON.stringify([section, "x", label, "", "", ""])})`);
  assert.match(note("Market Pricing", "pricing_mode"), /LIVE tries quote providers first; CACHE uses cached prices/);
  assert.match(note("Rebalancing", "trade_optimizer_mode"), /GLOBAL_TAX_AWARE solves household-level drift\/tax\/location tradeoffs/);
  assert.match(note("Runtime", "port"), /Startup-only settings may require an app restart\./);
});

// Was the admin half of tests/test_helper_value_definitions_not_boilerplate_functional.py (source text; W4-04): a
// setting without its own note gets a definition that says what it controls, not "label = value" boilerplate.
test("a setting without a note gets a meaningful default definition; its own note wins", () => {
  const { run } = load();
  assert.match(run(`adminDefaultMeaning("pricing_mode", "", "", "Market Pricing")`), /^Controls how market values are obtained or reused for holdings in Market Pricing\./);
  assert.match(run(`adminDefaultMeaning("export_folder", "", "", "")`), /^Identifies a local file or adapter location/);
  assert.equal(run(`adminDefaultMeaning("pricing_mode", "Own note.", "", "")`), "Own note.");
  for (const key of ["pricing_mode", "export_folder", "roth_cap", "some_setting"]) {
    assert.doesNotMatch(run(`adminDefaultMeaning(${JSON.stringify(key)}, "", "", "")`), /Defines the value the next build| is the /);
  }
});

// Was tests/test_admin_user_ui_model_functional.py (source text; W4-04): each Admin page gets the planner's guided
// help panel, with the four headings, from ADMIN_HELP or from the nav item when a page has no entry.
test("every Admin page's help panel has the four guided headings", () => {
  const { run } = load();
  const heads = (html) => [...html.matchAll(/<h3>([^<]+)<\/h3>/g)].map((m) => m[1]);
  const html = run(`adminHelpMarkup(ADMIN_HELP[Object.keys(ADMIN_HELP)[0]])`);
  assert.match(html, /^<div class="help-title">[^<]+<\/div><div class="help-body">/);
  assert.deepEqual(heads(html), ["What this page controls", "How the settings work together", "How to choose values", "Likely planning or system impact"]);
  const bare = run(`adminHelpMarkup({})`);
  assert.match(bare, /<div class="help-title">Guided step<\/div>/);
  assert.equal(heads(bare).length, 4);
});

// Was a source grep in tests/test_ui_responsibility_split.py ("function setAdminNavSearch" exists).
test("the Admin navigation search narrows the left nav, always keeping the open page", () => {
  const { sandbox, steps, run } = load();
  const titles = run("adminNavItems().map((i) => i.title)");
  const target = titles.find((t) => /tax/i.test(t)) || titles[0];
  sandbox.setAdminNavSearch(target);
  assert.ok(steps.innerHTML.includes(target), target);
  assert.ok((steps.innerHTML.match(/class="stepbtn/g) || []).length < titles.length);
  sandbox.setAdminNavSearch("zzzz no such page");
  assert.equal((steps.innerHTML.match(/class="stepbtn/g) || []).length, 1);
  assert.match(steps.innerHTML, /aria-current="step"/);
});

// Was a source grep in tests/test_ui_tax_ss_cleanup.py: one search box, switched between the nav and the page.
test("the Admin search box switches between navigation and page search", () => {
  const { sandbox, steps } = load();
  const box = { value: "", placeholder: "" };
  sandbox.document.getElementById = (id) => (id === "adminCombinedSearch" ? box : id === "adminSteps" ? steps : null);
  sandbox.filterActiveTable = () => {};
  sandbox.setAdminSearchScope("page");
  assert.equal(box.placeholder, "Search this page...");
  sandbox.setAdminSearchScope("nav");
  assert.equal(box.placeholder, "Search navigation...");
});

// Was a source grep in tests/test_pricing_ui_release.py: the Pricing page explains that cost basis is only a fallback.
test("the Pricing help says cost basis is used only when no saved price exists", () => {
  const { run } = load();
  const html = run("adminHelpMarkup(ADMIN_HELP.pricing)");
  assert.match(html, /<div class="help-title">Pricing \/ market data<\/div>/);
  assert.match(html, /Cost basis is now only a fallback when no cached quote exists/);
  assert.doesNotMatch(html, /Keyboard behavior|Input model/);
});
