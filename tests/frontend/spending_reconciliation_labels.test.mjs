// Spending Analysis and Spending Categories use the same four reconciliation figures, read the same way:
// YTD Actual, Annualized, Annual Budget and Projection. Replaces the frontend half of
// tests/test_spending_reconciliation_fields_functional.py, which grepped both files for the words.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

globalThis.window = globalThis.window || globalThis;
const analysis = await import("../../frontend/js/spending_dashboard.js");
const categories = loadDashboardSandbox();
// Page globals the analysis module uses, as in the browser.
globalThis.esc = categories.esc;
globalThis.selectedSpendingYear = () => 2026;

const ROWS = [
  { ytd_actual: 120, annualized_actual: 1440, annual_budget: 1200, projection_seed: 1300 },
  { actual: 50, annualized: 600, budget: 700, projection: 650 }, // the older payload keys
  {},
];

test("both pages read the four figures from a row the same way", () => {
  for (const row of ROWS) {
    assert.equal(categories.spendingRowYtd(row), analysis.spendYtd(row));
    assert.equal(categories.spendingRowAnnualized(row), analysis.spendAnnualized(row));
    assert.equal(categories.spendingRowBudget(row), analysis.spendBudget(row));
    assert.equal(categories.spendingRowProjectionSeed(row), analysis.spendProjectionSeed(row));
  }
  assert.equal(analysis.spendYtd(ROWS[0]), 120);
  assert.equal(analysis.spendAnnualized(ROWS[1]), 600);
});

test("the Analysis bars are headed with the same four labels", () => {
  const cat = { category_id: "groceries", label: "Groceries", ...ROWS[0] };
  const html = analysis.renderSpendingBars({
    taxonomy_summary: {
      tracking_types: [{ tracking_type: "Core Expenses", ...ROWS[0], groups: [{ group: "Food", ...ROWS[0], categories: [cat] }] }],
    },
  });
  assert.match(html, /YTD Actual \| Annualized \| Annual Budget \| Projection/);
  assert.doesNotMatch(html, /Annualized Actual/);
});

// Was tests/test_spending_tracker_refinements_functional.py's frontend check: the tracker shows three
// distinct levels (Tracking Type, Group, Category) in one hierarchy.
test("the Analysis tracker renders Tracking Type, Group and Category rows", () => {
  const cat = { category_id: "groceries", label: "Groceries", ...ROWS[0] };
  globalThis.spendingExpandedKeys = new Set(["Core Expenses", "Core Expenses|Food"]);
  const html = analysis.renderSpendingBars({
    taxonomy_summary: {
      tracking_types: [{ tracking_type: "Core Expenses", ...ROWS[0], groups: [{ group: "Food", ...ROWS[0], categories: [cat] }] }],
    },
  });
  assert.match(html, /class="spend-bar-row spend-type-row/);
  assert.match(html, /Core Expenses/);
});
