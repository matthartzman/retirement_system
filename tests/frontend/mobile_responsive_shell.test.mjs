// The phone shell: nav drawer and help sheet toggles, the mobile progress bar, and the data-label
// cells the card-layout tables need. Runs the real dashboard modules (replaces the source greps in
// tests/test_mobile_responsive_shell_functional.py; the CSS rules stay there).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const INDEX = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "index.html"), "utf8");

function shell() {
  const sb = loadDashboardSandbox();
  const classes = new Set();
  const els = {};
  const element = (id) => (els[id] ||= { id, style: {}, attrs: {}, textContent: "", innerHTML: "", setAttribute(k, v) { this.attrs[k] = v; }, getAttribute(k) { return this.attrs[k]; }, contains: () => false });
  const stored = {};
  sb.document.body = { classList: { add: (c) => classes.add(c), remove: (c) => classes.delete(c), contains: (c) => classes.has(c), toggle: (c) => (classes.has(c) ? (classes.delete(c), false) : (classes.add(c), true)) } };
  sb.document.getElementById = element;
  sb.document.querySelector = (sel) => (sel === "#helpPane .help-toggle" ? element("helpToggle") : null);
  sb.window.localStorage = { setItem: (k, v) => (stored[k] = v), getItem: (k) => stored[k] ?? null };
  return { sb, classes, els, stored };
}

test("the nav drawer opens and closes, and the toggle reports its state", () => {
  const { sb, classes, els } = shell();
  sb.toggleNavDrawer();
  assert.ok(classes.has("nav-open"));
  assert.equal(els.navToggleBtn.attrs["aria-expanded"], "true");
  sb.toggleNavDrawer();
  assert.ok(!classes.has("nav-open"));
  assert.equal(els.navToggleBtn.attrs["aria-expanded"], "false");
  sb.openNavDrawer();
  sb.closeNavDrawer();
  assert.ok(!classes.has("nav-open"));
});

test("the help sheet toggles open, remembers it, and reports its state", () => {
  const { sb, classes, els, stored } = shell();
  sb.toggleHelpSheet();
  assert.ok(classes.has("help-open"));
  assert.equal(stored.retirementHelpOpen, "1");
  assert.equal(els.helpToggle.attrs["aria-expanded"], "true");
  sb.toggleHelpSheet();
  assert.ok(!classes.has("help-open"));
  assert.equal(stored.retirementHelpOpen, "0");
});

test("index.html has the shell elements, wired to those functions", () => {
  const { sb } = shell();
  for (const id of ["navToggleBtn", "navBackdrop", "sideNav", "navCloseBtn", "mobileProgress", "mobileProgressBar", "helpPane"]) {
    assert.match(INDEX, new RegExp(`id="${id}"`), id);
  }
  for (const fn of ["toggleNavDrawer", "closeNavDrawer", "toggleHelpSheet"]) {
    assert.match(INDEX, new RegExp(`data-on-click="${fn}\\(\\)"`), fn);
    assert.equal(typeof sb[fn], "function", fn);
  }
});

test("the mobile progress bar shows the same percent as the sidebar bar", () => {
  const { sb, els } = shell();
  sb.watchNavGroupToggles = () => {};
  sb.overallStats = () => ({ done: 1, total: 4, missing: [] });
  try {
    sb.renderSteps();
  } catch (_e) {
    // The rest of the nav render needs more DOM than this stub; both bars are set before it.
  }
  assert.equal(els.progressBar.style.width, "25%");
  assert.equal(els.mobileProgressBar.style.width, "25%");
});

function bodyCells(html) {
  const table = html.slice(html.indexOf('<table class="lot-table">')); // the editable table, not the summary tree above it
  const body = table.slice(table.indexOf("<tbody>"));
  return [...body.matchAll(/<td\b[^>]*>/g)].map((m) => m[0]).filter((td) => !/colspan=/.test(td));
}

test("cash and liability table cells carry a data-label for the phone card layout", () => {
  const { sb } = shell();
  sb.window.currentHoldingAccount = "ALL";
  sb.ensureHoldingRows = () => ({ data: [{ account: "Brokerage", symbol: "CASH", shares: "100" }, { account: "Brokerage", symbol: "VTI", shares: "1" }] });
  sb.ensureLiabilityRows = () => ({ data: [{ type: "auto", label: "Car", balance: "1000" }] });
  const cash = bodyCells(sb.renderHoldingsPositions());
  assert.ok(cash.length >= 3);
  for (const td of cash) assert.match(td, /data-label="[^"]+"/, td);
  assert.ok(cash.some((td) => td.includes('data-label="Cash balance"')));
  const liabilities = bodyCells(sb.renderLiabilitiesTable());
  assert.ok(liabilities.length >= 9);
  for (const td of liabilities) assert.match(td, /data-label="[^"]+"/, td);
  assert.ok(liabilities.some((td) => td.includes('data-label="Actions"')));
});
