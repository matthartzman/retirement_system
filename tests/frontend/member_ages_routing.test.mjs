// Per-member RMD start age and Social Security claim age are reachable on guided pages, once each.
// Replaces the frontend half of tests/test_rmd_ss_claim_age_dedup_regression.py (a source grep). The
// real routing and the People table run in the vm sandbox.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const ROWS = [
  { row_index: 1, section: "Model Constants", subsection: "Retirement", label: "member_1_rmd_start_age", value: "75", editable: true },
  { row_index: 2, section: "Model Constants", subsection: "Retirement", label: "member_2_rmd_start_age", value: "73", editable: true },
  { row_index: 3, section: "Social Security", subsection: "Member 1", label: "claim_age", value: "70", editable: true },
  { row_index: 4, section: "Household", subsection: "", label: "member_1_name", value: "Alex Example", editable: true },
];
const ids = (step) => Array.from(sb.rawRowsForStep(step)).map((r) => r.row_index);

test("RMD start ages are not on Economic & Tax Assumptions", () => {
  sb.window.rows = ROWS;
  for (const i of [1, 2]) assert.ok(!ids("economic_tax_assumptions").includes(i), `row ${i}`);
});

test("the claim age is on Income & Social Security", () => {
  sb.window.rows = ROWS;
  assert.ok(ids("income_retirement").includes(3));
});

test("the People table has an RMD start age column", () => {
  sb.window.rows = ROWS;
  const html = sb.renderHouseholdPeople();
  assert.match(html, /<th title="Age Required Minimum Distributions begin \(SECURE 2\.0\)">RMD start age<\/th>/);
});
