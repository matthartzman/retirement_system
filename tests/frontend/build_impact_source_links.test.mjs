// Build Impact narrative and source links (was tests/test_build_impact_narrative_links_functional.py, a
// source-text test; W4-04): a field edit is captured with the page it came from, the change table links back to
// that page, and the impact summary opens with a plain-English narrative. Real code in the vm sandbox.
import { test } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);

test("an edited field is captured with its source page, and the change table links back to it", () => {
  sb.__rows = [{ row_index: 7, section: "Household", subsection: "", label: "retirement_age", value: "65", units: "", editable: true, schema: { type: "text" } }];
  run("rows.length = 0; for (const r of __rows) rows.push(r); dirty.clear(); sessionChanges.clear();");
  run("noteSessionFieldChange(rows[0], '65', '67', '65', '67');");
  const [change] = JSON.parse(run("JSON.stringify([...sessionChanges.values()])"));
  assert.ok(change.sourceStep, "the change records its source step");
  assert.equal(change.sourceTitle, sb.stepTitleById(change.sourceStep));
  const html = sb.buildChangeSummaryHtml([change]);
  assert.match(html, /<th>Factor<\/th><th>Source page<\/th><th>Before<\/th><th>After<\/th>/);
  assert.ok(html.includes(`data-step-id="${change.sourceStep}"`), "the Source page cell is a jump link");
  assert.ok(html.includes(`>${change.sourceTitle.replace(/&/g, "&amp;")}</button>`));
});

test("a table edit (not a single field) is captured with the page that owns it", () => {
  run("sessionSpecialChanges.clear(); noteSpecialSessionChange('Liabilities');");
  const step = sb.sourceStepForSpecialLabel("Liabilities");
  assert.ok(step, "a special change resolves to a source page");
});

test("the impact summary opens with a plain-English narrative", () => {
  const html = sb.buildImpactNarrativeHtml({ before: { lcv: 1000000 }, after: { lcv: 1100000 } });
  assert.match(html, /^<div class="impact-narrative"><h4>Plain-English Build Impact summary<\/h4><p>/);
  assert.equal(sb.buildSourceJumpHtml("", "x"), "", "no source step, no link");
});
