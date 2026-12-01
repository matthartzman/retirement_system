// Help panel sections (was tests/test_educational_helper_copy_functional.py, a source-text test; W4-04): page help
// and field help in the planner, and setting help in the shared settings editor, explain in the same educational
// sections, never the retired Purpose / What it impacts / Questions headings. Real renderers in vm sandboxes.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const heads = (html) => [...String(html).matchAll(/<h3>([^<]+)<\/h3>/g)].map((m) => m[1]);
const RETIRED = /<h3>(Purpose|What it impacts|Questions to ask before changing|Common mistakes)<\/h3>/;

test("planner page help: what the page is for, how values work together, how to choose", () => {
  const sb = loadDashboardSandbox();
  const html = sb.pageHelp("Household", "Who is in the plan.", "Ages drive timing.", "Enter each person.", "Changes the horizon.");
  assert.deepEqual(heads(html).slice(0, 3), ["What this page is for", "How the values work together", "How to choose values"]);
  assert.doesNotMatch(html, RETIRED);
});

test("planner field help: what the value means, its options, how it relates, its likely impact", () => {
  const sb = loadDashboardSandbox();
  const panel = { innerHTML: "", classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, style: {} };
  sb.document.getElementById = (id) => (id === "helpPanel" ? panel : { classList: panel.classList, style: {}, setAttribute() {}, textContent: "" });
  sb.__row = { row_index: 5, section: "Household", subsection: "", label: "retirement_age", value: "65", units: "", editable: true, schema: { type: "text" } };
  vm.runInContext("rows.length = 0; rows.push(__row); ensureHelpPanelVisible = () => {};", sb);
  sb.showFieldHelp(5);
  const h = heads(panel.innerHTML);
  for (const s of ["What this value means", "Value options and how to choose", "How it relates to this page", "Likely impact of changing it"]) assert.ok(h.includes(s), s);
  assert.doesNotMatch(panel.innerHTML, RETIRED);
});

test("settings editor help: the same sections, and pricing_mode explains each option", () => {
  const file = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js", "settings_renderer.js");
  const box = { innerHTML: "" };
  const sandbox = { document: { getElementById: (id) => (id === "adminHelp" || id === "helpPanel" ? box : null), querySelectorAll: () => [], addEventListener() {} }, console };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(file, "utf8"), sandbox);
  const btn = { dataset: { helpKey: "pricing_mode", helpTitle: "Pricing mode", helpUnits: "choice", helpLocation: "Market Pricing" }, value: "LIVE", closest: () => null };
  sandbox.showSettingHelp(null, btn);
  const h = heads(box.innerHTML);
  for (const s of ["What this value means", "Value options and how to choose", "How it relates to this page"]) assert.ok(h.includes(s), s);
  assert.doesNotMatch(box.innerHTML, RETIRED);
  assert.match(vm.runInContext(`adminValueOptionsHelp("pricing_mode", "choice", "LIVE", null)`, sandbox), /<b>LIVE<\/b>: request fresh provider quotes/);
});
