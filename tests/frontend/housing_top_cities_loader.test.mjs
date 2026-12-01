// The housing optimizer's City anchors pick from the server's top-cities list
// (/api/housing/top-cities). Replaces tests/test_zip_screen_top_cities_panel_functional.py,
// which only grepped the source: its "the loader is called somewhere" check counted the
// window-bridge entry, so it kept passing after a refactor dropped the only call and the
// City dropdown stayed empty. These tests run the real module in the vm sandbox.

import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const CITIES = [
  { city: "Aurora", state_abbrev: "CO", anchor_zip: "80014" },
  { city: "Boise", state_abbrev: "ID", anchor_zip: "83702" },
];

function sandboxWithCities({ stored = {} } = {}) {
  const sb = loadDashboardSandbox();
  const calls = [];
  sb.api = async (url, opts) => {
    calls.push({ url, method: opts && opts.method });
    return { success: true, cities: CITIES };
  };
  const storageKey = vm.runInContext("HOUSING_OPT_STORAGE_KEY", sb); // a top-level const: not a sandbox property
  sb.localStorage = {
    getItem: (key) => (key === storageKey ? JSON.stringify(stored) : null),
    setItem() {},
    removeItem() {},
  };
  return { sb, calls };
}

const flush = () => new Promise((resolve) => setImmediate(resolve));

describe("housing optimizer top cities", () => {
  test("rendering the panel requests the top-cities list once", async () => {
    const { sb, calls } = sandboxWithCities();
    sb.renderHousingOptimizePanelHtml();
    sb.renderHousingOptimizePanelHtml();
    await flush();
    assert.deepEqual(calls, [{ url: "/api/housing/top-cities", method: "GET" }]);
  });

  test("the list fills every City anchor select already on the page", async () => {
    const { sb } = sandboxWithCities();
    const select = { id: "housingOptMove1AnchorCity0", value: "", innerHTML: "" };
    sb.document.querySelectorAll = (sel) => (sel === ".housing-opt-anchor-city" ? [select] : []);
    await sb.loadHousingOptTopCities();
    assert.match(select.innerHTML, /<option value="">Select a city<\/option>/);
    assert.match(select.innerHTML, /<option value="80014">Aurora, CO<\/option>/);
    assert.match(select.innerHTML, /<option value="83702">Boise, ID<\/option>/);
  });

  test("a saved city is selected once its option exists", async () => {
    const { sb } = sandboxWithCities({ stored: { housingOptMove1AnchorCity0: "83702" } });
    const select = { id: "housingOptMove1AnchorCity0", value: "", innerHTML: "" };
    sb.document.querySelectorAll = (sel) => (sel === ".housing-opt-anchor-city" ? [select] : []);
    await sb.loadHousingOptTopCities();
    assert.equal(select.value, "83702");
  });

  test("panels rendered after the list arrived build the options directly", async () => {
    const { sb } = sandboxWithCities();
    await sb.loadHousingOptTopCities();
    assert.match(sb.renderHousingOptimizePanelHtml(), /<option value="80014">Aurora, CO<\/option>/);
  });

  test("a failed request leaves the ZIP entry usable and does not throw", async () => {
    const sb = loadDashboardSandbox();
    sb.api = async () => {
      throw new Error("offline");
    };
    await sb.loadHousingOptTopCities();
    assert.doesNotMatch(sb.renderHousingOptimizePanelHtml(), /Aurora/);
  });
});
