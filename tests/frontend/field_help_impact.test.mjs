// Field help (system review 2026-11-28, W2-02 follow-up): curated entries come from
// reference_src/field_help.json, anything else shows its own schema description, and the
// "likely impact" sentence depends on the kind of field, not on a generic paragraph.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sandbox = loadDashboardSandbox();
const { fieldGuidance, fieldLikelyImpact } = sandbox;
const row = (label, type, extra = {}) => ({ section: "Test", subsection: "", label, schema: { type }, ...extra });

describe("fieldGuidance", () => {
  test("a catalog field returns its curated entry", () => {
    const g = fieldGuidance(row("h_qcd_annual_amount", "currency"));
    assert.match(g.purpose, /charity/);
    assert.ok(g.impact && g.consider);
  });

  test("a field with no entry shows its own description and no made-up advice", () => {
    const g = fieldGuidance(row("not_a_catalog_field", "currency", { schema: { type: "currency", description: "Own words." } }));
    assert.equal(g.purpose, "Own words.");
    assert.equal(g.impact, "");
    assert.equal(g.consider, "");
  });
});

describe("fieldLikelyImpact", () => {
  const impact = (r) => fieldLikelyImpact(r, { impact: "", consider: "" });

  test("each kind of field gets its own sentence", () => {
    const seen = new Set([
      impact(row("annual_spending_amount", "currency")),
      impact(row("pension_income_amount", "currency")),
      impact(row("inflation_rate", "percent")),
      impact(row("qcd_enabled", "boolean")),
      impact(row("filing_status", "choice")),
      impact(row("separation_year", "year")),
    ]);
    assert.equal(seen.size, 6);
  });

  test("a cost says a higher amount leaves less money; income says more", () => {
    assert.match(impact(row("annual_spending_amount", "currency")), /less money/);
    assert.match(impact(row("pension_income_amount", "currency")), /more money/);
  });

  test("the curated impact and advice come first and last", () => {
    const text = fieldLikelyImpact(row("inflation_rate", "percent"), { impact: "FIRST.", consider: "LAST." });
    assert.ok(text.startsWith("FIRST. "));
    assert.ok(text.endsWith(" LAST."));
  });
});
