// The Planning Workbench's browser-local case store (planning_workbench_ui.js), run for real in a vm with a
// fake localStorage. Replaces the source greps in tests/test_planning_workbench_consolidation_functional.py
// (the retired-step redirects and the plan-independent gates are already pinned by behaviour in
// strategy_section_redirects.test.mjs and plan_independent_steps_render.test.mjs).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const SRC = fs.readFileSync(
  path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js", "planning_workbench_ui.js"), "utf8");

function load() {
  const store = new Map();
  const sandbox = {
    localStorage: { getItem: (k) => (store.has(k) ? store.get(k) : null), setItem: (k, v) => store.set(k, String(v)),
      removeItem: (k) => store.delete(k) },
    esc: (s) => String(s ?? ""), escJs: (s) => String(s ?? ""), console,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { wb: sandbox.RetirementPlanningWorkbench, store };
}

function ctx(overrides = {}) {
  const seen = { messages: [], steps: [], renders: 0 };
  return {
    seen,
    prompt: async () => "Delay Social Security",
    confirm: async () => true,
    showMessage: (text, kind) => seen.messages.push([text, kind]),
    setStep: (id) => seen.steps.push(id),
    renderMain: () => { seen.renders += 1; },
    getBuildHistory: () => [{ id: "build_7", kpi: { lcv: 12, mc_success: 0.9 } }],
    rowsForStep: () => [],
    ...overrides,
  };
}

test("cases are kept in the browser under retirement.planning_case_v1, newest first, as planning_case_v1", async () => {
  const { wb, store } = load();
  assert.equal(wb.STORE_KEY, "retirement.planning_case_v1");
  const c = ctx();
  await wb.createCase(c, "optimizer");
  await wb.createCase(c, "stress");
  const saved = JSON.parse(store.get("retirement.planning_case_v1"));
  assert.equal(saved.length, 2);
  assert.deepEqual(saved.map((x) => [x.source, x.run_type, x.schema]),
    [["stress", "stress_suite", "planning_case_v1"], ["optimizer", "quick_compare", "planning_case_v1"]]);
  assert.equal(saved[0].name, "Delay Social Security");
  assert.equal(saved[0].base_snapshot_id, "build_7");
  assert.equal(store.get("retirement.planning_case_active_v1"), saved[0].case_id);
  assert.deepEqual(c.seen.messages.at(-1), ["Scenario saved locally. Review it in the Planning Workbench.", "success"]);
});

test("an unknown source is saved as a manual case; a cancelled name saves nothing", async () => {
  const { wb, store } = load();
  assert.equal(wb.normalizeSource("forecast"), "manual");
  await wb.createCase(ctx({ prompt: async () => "" }), "scenario");
  assert.equal(store.has("retirement.planning_case_v1"), false);
});

test("adopting a case never changes the saved plan: it sends the user to the source page with a warning", async () => {
  const { wb } = load();
  wb.saveAll([{ case_id: "c1", name: "x", overrides: [{ sourceStep: "income_social_security" }] }]);
  const c = ctx();
  wb.adoptCase(c, "c1");
  assert.deepEqual(c.seen.steps, ["income_social_security"]);
  assert.match(c.seen.messages[0][0], /Scenarios never change the saved plan automatically/);
  assert.equal(c.seen.messages[0][1], "warn");
});

test("the Build Impact context shows the active case, and nothing when there are no cases", () => {
  const { wb } = load();
  assert.equal(wb.renderBuildImpactContext(ctx()), "");
  wb.saveAll([{ case_id: "c1", name: "Roth ladder", source: "strategy", run_type: "quick_compare", overrides: [] }]);
  const html = wb.renderBuildImpactContext(ctx());
  assert.match(html, /Planning Workbench comparison context/);
  assert.match(html, /Roth ladder/);
});

// Was a source grep in tests/test_glossary_single_source_of_truth.py.
test("the impact matrix and forward-looking panel spell out the decision metrics, not bare acronyms", () => {
  const { wb } = load();
  const c = ctx({ fmtMoney: (v) => String(v), fmtPct: (v) => String(v), getLastBuildSummary: () => ({ fcv: 1, eftr: 0.1 }) });
  const html = wb.matrixHtml(c, []) + wb.forwardLookingHtml(c);
  for (const label of ["Lifetime value (LCV)", "Lifetime tax rate (ELTR)", "Future value (FCV)", "Future tax rate (EFTR)"]) {
    assert.ok(html.includes(label), label);
  }
  assert.doesNotMatch(html, /<th>(LCV|ELTR|FCV|EFTR)<\/th>/);
});
