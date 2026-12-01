// Local backups (Settings -> System Configuration). Replaces the frontend half of
// tests/test_local_backup_scheduler_routes_ui_contract.py, which grepped the JS for the card's
// words and the two maybeRunLocalBackup(...) calls. Here the real functions run in the vm sandbox
// with `api` recorded: the card renders its controls from the server's policy, an automatic backup
// runs only when the policy is on and a backup is due, and saving and building both ask for one.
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
  vm.runInContext("renderMain = () => {};", sb);
  return { sb, requests, messages };
}

describe("the Local backups card", () => {
  test("shows the controls, with the server's cadence and retention selected", () => {
    const { sb } = setup();
    vm.runInContext(
      'localBackupStatus = { policy: { enabled: true, cadence: "per_build", retention_count: 3 }, latest_backup: { created_at: "2026-11-30T09:15:00Z" } };',
      sb,
    );
    const html = sb.localBackupControlsHtml();
    assert.match(html, /<h3>Local backups /);
    assert.match(html, /<input type="checkbox" id="localBackupEnabled" checked> Enable automatic backups/);
    assert.match(html, /<option value="per_build" selected>Every build<\/option>/);
    assert.match(html, /id="localBackupRetention" type="number" min="1" max="60" value="3"/);
    assert.match(html, /Per build; keep 3 backups; latest: 2026-11-30 09:15:00 UTC\./);
  });

  test("says backups are off until they are enabled", () => {
    const { sb } = setup();
    vm.runInContext("localBackupStatus = null;", sb);
    const html = sb.localBackupControlsHtml();
    assert.match(html, /id="localBackupEnabled" > Enable automatic backups/);
    assert.match(html, /Off — backups run only when enabled here\./);
  });
});

describe("maybeRunLocalBackup", () => {
  test("runs a backup when the policy is on and one is due, naming the trigger", async () => {
    const { sb, requests, messages } = setup((path) =>
      path === "/api/plan/backups" ? { policy: { enabled: true }, due: true } : { created: true },
    );
    assert.equal(await sb.maybeRunLocalBackup("build"), true);
    assert.deepEqual(requests, [
      { path: "/api/plan/backups", method: "GET", body: undefined },
      { path: "/api/plan/backups/run", method: "POST", body: { trigger: "build", force: false } },
    ]);
    assert.deepEqual(messages, [["Automatic local backup created.", "success"]]);
  });

  for (const [label, status] of [
    ["off", { policy: { enabled: false }, due: true }],
    ["not due", { policy: { enabled: true }, due: false }],
  ]) {
    test(`does nothing when the policy is ${label}`, async () => {
      const { sb, requests } = setup(() => status);
      assert.equal(await sb.maybeRunLocalBackup("save"), false);
      assert.deepEqual(requests.map((r) => r.path), ["/api/plan/backups"]);
    });
  }
});

describe("what asks for an automatic backup", () => {
  test("Save Changes asks after the plan is saved", async () => {
    const { sb } = setup();
    const order = [];
    sb.validateAllocationTargetsOrMessage = () => true;
    sb.saveWorkingCopy = async () => (order.push("save"), true);
    sb.clearSaveValidationErrors = () => {};
    sb.loadAll = async () => order.push("reload");
    sb.maybeRunLocalBackup = (trigger) => order.push(`backup:${trigger}`);
    vm.runInContext("planLoaded = true;", sb);
    assert.equal(await sb.saveAll(true), true);
    assert.deepEqual(order, ["save", "reload", "backup:save"]);
  });

  test("a successful build asks too", async () => {
    const { sb } = setup((path) => (path === "/api/build/preflight" ? { blockers: [], warnings: [] } : {}));
    const triggers = [];
    sb.validateAllocationTargetsOrMessage = () => true;
    sb.captureBuildBaseline = async () => ({});
    sb.saveWorkingCopy = async () => true;
    sb.updatePlanStateBanner = () => {};
    sb.setAppControls = () => {};
    sb.buildWithProgress = async () => ({ success: true, kpi: {} });
    sb.refreshBuildStatus = async () => ({});
    sb.rememberBuildCompare = () => {};
    sb.renderBuildImpactAfterBuild = () => {};
    sb.showInAppConfirm = async () => true;
    sb.maybeRunLocalBackup = (trigger) => triggers.push(trigger);
    vm.runInContext('planLoaded = true; activeStep = "household_people";', sb);
    await sb.runBuild(false);
    assert.deepEqual(triggers, ["build"]);
  });
});

// Was tests/test_local_folder_save_and_cache_guard_functional.py (a source grep): saving and building
// re-read the plan from the local database, never from a selected CSV folder over unsaved edits.
describe("save and build read the local database", () => {
  test("Save Changes reloads from the local database, not a folder", async () => {
    const { sb } = setup();
    const loads = [];
    sb.validateAllocationTargetsOrMessage = () => true;
    sb.saveWorkingCopy = async () => true;
    sb.clearSaveValidationErrors = () => {};
    sb.loadAll = async (opts) => loads.push({ source: opts.source, preferLocal: opts.preferLocal });
    sb.maybeRunLocalBackup = () => {};
    vm.runInContext("planLoaded = true;", sb);
    await sb.saveAll(true);
    assert.deepEqual(loads, [{ source: "Local database", preferLocal: false }]);
  });

  test("a build with unsaved edits saves them first and never reloads", async () => {
    const { sb } = setup((path) => (path === "/api/build/preflight" ? { blockers: [], warnings: [] } : {}));
    const order = [];
    sb.validateAllocationTargetsOrMessage = () => true;
    sb.captureBuildBaseline = async () => ({});
    sb.hasUnsavedPlanChanges = () => true;
    sb.saveWorkingCopy = async () => (order.push("save"), true);
    sb.loadAll = async () => order.push("reload");
    sb.updatePlanStateBanner = () => {};
    sb.setAppControls = () => {};
    sb.buildWithProgress = async () => (order.push("build"), { success: true, kpi: {} });
    sb.refreshBuildStatus = async () => ({});
    sb.rememberBuildCompare = () => {};
    sb.renderBuildImpactAfterBuild = () => {};
    sb.showInAppConfirm = async () => true;
    sb.maybeRunLocalBackup = () => {};
    vm.runInContext('planLoaded = true; activeStep = "household_people";', sb);
    await sb.runBuild(false);
    assert.deepEqual(order, ["save", "build"]);
  });
});
