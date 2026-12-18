// #330: Build History marks a snapshot unreproducible when the plan's module
// set (the switchable features that are on) no longer matches the one the
// build ran with. buildHistoryProvenance records provenance.module_set;
// moduleSetDrift compares it with the current module_status.

import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sandbox = loadDashboardSandbox();
const {
  enabledModuleKeys, buildHistoryProvenance, moduleSetDrift, moduleDriftText,
  buildHistoryReproducibilityHtml,
} = sandbox;

const status = (on, off = []) => Object.fromEntries([
  ...on.map((k) => [k, { enabled: true }]),
  ...off.map((k) => [k, { enabled: false }]),
]);
const entryWith = (set) => ({ provenance: { module_set: set } });

describe("module set capture (#330)", () => {
  test("enabledModuleKeys lists only the on modules, sorted", () => {
    assert.deepEqual([...enabledModuleKeys(status(["roth", "annuity"], ["ltc"]))], ["annuity", "roth"]);
    assert.deepEqual([...enabledModuleKeys(null)], []);
  });

  test("provenance records the module set when a status is known", () => {
    const p = buildHistoryProvenance({}, status(["roth"], ["ltc"]));
    assert.deepEqual([...p.module_set], ["roth"]);
  });

  test("provenance leaves module_set out when no status is loaded", () => {
    assert.equal("module_set" in buildHistoryProvenance({}, {}), false);
    assert.equal("module_set" in buildHistoryProvenance({}, null), false);
  });
});

describe("moduleSetDrift (#330)", () => {
  test("no drift when the sets match", () => {
    assert.equal(moduleSetDrift(entryWith(["annuity", "roth"]), status(["roth", "annuity"], ["ltc"])), null);
  });

  test("reports modules turned on and off since the build", () => {
    const d = moduleSetDrift(entryWith(["annuity", "roth"]), status(["roth", "ltc"], ["annuity"]));
    assert.deepEqual([...d.turnedOn], ["ltc"]);
    assert.deepEqual([...d.turnedOff], ["annuity"]);
    assert.match(moduleDriftText(d), /turned on since: ltc; turned off since: annuity/);
  });

  test("an entry with no recorded module set is not flagged (unknown, not drift)", () => {
    assert.equal(moduleSetDrift({ provenance: {} }, status(["roth"])), null);
    assert.equal(moduleSetDrift({}, status(["roth"])), null);
  });

  test("not flagged before the current status has loaded", () => {
    assert.equal(moduleSetDrift(entryWith(["roth"]), {}), null);
    assert.equal(moduleSetDrift(entryWith(["roth"]), null), null);
  });

  test("an empty recorded set still compares (everything optional was off)", () => {
    const d = moduleSetDrift(entryWith([]), status(["roth"]));
    assert.deepEqual([...d.turnedOn], ["roth"]);
  });
});

describe("buildHistoryReproducibilityHtml (#330)", () => {
  test("renders a warning note when the module set drifted", () => {
    const html = buildHistoryReproducibilityHtml(entryWith(["roth"]), status([], ["roth"]));
    assert.match(html, /build-history-unreproducible/);
    assert.match(html, /Unreproducible\./);
    assert.match(html, /turned off since: roth/);
  });

  test("renders nothing when the set matches", () => {
    assert.equal(buildHistoryReproducibilityHtml(entryWith(["roth"]), status(["roth"])), "");
  });
});

// dashboard.js's `let moduleStatus` is a lexical binding in the sandbox script,
// so set it through the context rather than as a sandbox property.
const setModuleStatus = (s) => vm.runInContext(`moduleStatus = ${JSON.stringify(s)};`, sandbox);

describe("buildHistoryEntryHtml shows the flag (#330)", () => {
  const heat = { nwHeat: () => 0.5, nwAllInHeat: () => 0.5, taxHeat: () => 0.5, mcHeat: () => 0.5, eftrHeat: () => 0.5 };
  const entry = { id: "bh_1", timestamp: 0, label: "Build", kpi: {}, provenance: { module_set: ["roth"] } };

  test("badge and note appear when the plan's features changed", () => {
    setModuleStatus(status(["ltc"], ["roth"]));
    const html = sandbox.buildHistoryEntryHtml(entry, false, heat);
    assert.match(html, /badge warn">Unreproducible/);
    assert.match(html, /turned on since: ltc; turned off since: roth/);
  });

  test("no badge when the features match", () => {
    setModuleStatus(status(["roth"]));
    const html = sandbox.buildHistoryEntryHtml(entry, false, heat);
    assert.doesNotMatch(html, /Unreproducible/);
  });
});

describe("off auto-off features are not named (#330)", () => {
  test("a hidden-while-off feature is counted, not named", () => {
    const saved = sandbox.featureHiddenWhileOff;
    vm.runInContext("var __hideKey = 'sbl'; featureHiddenWhileOff = (k) => k === __hideKey;", sandbox);
    try {
      const text = moduleDriftText({ turnedOn: [], turnedOff: ["roth", "sbl"] });
      assert.match(text, /turned off since: roth, 1 other feature\)/);
      assert.doesNotMatch(text, /sbl/);
    } finally {
      vm.runInContext("featureHiddenWhileOff = __savedHidden;", Object.assign(sandbox, { __savedHidden: saved }));
    }
  });
});
