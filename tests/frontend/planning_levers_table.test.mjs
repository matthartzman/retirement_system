// Strategy Levers table. Replaces the frontend half of tests/test_planning_levers_layout_functional.py,
// which grepped the JS. The real functions run in the vm sandbox: each lever names the page its real value
// lives on and jumps there, the table has Source and Test amount columns, and the retired quick-nav hub
// (which duplicated the Strategy nav) is gone.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
// Every baseline figure the lever arithmetic reads is 1: the test is about the table, not the estimates.
sb.planningLeverBase = () => new Proxy({}, { get: () => 1 });
sb.planningLeversBaselineReady = () => true;

test("each lever names its source page and step", () => {
  const rows = Array.from(sb.planningLeverRows());
  const byKey = Object.fromEntries(rows.map((r) => [r.key, r]));
  assert.equal(byKey.spendingCut.source, "Spending Categories");
  assert.equal(byKey.spendingCut.sourceStep, "spending_core");
  assert.equal(byKey.retireLaterYears.source, "Retirement Timing");
  assert.equal(byKey.retireLaterYears.sourceStep, "household_people");
});

test("the table has Source and Test amount columns, with a jump button per source", () => {
  const html = sb.renderPlanningLevers();
  assert.match(html, /<th>Source<\/th><th>Test amount<\/th>/);
  assert.match(html, /<button class="btn tiny source-jump" type="button" data-step-id="spending_core" title="Open Spending Categories">Spending Categories<\/button>/);
  assert.match(html, /class="compact-input lever-test-input"/);
});

test("there is no in-page launcher for pages the Strategy nav already has", () => {
  const html = sb.renderPlanningLevers();
  assert.doesNotMatch(html, /data-step-id="ltc_stress"/);
});
