// The All Assumptions batch editor (dashboard_batch_assumption_edit.js), run in a vm with a fake page: preview
// first, apply only to staged edits, a filter required for an all-rows edit. Replaces the source greps in
// tests/test_batch_assumption_edit_tools_functional.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const FRONTEND = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend");
const SRC = fs.readFileSync(path.join(FRONTEND, "js", "dashboard_batch_assumption_edit.js"), "utf8");

function load(inputs, rows) {
  const els = {};
  for (const [id, value] of Object.entries(inputs)) els[id] = { value, checked: false };
  for (const id of ["batchPlanPreview", "batchPlanApply", "batchPlanDownload"]) els[id] = { innerHTML: "", disabled: true };
  const seen = { messages: [], edits: [] };
  const sandbox = {
    document: { getElementById: (id) => els[id] || null, readyState: "loading", addEventListener: () => {} },
    rows, activeStep: "all_assumptions", searchText: "",
    isEditable: (r) => !r.readonly, valOf: (r) => r.value,
    rowsForStep: () => rows,
    editValue: (rowIndex, value) => seen.edits.push([rowIndex, value]),
    showMessage: (text, kind) => seen.messages.push([text, kind]),
    renderMain: () => {}, updateUnsaved: () => {}, setAppControls: () => {}, appReady: true, lastBuildOk: true,
    esc: (s) => String(s ?? ""), console,
  };
  sandbox.window = sandbox;
  sandbox.globalThis = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(SRC, sandbox);
  return { api: sandbox.RPDashboardRoadmap12, els, seen };
}

const ROWS = [
  { section: "Model Constants", subsection: "Inflation", label: "inf", value: "2.5%", row_index: 4 },
  { section: "Model Constants", subsection: "Inflation", label: "medical_inflation", value: "5%", row_index: 5 },
  { section: "Roth Conversion", subsection: "", label: "roth_conversion_policy", value: "none", row_index: 6 },
  { section: "Model Constants", subsection: "Inflation", label: "locked", value: "1%", row_index: 7, readonly: true },
];

test("the editor declares its batch_assumption_edit_v1 schema and is loaded by the planner page", () => {
  const { api } = load({}, ROWS);
  assert.equal(api.schema, "batch_assumption_edit_v1");
  assert.match(fs.readFileSync(path.join(FRONTEND, "index.html"), "utf8"), /js\/dashboard_batch_assumption_edit\.js/);
});

test("preview lists only the rows that would change, and applying stages them without saving", async () => {
  const { api, els, seen } = load({ batchPlanScope: "filtered", batchPlanFilter: "inflation", batchPlanOperation: "multiply",
    batchPlanFactor: "2" }, ROWS);
  api.previewPlanBatchEdit();
  assert.match(els.batchPlanPreview.innerHTML, /3 changed rows in preview/);
  assert.match(els.batchPlanPreview.innerHTML, /Nothing has been saved yet/);
  assert.equal(els.batchPlanApply.disabled, false);
  assert.deepEqual(seen.edits, [], "preview must not edit anything");
  await api.applyPlanBatchEdit();
  assert.deepEqual(seen.edits, [[4, "5%"], [5, "10%"], [7, "2%"]]);
  assert.deepEqual(seen.messages.at(-1), ["Staged 3 batch assumption edits. Click Save Changes to persist.", "success"]);
});

test("an all-rows edit needs a field filter, and only editable rows are scanned", () => {
  const empty = load({ batchPlanScope: "all", batchPlanFilter: "", batchPlanOperation: "set", batchPlanNewValue: "x" }, ROWS);
  empty.api.previewPlanBatchEdit();
  assert.deepEqual(empty.seen.messages[0], ["Enter a field filter before previewing a broad batch edit.", "error"]);
  assert.equal(empty.els.batchPlanApply.disabled, true);
  const all = load({ batchPlanScope: "all", batchPlanFilter: "inflation", batchPlanOperation: "set", batchPlanNewValue: "3%" }, ROWS);
  all.api.previewPlanBatchEdit();
  assert.match(all.els.batchPlanPreview.innerHTML, /2 changed rows in preview/);  // the read-only row is skipped
});

test("applying without a preview is refused", async () => {
  const { api, seen } = load({}, ROWS);
  await api.applyPlanBatchEdit();
  assert.deepEqual(seen.messages, [["Preview a batch edit before applying it.", "error"]]);
});
