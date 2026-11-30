// The Workbook Formatting Settings page is a first-class nav step (item 192) that opens without a plan and has
// its renderer and column-alignment setter. Replaces the source greps in
// tests/test_workbook_format_config_regression.py::test_routes_and_ui_wired.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

test("Workbook Formatting is a nav step that opens without a plan", () => {
  const ids = JSON.parse(vm.runInContext("JSON.stringify(STEPS.map((s) => s.id))", sb));  // STEPS is a top-level const
  assert.ok(ids.includes("workbook_formatting"));
  assert.ok(Array.from(sb.planIndependentSteps()).includes("workbook_formatting"));
});

test("the page has its renderer and its column-alignment setter", () => {
  assert.equal(typeof sb.renderWorkbookFormatting, "function");
  assert.equal(typeof sb.setWorkbookColAlign, "function");
});
