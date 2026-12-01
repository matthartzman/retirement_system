// Allocation policy and the optimizer override table. Replaces the frontend half of
// tests/test_allocation_policy_cleanup_functional.py, which grepped dashboard.js. The real functions run in
// the vm sandbox with the plan rows stubbed.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

describe("renderAllocationPolicy", () => {
  test("shows the optimizer inputs in a closed disclosure", () => {
    sb.allocationPolicyRows = () => [{ row_index: 1 }, { row_index: 2 }];
    sb.fieldHtml = (r) => `<i>${r.row_index}</i>`;
    const html = sb.renderAllocationPolicy();
    assert.match(html, /<details><summary>Optimizer inputs<\/summary><div class="field-list"><i>1<\/i><i>2<\/i>/);
  });

  test("says how to recover when the plan has no optimizer input rows", () => {
    sb.allocationPolicyRows = () => [];
    assert.match(sb.renderAllocationPolicy(), /No optimizer input rows were found\. Reload the current plan/);
  });
});

describe("renderOptimizerOverrideTable", () => {
  test("is a compact Subcategory / Asset class / Override target % table with a copy action", () => {
    sb.assetClassNamesForAllocation = () => ["US Large Cap", "US Bonds"];
    sb.optimizerOverrideRows = () => [
      { row_index: 7, subsection: "US Large Cap" },
      { row_index: 8, subsection: "US Bonds" },
    ];
    sb.assetCategory = (a) => (a === "US Bonds" ? "Fixed Income" : "Equity");
    sb.valOf = () => "";
    sb.displayValueForInput = (r, v) => v;
    sb.optimizerOverrideTotalHtml = () => "";
    const html = sb.renderOptimizerOverrideTable();
    assert.match(html, /<th>Subcategory<\/th><th>Asset class<\/th><th>Override target %<\/th>/);
    assert.match(html, /<b>Equity<\/b><\/td><td><b>US Large Cap<\/b>/);
    assert.match(html, /<b>Fixed Income<\/b><\/td><td><b>US Bonds<\/b>/);
    assert.match(html, /data-on-input="editValue\(8,this\.value,this\)"/);
    assert.match(html, /data-on-click="copyOptimizerOverrideToUserTargets\(\)">Copy optimizer override to user-defined<\/button>/);
  });

  test("tells the user to reload when the override rows are missing", () => {
    sb.optimizerOverrideRows = () => [];
    assert.match(sb.renderOptimizerOverrideTable(), /Optimizer override rows not found; reload the current plan\./);
  });
});

test("acronyms used on a page get an 'Acronym definitions' list", () => {
  const html = sb.acronymDefinitionsHtml(["The IRMAA surcharge and the RMD start age"]);
  assert.match(html, /^<h3>Acronym definitions<\/h3><ul>/);
  assert.match(html, /<li><b>IRMAA<\/b>: /);
  assert.match(html, /<li><b>RMD<\/b>: /);
});
