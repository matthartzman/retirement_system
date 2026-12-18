// Item #330: help prose that names an auto-off feature is listed in FEATURE_PROSE, and the panel
// drops it while that feature is off. Each listed text must still occur in the registry exactly as
// written, or an edit to the prose would leave the feature named on a screen while it is off.
import { test } from "node:test";
import assert from "node:assert/strict";

globalThis.window = globalThis.window || {};
const reg = await import("../../frontend/js/help_registry.js");
const fp = await import("../../frontend/js/help_feature_prose.js");
const pages = JSON.stringify([reg.HELP_PAGES, reg.HELP_SECTIONS]);
const AUTO_OFF = ["spending_tracker_ytd", "education_funding_529", "equity_compensation", "rental_property_income"];

test("every listed text occurs in the registry, under an auto-off feature", () => {
  for (const [key, texts] of Object.entries(fp.FEATURE_PROSE)) {
    assert.ok(AUTO_OFF.includes(key), `${key} is not an auto-off feature`);
    for (const t of texts) assert.ok(pages.includes(JSON.stringify(t).slice(1, -1)), `${key}: "${t}" is not in the help registry`);
  }
  for (const [term, key] of Object.entries(fp.FEATURE_TERMS)) {
    assert.ok(reg.GLOSSARY[term], term);
    assert.ok(AUTO_OFF.includes(key), key);
  }
});

// featureHiddenWhileOff reads the served taxonomy and the plan's switches (page globals).
function featuresOff(...off) {
  const modules = Object.fromEntries(AUTO_OFF.map((k) => [k, { name: k, auto_off_without_data: true }]));
  globalThis.planModuleTaxonomy = () => ({ modules });
  globalThis.optionalFunctionEnabled = (k) => !off.includes(k);
}

test("a feature's text is dropped only while it is hidden", () => {
  const assets = reg.HELP_PAGES.assets_special.whatFor;
  featuresOff();
  assert.equal(fp.withoutHiddenFeatures(assets), assets);
  featuresOff("equity_compensation", "education_funding_529");
  const out = fp.withoutHiddenFeatures(assets);
  assert.doesNotMatch(out, /529|equity compensation/i);
  assert.match(out, /HSA, DAF, collectibles/);
  const html = reg.pageHelpHtml("assets_special");
  assert.doesNotMatch(html, /529|Equity compensation/i);
  featuresOff("spending_tracker_ytd");
  assert.doesNotMatch(reg.pageHelpHtml("spending_core"), /Actual Spending/);
  assert.doesNotMatch(reg.pageHelpHtml("year_end"), /Actual Spending/);
  delete globalThis.planModuleTaxonomy;
  delete globalThis.optionalFunctionEnabled;
});
