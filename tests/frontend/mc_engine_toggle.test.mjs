// The Monte Carlo engine toggle on the Stress Suite & Monte Carlo page (dashboard_decomp_mc_stress_options.js),
// rendered through the dashboard sandbox. Replaces the source greps in tests/test_monte_carlo_ui_toggle_functional.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const engineRow = (value) => ({ section: "Model Constants", subsection: "Monte Carlo", label: "mc_engine_mode", value,
  units: "choice", row_id: 1, row_index: 0, notes: "", editable: true, format: "text" });

function toggle(value) {
  sb.window.rows = [engineRow(value)];
  return String(sb.mcEngineToggleHtml(sb.mcEngineRow()));
}

test("the toggle offers Simple and Complex, each setting its engine value", () => {
  const html = toggle("quick_vectorized");
  assert.match(html, /<b>Simple<\/b>/);
  assert.match(html, /<b>Complex<\/b>/);
  assert.match(html, /data-on-click="setMcEngineMode\('quick_vectorized'\)"/);
  assert.match(html, /data-on-click="setMcEngineMode\('advanced_exact_scalar'\)"/);
  assert.match(html, /class="mc-mode-toggle"/);
});

test("the saved engine is the pressed option", () => {
  const pressed = (html) => [...html.matchAll(/aria-pressed="true"[^>]*setMcEngineMode\('(\w+)'\)/g)].map((m) => m[1]);
  assert.deepEqual(pressed(toggle("quick_vectorized")), ["quick_vectorized"]);
  assert.deepEqual(pressed(toggle("advanced_exact_scalar")), ["advanced_exact_scalar"]);
});

test("without the engine row the page says to reload instead of drawing the toggle", () => {
  assert.match(String(sb.mcEngineToggleHtml(null)), /Monte Carlo engine row is missing/);
});
