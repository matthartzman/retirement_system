// The housing-engine chain (design 2026-12-17): "Then refine the timing" on
// the Next Housing Move panel hands the location search's pick to the "When to
// move" sweep (Housing Comparison). Off, or with Housing Comparison off, the
// panel, the request and the results are exactly what they were.
import { test, describe, afterEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sandbox = loadDashboardSandbox();
const realOptional = sandbox.optionalFunctionEnabled;
const realGet = sandbox.document.getElementById;
const comparisonOn = (on) => {
  sandbox.optionalFunctionEnabled = (k) => on && k === "housing_trajectory_comparison";
};
const helpText = (key) =>
  vm.runInContext(`JSON.stringify(HOUSING_OPT_FIELD_HELP[${JSON.stringify(key)}] || null)`, sandbox);

afterEach(() => {
  sandbox.optionalFunctionEnabled = realOptional;
  sandbox.document.getElementById = realGet;
});

function stubForm(chainChecked) {
  sandbox.document.getElementById = (id) =>
    id === "housingOptChainScheduleSearch"
      ? { checked: chainChecked, value: "" }
      : { value: "", checked: false };
}

describe("the box is drawn only while Housing Comparison is on", () => {
  test("off: no box, no mention", () => {
    comparisonOn(false);
    const html = sandbox.renderHousingOptimizePanelHtml();
    assert.ok(!html.includes("housingOptChainScheduleSearch"));
    assert.ok(!/refine the timing/i.test(html));
  });

  test("on: the box is there, off by default, and has its help", () => {
    comparisonOn(true);
    const html = sandbox.renderHousingOptimizePanelHtml();
    assert.match(html, /<input type="checkbox" id="housingOptChainScheduleSearch">/);
    assert.match(helpText("housingOptChainScheduleSearch"), /When to move/);
  });
});

describe("the request", () => {
  test("carries no chain key unless the box is ticked", () => {
    comparisonOn(true);
    stubForm(false);
    assert.ok(!("chain_schedule_search" in sandbox.buildHousingOptRequest()));
  });

  test("carries the flag when the box is ticked", () => {
    comparisonOn(true);
    stubForm(true);
    assert.equal(sandbox.buildHousingOptRequest().chain_schedule_search, true);
  });

  test("never carries the flag while Housing Comparison is off, even if a saved box was ticked", () => {
    comparisonOn(false);
    stubForm(true);
    assert.ok(!("chain_schedule_search" in sandbox.buildHousingOptRequest()));
  });
});

const CANDIDATE = {
  rank: 1,
  original_home: { disposition: "sell", sale_year: 2027 },
  moves: [{ index: 1, acquisition_year: 2028, action: "rent", mode: "sequential", location: { zip_code: "78701", state: "Texas" }, financing: { monthly_rent: 2500 } }],
  net_worth: 1, lifetime_cost: 1, objective_value: 1, notes: [],
};
const traj = (sale, typ, year) => ({
  sale_year: sale, sale_label: String(sale),
  step1: { type: typ, year, label: `${typ === "rent" ? "Rent" : "Purchase"} / ${year}` }, step2: null,
  label: `Sale: ${sale} · Move 1: ${typ === "rent" ? "Rent" : "Purchase"} / ${year}`,
});

describe("the results", () => {
  test("a run without the chain renders no timing block", () => {
    const html = sandbox.renderHousingOptimizeResultsHtml({ objective: "net_worth", candidates: [CANDIDATE] });
    assert.ok(!html.includes("Refined timing"));
  });

  test("a changed timing names both picks, the change and the ranked points", () => {
    const html = sandbox.renderHousingOptimizeResultsHtml({
      objective: "net_worth",
      candidates: [CANDIDATE],
      schedule_search: {
        ran: true, objective: "lcv", timing_changed: true, lcv_change: 120387.4,
        from: traj(2027, "rent", 2028), recommended: traj(2027, "purchase", 2028),
        locations: [{ move: 1, zip_code: "78701", city: "Austin", state: "Texas" }],
        all_infeasible: false, deterministic_calls: 9, mc_calls: 4,
        candidates: [
          { ...traj(2027, "purchase", 2028), lcv_score: 2, mc_success_rate: 0.98, feasibility_gate_met: true, rank_score: 100, is_location_pick: false },
          { ...traj(2027, "rent", 2028), lcv_score: 1, mc_success_rate: 0.97, feasibility_gate_met: false, rank_score: 0, is_location_pick: true },
        ],
      },
    });
    assert.match(html, /Refined timing/);
    assert.match(html, /prefers <strong>Sale: 2027 · Move 1: Purchase \/ 2028<\/strong>/);
    assert.match(html, /lifetime value \+\$120,387/);
    assert.match(html, /Location held fixed: Move 1: 78701 · Austin · Texas/);
    assert.match(html, /\(location search's pick\)/);
    assert.match(html, /98%/);
    assert.match(html, /Apply still uses the location search's pick/);
  });

  test("agreement and a no-run reason both read in words", () => {
    const agree = sandbox.renderHousingOptScheduleSearchHtml({
      ran: true, timing_changed: false, lcv_change: 0, from: traj(2027, "rent", 2028),
      recommended: traj(2027, "rent", 2028), candidates: [], locations: [],
    });
    assert.match(agree, /agrees with the location search/);
    const none = sandbox.renderHousingOptScheduleSearchHtml({ ran: false, reason: "No candidate." });
    assert.match(none, /No candidate\./);
  });
});
