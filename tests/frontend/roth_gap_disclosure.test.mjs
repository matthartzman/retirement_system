// Ticket 289: the Roth Conversion page discloses two guide levers the engine does not model (how conversion
// taxes are paid; asset-location-aware conversion order), above the policy controls, and only while neither
// lever has a plan row. Rendered for real through the dashboard sandbox; replaces the source greps in
// tests/test_roth_guide_helper_text_and_gap_disclosure_regression.py.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const row = (label, value, id) => ({ section: "Roth Conversion", subsection: "", label, value, units: "", row_id: id,
  notes: "", editable: true, format: "text" });
const NOTE = "Not modeled: how conversion taxes are paid, or asset-location-aware conversion order.";

function render(extra = []) {
  sb.window.rows = [row("roth_conversion_policy", "none", 1), row("max_conversion_years", "5", 2), ...extra];
  return String(sb.renderRothConversion());
}

test("the gap note is shown above the conversion policy controls", () => {
  const html = render();
  const note = html.indexOf(NOTE);
  assert.ok(note >= 0, "the disclosure is missing");
  assert.ok(note < html.indexOf('data-help-section="roth_conversion.policy"'), "the disclosure must precede the controls");
});

for (const label of ["roth_conversion_tax_source", "roth_conversion_asset_location_aware"]) {
  test(`the gap note removes itself once the plan has a ${label} row`, () => {
    assert.equal(render([row(label, "x", 3)]).includes(NOTE), false);
  });
}
