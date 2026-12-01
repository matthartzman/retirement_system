// buildWithProgress: the build overlay starts at 0 %, polls quickly at first and then
// backs off, and never moves backwards. Replaces the frontend half of
// tests/test_build_progress_globals_and_packaging_functional.py, which grepped
// dashboard_decomp_build_lifecycle.js for `Math.max(0, ...)` and `sleep(i < 40 ? 750 : 1500)`.

import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

function sandboxWithJob(progressSteps, started = { job_id: "job-1" }) {
  const sb = loadDashboardSandbox();
  const overlay = [];
  const delays = [];
  let poll = 0;
  sb.updateBuildOverlay = (title, detail, pct) => overlay.push(pct);
  sb.startSmoothProgress = () => {};
  sb.stopSmoothProgress = () => {};
  sb.setActiveBuildJob = () => {};
  sb.sleep = async (ms) => {
    delays.push(ms);
  };
  sb.api = async (url) => {
    if (url === "/api/build/start") return started;
    assert.equal(url, "/api/build/progress/job-1");
    const job = progressSteps[Math.min(poll, progressSteps.length - 1)];
    poll += 1;
    return { job };
  };
  return { sb, overlay, delays };
}

test("the overlay starts at 0 % when the server reports no progress yet", async () => {
  const { sb, overlay } = sandboxWithJob([{ status: "done", progress: 100, result: { success: true } }]);
  const out = await sb.buildWithProgress({});
  assert.equal(out.success, true);
  assert.equal(overlay[0], 0);
});

test("the starting percentage comes from the server when it sends one", async () => {
  const { sb, overlay } = sandboxWithJob([{ status: "done", progress: 100 }], { job_id: "job-1", progress: 7 });
  await sb.buildWithProgress({});
  assert.equal(overlay[0], 7);
});

test("polls every 750 ms for the first 40 polls, then every 1.5 s", async () => {
  const steps = Array.from({ length: 41 }, (_, i) => ({ status: "running", progress: i + 1 }));
  steps.push({ status: "done", progress: 100 });
  const { sb, delays } = sandboxWithJob(steps);
  await sb.buildWithProgress({});
  assert.equal(delays.length, 42);
  assert.deepEqual(delays.slice(0, 40), Array(40).fill(750));
  assert.deepEqual(delays.slice(40), [1500, 1500]);
});

test("a lower progress report never moves the bar backwards", async () => {
  const { sb, overlay } = sandboxWithJob([
    { status: "running", progress: 40 },
    { status: "running", progress: 25 },
    { status: "done", progress: 100 },
  ]);
  await sb.buildWithProgress({});
  assert.deepEqual(overlay, [0, 40, 40, 100]);
});

test("a failed job surfaces the server's error", async () => {
  const { sb } = sandboxWithJob([{ status: "failed", result: { error: "Monte Carlo step crashed" } }]);
  await assert.rejects(() => sb.buildWithProgress({}), /Monte Carlo step crashed/);
});
