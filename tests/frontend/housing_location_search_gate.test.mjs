// #330: the location-search switch hides the Optimize screen's "Next Housing Move" section through the shared
// section gate, and names no nav step (so it hides nothing else). Read from the real STRATEGY_SECTION_REGISTRY and
// STEPS in the dashboard sandbox; replaces the source greps in tests/test_housing_location_search_catalog_regression.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const read = (expr) => JSON.parse(vm.runInContext(`JSON.stringify(${expr})`, sb));  // top-level consts
const KEY = "housing_location_search";

test("the Next Housing Move section, and only it, is gated on the location-search module", () => {
  const gated = read("STRATEGY_SECTION_REGISTRY").filter((s) => s.gate === KEY);
  assert.deepEqual(gated.map((s) => [s.stepId, s.key, s.title]), [["strategy_optimize", "housing", "Next Housing Move"]]);
});

test("the switch names a section, not a nav step", () => {
  assert.equal(read("STEPS.map((s) => s.id)").includes(KEY), false);
});
