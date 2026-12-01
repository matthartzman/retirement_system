// W2-08 step 4 (system review 2026-11-28): a required field checks itself when you leave it, in the Field
// error style a rejected save uses, and the error goes as soon as the field is edited. Real code, vm sandbox.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);

const REQUIRED = { row_index: 41, section: "Household", subsection: "", label: "retirement_year", value: "2031", units: "", editable: true, schema: { type: "year", required: "TRUE" } };
const OPTIONAL = { row_index: 42, section: "Household", subsection: "", label: "nickname", value: "", units: "", editable: true, schema: { type: "text" } };

beforeEach(() => {
  sb.__rows = [REQUIRED, OPTIONAL];
  run("rows.length = 0; for (const r of __rows) rows.push(r); dirty.clear(); saveValidationInvalidRows.clear(); saveValidationErrors.clear();");
  sb.document = { getElementById: () => null, dispatchEvent: () => {} };
});

test("a blank required field says what to enter and why", () => {
  assert.match(sb.fieldBlurProblem(REQUIRED, ""), /^Enter .+; the plan needs it before you build\.$/);
  assert.equal(sb.fieldBlurProblem(REQUIRED, "2031"), "");
});

test("a year field refuses anything but a four-digit year", () => {
  assert.equal(sb.fieldBlurProblem(REQUIRED, "31"), "Enter a four-digit year, such as 2031.");
});

test("leaving a required field blank marks it invalid with its message; an optional field is left alone", () => {
  sb.validateFieldOnBlur(41, "");
  assert.ok(run("saveValidationInvalidRows.has(41)"));
  assert.match(run("saveValidationErrors.get(41)"), /before you build/);
  sb.validateFieldOnBlur(42, "");
  assert.ok(!run("saveValidationInvalidRows.has(42)"));
});

test("the rendered field carries the Field error style and the message, and editing clears it", () => {
  sb.validateFieldOnBlur(41, "");
  const html = sb.fieldHtml(REQUIRED);
  assert.match(html, /class="field [^"]*\binvalid\b/);
  assert.match(html, /aria-invalid="true"/);
  assert.match(html, /<div class="field-error" id="field-41-err">[\s\S]*before you build/);
  // editValue() calls clearFieldSaveError() for a field with an error (wi020 e2e covers it in the browser).
  sb.clearFieldSaveError(41);
  assert.ok(!run("saveValidationErrors.has(41)"), "editing the field removes its own error");
  assert.doesNotMatch(sb.fieldHtml({ ...REQUIRED, value: "2032" }), /field-error/);
});
