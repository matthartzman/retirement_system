// The Mortgage page's real-estate tax fields show plain labels (dashboard_decomp_labels.js humanLabel), run
// through the dashboard sandbox. Replaces the source greps in tests/test_mortgage_re_tax_ui_functional.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const mortgageRow = (label) => ({ section: "Cashflow", subsection: "Mortgage", label });

test("the two real-estate tax fields have plain labels on the Mortgage page", () => {
  assert.equal(sb.humanLabel("annual_real_estate_taxes", mortgageRow("annual_real_estate_taxes")), "Annual Real Estate Taxes");
  assert.equal(sb.humanLabel("real_estate_tax_annual_adjustment_pct", mortgageRow("real_estate_tax_annual_adjustment_pct")),
    "Annual RE Tax Adjustment");
});
