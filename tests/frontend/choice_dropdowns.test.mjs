// Choice dropdowns (was the frontend half of tests/test_choice_dropdowns.py, a source-text test; W4-04): the
// planner renders a choice field from the server's choice_options (value and label), and the shared settings
// editor offers the tax brackets, the IRMAA tiers and the schema's input types. Real code in vm sandboxes.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

test("the planner renders a choice field from the server's choice_options, value and label", () => {
  const sb = loadDashboardSandbox();
  const row = {
    row_index: 9, section: "Withdrawal Policy", subsection: "Roth Conversion", label: "roth_irmaa_target_tier", value: "TIER_2",
    units: "choice", editable: true, schema: { type: "choice" },
    choice_options: [{ value: "TIER_1", label: "Tier 1 (lowest)" }, { value: "TIER_2", label: "Tier 2" }],
  };
  sb.__row = row;
  vm.runInContext("rows.length = 0; rows.push(__row); dirty.clear();", sb);
  const opts = sb.choiceOptions(row);
  assert.deepEqual(opts.map((o) => [sb.choiceValue(o), sb.choiceLabel(o)]), [["TIER_1", "Tier 1 (lowest)"], ["TIER_2", "Tier 2"]]);
  const html = sb.fieldHtml(row);
  assert.match(html, /<select[^>]*data-row="9"/);
  assert.match(html, /<option value="TIER_1"[^>]*>Tier 1 \(lowest\)<\/option>/);
  assert.match(html, /<option value="TIER_2"[^>]*selected[^>]*>Tier 2<\/option>/);
});

test("the settings editor offers the tax brackets, the IRMAA tiers and the schema's input types", () => {
  const file = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js", "settings_renderer.js");
  const sandbox = { window: {}, document: { getElementById: () => null, querySelectorAll: () => [], addEventListener() {} }, console };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(file, "utf8"), sandbox);
  const run = (c) => JSON.parse(vm.runInContext(`JSON.stringify(${c})`, sandbox));
  const row = (label) => JSON.stringify(["Withdrawal Policy", "Roth Conversion", label, "", "choice", ""]);
  const brackets = run(`choicesFor(${row("roth_target_bracket_rate")})`);
  assert.deepEqual([brackets[0], brackets[1], brackets.at(-1)], ["10.00%", "12.00%", "37.00%"]);
  assert.match(run(`choiceDisplay("roth_irmaa_target_tier", "TIER_1")`), /^Tier 1 /);
  const types = run(`gridChoicesFor("schema", "type", [], [])`);
  assert.deepEqual(types.slice(0, 3), ["text", "choice", "boolean"]);
  assert.deepEqual(run(`gridChoicesFor("state_tax", "type", [], [])`), ["flat", "bracket"]);
});

// Was the frontend half of tests/test_state_input_dropdown_functional.py (a source grep).
test("state fields render as a 51-entry pull-down (50 states plus DC), even when typed as text", () => {
  const sb = loadDashboardSandbox();
  const render = (label, value) => {
    const row = { row_index: 21, section: "Household", subsection: "", label, value, units: "text", editable: true, schema: { type: "text" } };
    sb.__row = row;
    vm.runInContext("rows.length = 0; rows.push(__row); dirty.clear();", sb);
    return sb.fieldHtml(row);
  };
  const names = render("residence_state", "Colorado");
  assert.match(names, /<select[^>]*data-row="21"/);
  assert.equal((names.match(/<option value="[^"]+"/g) || []).length, 51);
  assert.match(names, /<option value="District of Columbia"/);
  assert.match(names, /<option value="Colorado"[^>]*selected/);
  const abbrs = render("target_state", "DC");
  assert.match(abbrs, /<option value="DC"[^>]*selected[^>]*>District of Columbia \(DC\)<\/option>/);
});
