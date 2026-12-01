// W2-08 step 6 (system review 2026-11-28): "Undo last change" steps field edits back one at a time, built on the
// session-changes log. Real editValue()/finishEdit()/undoLastChange() in the load_dashboard.mjs vm sandbox.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);
const ROWS = [
  { row_index: 1, section: "Household", subsection: "", label: "retirement_age", value: "65", units: "", editable: true, schema: { type: "text" } },
  { row_index: 2, section: "Household", subsection: "", label: "planning_horizon", value: "95", units: "", editable: true, schema: { type: "text" } },
];
let messages;

beforeEach(() => {
  sb.__rows = ROWS.map((r) => ({ ...r }));
  run("rows.length = 0; for (const r of __rows) rows.push(r); dirty.clear(); sessionChanges.clear();");
  run("while (canUndoLastChange()) undoLastChange();");
  const el = { classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, style: {}, textContent: "", disabled: false };
  sb.document = { getElementById: () => el, querySelectorAll: () => [], dispatchEvent: () => {} };
  messages = [];
  sb.showMessage = (m) => messages.push(m);
  run("renderMain = function () {}; renderSteps = function () {};"); // script bindings, not window props
});
const value = (i) => run(`valOf(rows.find((r) => r.row_index === ${i}))`);
const input = (v) => ({ value: v, tagName: "INPUT", closest: () => null });

test("undo steps back one field edit at a time, newest first", () => {
  sb.editValue(1, "67", null);
  sb.finishEdit(1, input("67"));
  sb.editValue(2, "100", null);
  sb.finishEdit(2, input("100"));
  assert.ok(sb.canUndoLastChange());
  sb.undoLastChange();
  assert.equal(value(2), "95");
  assert.equal(value(1), "67");
  assert.match(messages.at(-1), /^Undid the change to /);
  sb.undoLastChange();
  assert.equal(value(1), "65");
  assert.ok(!sb.canUndoLastChange());
});

test("typing in one box is one step until you leave it; editing it again later is a new step", () => {
  sb.editValue(1, "6", null);
  sb.editValue(1, "66", null);
  sb.finishEdit(1, input("66"));
  sb.editValue(1, "70", null);
  sb.finishEdit(1, input("70"));
  sb.undoLastChange();
  assert.equal(value(1), "66");
  sb.undoLastChange();
  assert.equal(value(1), "65");
});

test("after a save (no field still unsaved) there is nothing to undo", () => {
  sb.editValue(1, "67", null);
  sb.finishEdit(1, input("67"));
  run("dirty.clear();");
  assert.ok(!sb.canUndoLastChange());
  assert.equal(sb.undoLastChange(), false);
  assert.match(messages.at(-1), /^Nothing to undo/);
});
