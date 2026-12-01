// The planner (not the Admin app) owns the plan's advanced pages: economic and tax assumptions, Roth
// conversion and optional functions are steps in its nav and render a page. Was a source grep in
// tests/test_ui_responsibility_split.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

test("the plan's advanced pages are planner nav steps", () => {
  const sb = loadDashboardSandbox();
  const ids = JSON.parse(vm.runInContext("JSON.stringify(STEPS.map((s) => s.id))", sb));
  for (const id of ["economic_tax_assumptions", "roth_conversion", "optional_functions"]) assert.ok(ids.includes(id), id);
});
