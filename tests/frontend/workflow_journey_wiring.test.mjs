// The four UI-to-route journeys that test_workflow_journey_guards_regression.py used to check by
// grepping dashboard.js: each one is now run against the real functions with `api` recorded, so
// the test proves which request each step sends and what it does with the answer.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

function setup(answer = () => ({})) {
  const sb = loadDashboardSandbox();
  const requests = [];
  const messages = [];
  sb.api = async (path, opts = {}) => {
    requests.push({ path, method: opts.method || "GET", body: opts.body ? JSON.parse(opts.body) : undefined });
    return answer(path);
  };
  sb.showMessage = (m, kind) => messages.push([m, kind]);
  sb.renderMain = () => {};
  return { sb, requests, messages };
}

test("the journeys' pages are nav steps, and the spending page's help names the sync action", async () => {
  const { sb } = setup();
  const ids = vm.runInContext("STEPS.map((s) => s.id)", sb);
  for (const id of ["actual_spending", "holdings", "strategy_optimize"]) assert.ok(ids.includes(id), id);
  const reg = await import("../../frontend/js/help_registry.js");
  assert.match(reg.HELP_PAGES.actual_spending.options, /Sync Actual Rate/);
});

describe("first run to build", () => {
  function buildSetup(preflight) {
    const env = setup((path) => (path === "/api/build/preflight" ? preflight : {}));
    const { sb } = env;
    env.order = [];
    sb.validateAllocationTargetsOrMessage = () => true;
    sb.captureBuildBaseline = async () => ({});
    sb.saveWorkingCopy = async () => (env.order.push("save"), true);
    sb.updatePlanStateBanner = () => {};
    sb.setAppControls = () => {};
    sb.buildWithProgress = async (body) => (env.order.push("build"), (env.buildBody = body), { success: true, kpi: {} });
    sb.refreshBuildStatus = async () => ({});
    sb.rememberBuildCompare = () => {};
    sb.maybeRunLocalBackup = () => {};
    sb.renderBuildImpactAfterBuild = () => env.order.push("impact");
    sb.showInAppConfirm = async () => true;
    vm.runInContext('planLoaded = true; activeStep = "household_people";', sb);
    return env;
  }

  test("runBuild saves, asks the preflight route, then builds and opens Build Impact", async () => {
    const env = buildSetup({ blockers: [], warnings: [] });
    await env.sb.runBuild(false);
    assert.deepEqual(env.requests.map((r) => r.path).slice(0, 1), ["/api/build/preflight"]);
    assert.deepEqual(env.order, ["save", "build", "impact"]);
    // Database-first: the build reads the saved plan file, never a CSV folder.
    assert.equal(env.buildBody.build_input_source, "sqlite_snapshot");
    assert.equal(env.buildBody.ui_saved_working_copy, true);
  });

  test("a preflight blocker stops the build and sends the user to Review", async () => {
    const env = buildSetup({ blockers: ["Plan Data has errors"], warnings: [] });
    assert.equal(await env.sb.runBuild(false), false);
    assert.deepEqual(env.order, ["save"]);
    assert.ok(env.messages.some(([m]) => m === "Build preflight blocked: Plan Data has errors"));
    assert.equal(vm.runInContext("activeStep", env.sb), "review");
  });
});

describe("transactions to spending", () => {
  test("saving YTD transactions PUTs them and drops the cached spending data", async () => {
    const { sb, requests } = setup();
    sb.loadYtdStatus = async () => {};
    sb.setYtdDirtyButtonStates = () => {};
    vm.runInContext('ytdData = { transactions: [{ amount: 5 }] }; spendingData = { stale: true };', sb);
    await sb.saveYtdTransactions();
    assert.deepEqual(requests[0], { path: "/api/ytd/transactions/bulk", method: "PUT", body: { transactions: [{ amount: 5 }] } });
    assert.equal(vm.runInContext("spendingData", sb), null);
  });

  test("the spending model is re-read from its route", async () => {
    const { sb, requests } = setup(() => ({ success: true, lines: [] }));
    sb.showSpendingModelLoadOverlay = () => {};
    sb.hideSpendingModelLoadOverlay = () => {};
    await sb.loadSpendingModel(true);
    assert.deepEqual(requests.map((r) => r.path), ["/api/spending/model"]);
    assert.deepEqual(vm.runInContext("spendingModelData", sb), { success: true, lines: [] });
  });
});

describe("holdings to allocation", () => {
  test("a holdings change gives a new preview fingerprint, so the preview is requested again", async () => {
    const { sb, requests } = setup(() => ({ success: true }));
    vm.runInContext('planLoaded = true; activeStep = "strategy_optimize";', sb);
    sb.window.holdingsChanged = false;
    sb.window.holdingsText = "a";
    const before = sb.allocationPreviewFingerprint();
    sb.requestAllocationPreview();
    await new Promise((r) => setImmediate(r));
    sb.requestAllocationPreview(); // same inputs: served from the cached preview
    assert.equal(requests.length, 1);
    assert.equal(requests[0].path, "/api/allocation-preview");
    assert.equal(requests[0].method, "POST");

    sb.window.holdingsChanged = true;
    assert.notEqual(sb.allocationPreviewFingerprint(), before);
    sb.window.holdingsChanged = false;
    sb.window.holdingsText = "ab"; // holdings text length is part of the key too
    assert.notEqual(sb.allocationPreviewFingerprint(), before);
    sb.requestAllocationPreview();
    assert.equal(requests.length, 2);
  });
});

describe("save as and load a saved plan", () => {
  function desktop(env) {
    env.dialogs = [];
    env.sb.window.pywebview = {
      api: {
        show_save_dialog: async (name) => (env.dialogs.push(["save", name]), { path: "C:/plans/copy.rpx" }),
        show_open_dialog: async () => (env.dialogs.push(["open"]), { path: "C:/plans/other.rpx" }),
      },
    };
    env.sb.hasUnsavedPlanChanges = () => false;
    env.sb.showInAppConfirm = async () => true;
    env.sb.refreshPlanSwitcher = () => {};
    env.sb.loadAll = async () => env.dialogs.push(["reload"]);
    return env;
  }

  test("Save As asks for a path in the desktop dialog and posts it", async () => {
    const env = desktop(setup(() => ({ success: true })));
    await env.sb.savePlanAs();
    assert.deepEqual(env.dialogs, [["save", "myplan.rpx"]]);
    assert.deepEqual(env.requests, [{ path: "/api/plan/save-as", method: "POST", body: { path: "C:/plans/copy.rpx" } }]);
  });

  test("Load Saved Plan posts the chosen file and reloads the plan", async () => {
    const env = desktop(setup(() => ({ success: true })));
    await env.sb.loadSavedPlan();
    assert.deepEqual(env.requests, [{ path: "/api/plan/load-file", method: "POST", body: { path: "C:/plans/other.rpx" } }]);
    assert.deepEqual(env.dialogs, [["open"], ["reload"]]);
  });
});
