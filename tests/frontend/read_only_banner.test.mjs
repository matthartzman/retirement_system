// The planner says it is in read-only mode (the operator's CSV-write switch, off) before a save is refused.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);

function banner(allow) {
  const el = { className: "", innerHTML: "" };
  const getById = sb.document.getElementById;
  sb.document.getElementById = (id) => (id === "planStateBanner" ? el : null);
  run(`runtime = { allow_csv_write: ${allow} }; planLoaded = true; unsavedChangeCount = () => 2;`);
  sb.updatePlanStateBanner();
  sb.document.getElementById = getById;
  return el;
}

test("read-only mode replaces the unsaved-edits banner and offers no Save or snooze", () => {
  const el = banner(false);
  assert.match(el.innerHTML, /Read-only mode/);
  assert.doesNotMatch(el.innerHTML, /Save Changes|Remind me/);
  assert.match(el.className, /warn/);
});

test("with writes allowed the usual banner shows", () => {
  const el = banner(true);
  assert.match(el.innerHTML, /Unsaved edits/);
  assert.doesNotMatch(el.innerHTML, /Read-only/);
});
