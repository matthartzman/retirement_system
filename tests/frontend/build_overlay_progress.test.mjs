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
