// Build progress overlay (was tests/test_admin_build_progress_overlay_functional.py, a source-text test; W4-04):
// the bar starts at 0%, a reported percentage is clamped to 0-100, the detail line shows the elapsed time, and
// hiding the overlay resets the bar. Real setBuildOverlay()/updateBuildOverlay() in the vm sandbox.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
let els;

function el() {
  const classes = new Set();
  return {
    style: {}, textContent: "", attrs: {},
    classList: { add: (...c) => c.forEach((x) => classes.add(x)), remove: (...c) => c.forEach((x) => classes.delete(x)), toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), contains: (c) => classes.has(c) },
    setAttribute(k, v) { this.attrs[k] = v; },
  };
}

beforeEach(() => {
  els = {};
  sb.document.getElementById = (id) => (els[id] ||= el());
  sb.document.body = el();
  sb.setInterval = () => 1;
  sb.clearInterval = () => {};
  vm.runInContext("buildOverlayDepth = 0; buildOverlayTimer = null;", sb);
});

test("a build's overlay opens at 0% with its title", () => {
  sb.setBuildOverlay(true, "Preparing build", "Capturing the current workbook baseline...", 0, "build");
  assert.equal(els.buildOverlayBar.style.width, "0%");
  assert.equal(els.buildOverlayTitle.textContent, "Preparing build");
  assert.ok(els.buildOverlay.classList.contains("active"));
  sb.hideBuildOverlay();
});

test("a reported percentage is clamped to 0-100; 'waiting' shows the indeterminate state instead", () => {
  sb.setBuildOverlay(true, "Building workbook", "", 0, "build");
  sb.updateBuildOverlay("Building workbook", "", 140);
  assert.equal(els.buildOverlayBar.style.width, "100%");
  sb.updateBuildOverlay("Building workbook", "", -5);
  assert.equal(els.buildOverlayBar.style.width, "0%");
  sb.updateBuildOverlay("Building workbook", "", 42);
  assert.equal(els.buildOverlayBar.style.width, "42%");
  sb.updateBuildOverlay("Building workbook", "", "waiting");
  assert.ok(els.buildOverlay.classList.contains("waiting"));
  assert.equal(els.buildOverlayBar.style.width, "42%", "waiting keeps the last real value");
  sb.hideBuildOverlay();
});

test("the detail line shows the elapsed time, and hiding resets the bar to 0%", () => {
  sb.setBuildOverlay(true, "Building workbook", "", 30, "build");
  vm.runInContext("buildOverlayStartedAt = Date.now() - 65000;", sb);
  sb.refreshBuildOverlayTimer();
  assert.match(els.buildOverlayDetail.textContent, /^Elapsed 1/);
  sb.hideBuildOverlay();
  assert.equal(els.buildOverlayBar.style.width, "0%");
  assert.equal(els.buildOverlayPct.textContent, "0%");
  assert.ok(!els.buildOverlay.classList.contains("active"));
});

// Was tests/test_build_overlay_simplified_progress.py (source text; W4-04): nested load steps share one overlay,
// and loading a plan shows it, titled by the caller, and always hides it again.
test("nested show/hide keeps one overlay open until the outermost step ends", () => {
  sb.setBuildOverlay(true, "Loading plan", "", "waiting", "loadPlan");
  sb.setBuildOverlay(true, "Loading plan", "", "waiting", "loadPlan");
  sb.hideBuildOverlay();
  assert.ok(els.buildOverlay.classList.contains("active"), "the inner step's hide leaves it open");
  sb.hideBuildOverlay();
  assert.ok(!els.buildOverlay.classList.contains("active"));
  sb.hideBuildOverlay();
  assert.equal(vm.runInContext("buildOverlayDepth", sb), 0, "an extra hide never goes below zero");
});

test("loading a plan shows the overlay (caller-titled, default Loading plan) and hides it even on failure", async () => {
  const lb = loadDashboardSandbox();
  const plain = (x) => JSON.parse(JSON.stringify(x)); // the sandbox's arrays come from another realm
  lb.__calls = [];
  vm.runInContext(
    "setBuildOverlay = (...a) => __calls.push(['show', a[1], a[3], a[4]]); hideBuildOverlay = () => __calls.push(['hide']);" +
      "checkAppStatus = async () => { throw new Error('offline'); }; showFailure = () => {}; showMessage = () => {};",
    lb,
  );
  await lb.loadAll().catch(() => {});
  assert.deepEqual(plain(lb.__calls[0]), ["show", "Loading plan", "waiting", "loadPlan"]);
  assert.deepEqual(plain(lb.__calls.at(-1)), ["hide"]);
  lb.__calls.length = 0;
  await lb.loadAll({ overlayTitle: "Saving changes", overlayId: "save" }).catch(() => {});
  assert.deepEqual(plain(lb.__calls[0]), ["show", "Saving changes", "waiting", "save"]);
  assert.deepEqual(plain(lb.__calls.at(-1)), ["hide"]);
});
