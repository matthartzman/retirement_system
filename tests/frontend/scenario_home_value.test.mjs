// Scenarios page and the home value. Replaces the frontend half of
// tests/test_scenario_home_value_display_fix.py, which grepped the JS. The real functions run in the vm
// sandbox: the canonical home value is Other Assets > Home, the retired Scenarios > sell_home copies are
// recognised as duplicates, money-like scenario labels are formatted as dollars without a units column,
// and Build Impact's "what the model used" names the current home value.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

describe("home value rows", () => {
  test("the canonical home value is Other Assets > Home", () => {
    assert.equal(sb.rowIsCanonicalHomeValue({ section: "Other Assets", subsection: "Home", label: "value_as_of_plan_start" }), true);
    assert.equal(sb.rowIsCanonicalHomeValue({ section: "Other Assets", subsection: "Home", label: "value_4_1_2026" }), true);
    assert.equal(sb.rowIsCanonicalHomeValue({ section: "Scenarios", subsection: "sell_home", label: "home_value" }), false);
  });

  test("the Scenarios copies of value, basis and sale price are retired duplicates", () => {
    for (const label of ["home_value", "home_basis", "home_sale_price"]) {
      assert.equal(sb.rowIsRetiredScenarioHomeDuplicate({ section: "Scenarios", subsection: "sell_home", label }), true, label);
    }
    assert.equal(sb.rowIsRetiredScenarioHomeDuplicate({ section: "Scenarios", subsection: "sell_home", label: "home_sale_year" }), false);
    assert.equal(sb.rowIsRetiredScenarioHomeDuplicate({ section: "Other Assets", subsection: "Home", label: "home_value" }), false);
  });
});

describe("money-like scenario labels", () => {
  for (const label of ["home_basis", "sale_proceeds", "estimated_taxes", "section_121_exclusion_mfj"]) {
    test(`${label} is shown as dollars without a units column`, () => {
      assert.equal(sb.valueKind({ section: "Scenarios", label, units: "", schema: {} }), "currency");
    });
  }

  test("a year or integer type stays a plain number", () => {
    assert.equal(sb.valueKind({ label: "home_sale_value_year", units: "", schema: { type: "year" } }), "number");
    assert.equal(sb.valueKind({ label: "tax_lots", units: "", schema: { type: "integer" } }), "number");
  });
});

test("Build Impact's model-used panel names the current home value", () => {
  const html = sb.modelHeardHtml({ model_heard_assumptions: { home_and_property_tax: { current_home_value: 650000 } } });
  assert.match(html, /Current Home Value is \$650,000/);
});

// Was a source grep in tests/test_large_discretionary_clean_ui_functional.py.
test("home-sale assumptions route to Scenarios, not Economic & Tax Assumptions", () => {
  const row = { row_index: 5, section: "Model Constants", subsection: "home_sale", label: "home_sale_year", value: "2035", editable: true };
  const econ = { row_index: 6, section: "Economic Assumptions", subsection: "Inflation", label: "inflation_rate", value: "2.5%", editable: true };
  sb.window.rows = [row, econ];
  assert.ok(Array.from(sb.rawRowsForStep("scenarios")).some((r) => r.row_index === 5));
  const econRows = Array.from(sb.rawRowsForStep("economic_tax_assumptions")).map((r) => r.row_index);
  assert.ok(!econRows.includes(5));
  assert.ok(econRows.includes(6));
});
