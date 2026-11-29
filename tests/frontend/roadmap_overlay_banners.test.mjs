// The roadmap overlay (dashboard_source_truth_banners.js) run in a vm sandbox: what its renderMain
// hook inserts on each step, its keyboard shortcuts and its public helpers. Replaces the source-text
// checks in tests/test_roadmap_steps_1_11_static_regression.py (R1128-CODE-03).
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const SRC = fs.readFileSync(
  path.join(__dirname, "..", "..", "frontend", "js", "dashboard_source_truth_banners.js"),
  "utf8",
);

// Loads the overlay with a fake #mainPane that records inserted HTML. `globals` stands in for the
// dashboard state the overlay reads as bare globals (activeStep, planLoaded, setStep ...).
function load(globals = {}) {
  const inserted = [];
  const hooks = {};
  const listeners = {};
  const store = new Map();
  const details = [{ open: false }, { open: false }];
  const pane = {
    insertAdjacentHTML: (_pos, html) => inserted.push(html),
    querySelector(sel) {
      const m = /data-roadmap11="([^"]+)"/.exec(sel);
      return m && inserted.some((h) => h.includes(`data-roadmap11="${m[1]}"`)) ? {} : null;
    },
    querySelectorAll: () => [],
  };
  const box = {
    window: { RPHooks: { after: (name, fn) => (hooks[name] = fn) } },
    document: {
      readyState: "complete",
      addEventListener: (type, fn) => (listeners[type] = fn),
      getElementById: (id) => (id === "mainPane" ? pane : null),
      querySelector: () => null,
      querySelectorAll: (sel) => (sel === "#mainPane details" ? details : []),
    },
    localStorage: {
      getItem: (k) => (store.has(k) ? store.get(k) : null),
      setItem: (k, v) => store.set(k, v),
      removeItem: (k) => store.delete(k),
    },
    setTimeout: () => 0,
    console,
    ...globals,
  };
  box.globalThis = box;
  vm.createContext(box);
  new vm.Script(SRC, { filename: "dashboard_source_truth_banners.js" }).runInContext(box);
  const render = () => {
    hooks.renderMain();
    return inserted.join("\n");
  };
  const key = (e) => listeners.keydown({ preventDefault() {}, target: { tagName: "BODY" }, ...e });
  return { box, render, key, store, details, R: box.window.RPDashboardRoadmap11 };
}

test("publishes the module manifest", () => {
  assert.equal(load().R.manifest.schema, "dashboard_phase3_module_manifest_v1");
});

test("spending steps get the recommended-flow guide with the current stage highlighted", () => {
  const html = load({ activeStep: "spending_core" }).render();
  assert.match(html, /Recommended spending flow/);
  assert.match(html, /Categories → Transactions → Spending Analysis/);
  assert.match(html, /class="btn primary" data-step-id="spending_core">Categories</);
  assert.doesNotMatch(load({ activeStep: "reports_and_review" }).render(), /spending-flow/);
});

test("state and withdrawal steps get recommendations that open their source input", () => {
  const state = load({ activeStep: "state_residency" }).render();
  assert.match(state, /State tax assumptions can change lifetime tax/);
  assert.match(state, /data-step-id="scenarios">Open source input</);
  const withdrawal = load({ activeStep: "withdrawal_strategy" }).render();
  assert.match(withdrawal, /Withdrawal order can create or close Roth-conversion windows/);
  assert.match(withdrawal, /data-step-id="roth_conversion">Open source input</);
});

test("Plan Data Summary offers print and expand-all; expand-all opens every section", () => {
  const { render, R, details } = load({ activeStep: "plan_data_report" });
  const html = render();
  assert.match(html, /Plan Data Summary preview/);
  assert.match(html, /data-on-click="printPage\(\)"/);
  assert.match(html, /data-on-click="expandPrintableSections\(\)"/);
  R.expandPrintableSections();
  assert.deepEqual(details.map((d) => d.open), [true, true]);
});

test("detailed results get row jumps, and a stale plan disables advisor-ready", () => {
  const html = load({
    activeStep: "detailed_results",
    lastBuildOk: false,
    hasUnsavedPlanChanges: () => true,
  }).render();
  assert.match(html, /id="roadmap11DetailJumps"/);
  assert.match(html, /data-on-input="filterDetailJump\(this.value\)"/);
  assert.match(html, /Advisor-ready disabled:/);
  const fresh = load({ activeStep: "detailed_results", lastBuildOk: true, hasUnsavedPlanChanges: () => true });
  assert.doesNotMatch(fresh.render(), /Advisor-ready disabled/);
});

test("the review step labels its source of truth", () => {
  assert.match(load({ activeStep: "review" }).render(), /class="source-truth-label"[^>]*><b>Source of truth:<\/b> These reports reflect your last successful build/);
});

test("first-run closeout keeps the skip reason and points at Build & Results when every section is done", () => {
  const done = { activeStep: "start", planLoaded: true, checklistItemStatus: () => ({ cls: "done" }) };
  const first = load(done);
  first.R.saveSkipReason("LTC quote pending");
  assert.equal(first.store.get("retirement.first_run.skip_reason.v1"), "LTC quote pending");
  const html = first.render();
  assert.match(html, /value="LTC quote pending"/);
  assert.match(html, /data-step-id="reports_and_review">Open Build &amp; Results</);
  const todo = load({ ...done, checklistItemStatus: () => ({ cls: "todo" }) }).render();
  assert.match(todo, /data-step-id="household_people">Continue Data Entry</);
  assert.doesNotMatch(load({ activeStep: "start", planLoaded: false }).render(), /first-run-closeout/);
});

test("keyboard shortcuts: Ctrl+S saves, Ctrl+B builds, Alt+Arrow moves between visible steps", () => {
  const calls = [];
  const { key } = load({
    activeStep: "income_work",
    visibleSteps: () => [{ id: "household_people" }, { id: "income_work" }, { id: "spending_core" }],
    setStep: (id) => calls.push(["setStep", id]),
    saveAll: (quiet) => calls.push(["saveAll", quiet]),
    runBuild: (force) => calls.push(["runBuild", force]),
  });
  key({ ctrlKey: true, key: "s" });
  key({ ctrlKey: true, key: "b" });
  key({ altKey: true, key: "ArrowRight" });
  key({ altKey: true, key: "ArrowLeft" });
  key({ altKey: true, key: "ArrowRight", target: { tagName: "INPUT" } }); // typing: ignored
  assert.deepEqual(calls, [
    ["saveAll", true],
    ["runBuild", false],
    ["setStep", "spending_core"],
    ["setStep", "household_people"],
  ]);
});
