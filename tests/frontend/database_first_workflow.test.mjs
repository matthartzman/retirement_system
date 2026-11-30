// Database-first workflow: the nav groups, the page's primary buttons and the System Configuration
// panel's CSV backup, run against the real dashboard modules (replaces the source greps in
// tests/test_database_first_ui_refactor_functional.py). The build's saved-snapshot request is
// checked in workflow_journey_wiring.test.mjs.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const INDEX = fs.readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "index.html"), "utf8");
const sb = loadDashboardSandbox();
const steps = JSON.parse(vm.runInContext("JSON.stringify(STEPS.map((s) => [s.id, s.group]))", sb));

test("the left nav has the eight headings of the 2026-11-04 redesign, in order", () => {
  const groups = [...new Set(steps.map(([, g]) => g))];
  assert.deepEqual(groups, ["Plan Status", "Household & Cash Flow", "Accounts & Property", "Protection & Legacy", "Taxes", "Analyze", "Track & Reconcile", "Settings"]);
});

test("retired redirect steps are not nav steps", () => {
  const ids = steps.map(([id]) => id);
  for (const id of ["spending_mortgage_events", "retirement_wellness"]) assert.ok(!ids.includes(id), id); // WP1.1
});

test("the page saves to the plan file and downloads the built workbook", () => {
  const buttons = [...INDEX.matchAll(/<button\b[^>]*>([\s\S]*?)<\/button>/g)].map((m) => m[1].replace(/<[^>]+>/g, "").trim());
  assert.ok(buttons.includes("Save Changes"), "Save Changes button");
  assert.ok(buttons.some((b) => b.startsWith("Download Workbook")), "Download Workbook button");
});

test("System Configuration offers the CSV backup export", () => {
  for (const name of ["localBackupControlsHtml", "monarchAutoUpdateControlsHtml", "workbookDownloadControlsHtml", "recentChangesLogHtml"]) sb[name] = () => "";
  const html = sb.renderSystemConfiguration();
  assert.match(html, /data-on-click="event\.stopPropagation\(\);exportCsvBackup\(\)"[^>]*>Export CSV backup<\/button>/);
  assert.equal(typeof sb.exportCsvBackup, "function");
});
