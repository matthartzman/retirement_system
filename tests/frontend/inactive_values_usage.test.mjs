// Inactive values (was tests/test_active_input_visibility_functional.py, a source-text test; W4-04): a saved value
// the next build will not use says why, what would activate it and what it would change, and the page lists it
// in the Inactive values panel. Real rowBuildUsageState() / inactiveValuesPanel() in the vm sandbox.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);
let next = 100;
const row = (section, subsection, label, value) =>
  ({ row_index: next++, section, subsection, label, value, units: "", editable: true, schema: { type: "text" } });

function setRows(list) {
  sb.__rows = list;
  run("rows.length = 0; for (const r of __rows) rows.push(r); dirty.clear();");
}
beforeEach(() => setRows([]));

test("a zero Social Security PIA is inactive: the build uses the benefit table's age-67 entry", () => {
  const pia = row("Social Security", "Member_1", "monthly_pia_at_fra_today_dollars", "0");
  setRows([pia]);
  const st = sb.rowBuildUsageState(pia);
  assert.equal(st.active, false);
  assert.match(st.reason, /Monthly at FRA\/PIA is blank or zero/);
  assert.match(st.reason, /the build uses the age-67 \(Full Retirement Age\) entry from this person's benefit table instead/);
  assert.equal(st.listAlways, true);
  pia.value = "2400";
  assert.notEqual(sb.rowBuildUsageState(pia).active, false, "a real PIA is used");
});

test("each mode explains why its dependent inputs are inactive and how to activate them", () => {
  const manual = row("Cashflow", "Spending", "core_spending_manual_growth_rate", "3");
  const mode = row("Cashflow", "Spending", "core_spending_growth_mode", "cpi");
  const homeSale = row("Other Assets", "Home", "home_sale_price", "900000");
  const hsaMode = row("HSA Policy", "Withdrawals", "hsa_withdrawal_mode", "spend_as_needed");
  const hsaPct = row("HSA Policy", "Withdrawals", "hsa_withdrawal_pct", "5");
  const allocMode = row("Asset Allocation Policy", "Global", "allocation_selection_mode", "optimizer_recommendation");
  const target = row("Asset Allocation Policy", "us_large_cap", "target_pct", "40");
  setRows([manual, mode, homeSale, hsaMode, hsaPct, allocMode, target]);
  const reason = (r) => sb.rowBuildUsageState(r).reason;
  assert.equal(reason(manual), "Core spending is set to CPI/general inflation mode.");
  assert.equal(sb.rowBuildUsageState(manual).activation, "Change Core Spending Increase Method to Manual spending increase override.");
  assert.equal(reason(homeSale), "No home sale year is active for the base plan.");
  assert.equal(reason(hsaPct), "HSA withdrawal mode is not annual percentage.");
  assert.match(reason(target), /^A computed allocation mode is selected/);
  assert.equal(sb.rowBuildUsageState(target).activation, "Choose Use user-specified allocation.");
  mode.value = "manual_override";
  assert.notEqual(sb.rowBuildUsageState(manual).active, false, "the manual rate is used once the mode asks for it");
});

test("the Inactive values panel lists each value with why, how to activate it and its likely effect", () => {
  const manual = row("Cashflow", "Spending", "core_spending_manual_growth_rate", "3");
  setRows([manual, row("Cashflow", "Spending", "core_spending_growth_mode", "cpi")]);
  run("planLoaded = true; inactiveRowsForStep = (id) => rows.filter((r) => r.label === 'core_spending_manual_growth_rate').map((r) => ({ row: r, state: rowBuildUsageState(r, id) }));");
  const html = sb.inactiveValuesPanel("spending_core");
  assert.match(html, /^<details class="inactive-values-panel"/);
  assert.match(html, /<summary>Inactive values: 1 saved value /);
  for (const head of ["Why inactive", "What would activate it", "Likely effect on impacts"]) assert.ok(html.includes(head), head);
  assert.ok(html.includes("Core spending is set to CPI/general inflation mode."));
  assert.match(html, /data-on-click="revealInactiveRow\(\d+\)"/);
  assert.equal(sb.inactiveValuesPanel("start"), "", "Welcome never shows the panel");
});
