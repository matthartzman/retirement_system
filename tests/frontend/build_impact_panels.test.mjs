// Build Impact's two collapsible panels and the build overlay's percentage. Replaces
// tests/test_progress_and_impact_suggestions_functional.py, which grepped dashboard.js, index.html
// and dashboard.css. The real functions run in the vm sandbox; the CSS for the caret is not asserted.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const titles = (html) => [...html.matchAll(/<li><b>([^<]+)<\/b>/g)].map((m) => m[1]);

describe("Suggestions to improve the plan without lowering risk", () => {
  test("is a closed disclosure with its title in the summary", () => {
    const html = sb.buildImpactSuggestionsHtml({}, {}, {});
    assert.match(html, /^<details class="impact-suggestions collapsible-impact-section dynamic-suggestions-panel"[^>]*><summary class="collapsible-summary">/);
    assert.doesNotMatch(html.slice(0, html.indexOf(">")), /\bopen\b/);
    assert.match(html, /<span class="collapsible-title">Suggestions to improve the plan without lowering risk<\/span>/);
  });

  test("uses the current worst case as the floor when risk did not get worse", () => {
    const html = sb.buildImpactSuggestionsHtml({ terminal_nw_mc_p5: 900_000 }, { terminal_nw_mc_p5: 1_000_000 }, {});
    assert.equal(titles(html)[0], "Protect the current worst-case result");
    assert.match(html, /Use \$1,000,000 as a floor when testing tax or LCV improvements/);
  });

  test("puts recovering the worst case first when the build lowered it", () => {
    const html = sb.buildImpactSuggestionsHtml({ terminal_nw_mc_p5: 1_000_000 }, { terminal_nw_mc_p5: 900_000 }, {});
    assert.equal(titles(html)[0], "Recover worst-case ending wealth before optimizing LCV");
  });

  test("a tax increase suggests the tax levers, including LTCG harvesting limits", () => {
    const html = sb.buildImpactSuggestionsHtml({ npv_future_taxes: 100_000 }, { npv_future_taxes: 150_000 }, {});
    assert.ok(titles(html).includes("Look for tax-neutral or tax-lowering alternatives"));
    assert.match(html, /Test Roth conversion caps, LTCG harvesting limits, and taxable-gain budgets/);
  });

  test("shows at most six suggestions", () => {
    const before = { lcv: 2_000_000, npv_future_taxes: 100_000, terminal_nw_mc_p5: 1_000_000 };
    const after = { lcv: 1_900_000, npv_future_taxes: 150_000, terminal_nw_mc_p5: 900_000 };
    const summary = {
      model_heard_assumptions: { healthcare: { bridge_premium_today: 60_000 }, allocation: { selection_mode: "user_target" } },
    };
    const html = sb.buildImpactSuggestionsHtml(before, after, summary);
    assert.equal(titles(html).length, 6);
    assert.match(html, /6 dynamic tests/);
  });
});

describe("What the model used in this build", () => {
  test("is left out when the build reported nothing", () => {
    assert.equal(sb.modelHeardHtml({ model_heard_assumptions: {} }), "");
  });

  test("is a closed disclosure that lists plain-English checks", () => {
    const html = sb.modelHeardHtml({ model_heard_assumptions: { plan_years: 40 } });
    assert.match(html, /The model projected the plan over 40/);
    assert.match(html, /^<details class="impact-suggestions model-used-panel collapsible-impact-section"[^>]*><summary/);
    assert.doesNotMatch(html.slice(0, html.indexOf(">")), /\bopen\b/);
    assert.match(html, /<span class="collapsible-title">What the model used in this build<\/span>/);
    assert.match(html, /Plain-English checks for assumptions/);
  });
});

describe("build overlay percentage", () => {
  function overlayStub() {
    const classes = new Set();
    const els = {
      buildOverlay: { classList: { add: (...c) => c.forEach((x) => classes.add(x)), remove: (...c) => c.forEach((x) => classes.delete(x)) } },
      buildOverlayTitle: { textContent: "" },
      buildOverlayBar: { style: { width: "17%" } },
      buildOverlayPct: { textContent: "" },
    };
    sb.document.getElementById = (id) => els[id] || null;
    return { els, classes };
  }

  test("a number sets the bar; the label says the build is working, not a looping guess", () => {
    const { els, classes } = overlayStub();
    sb.updateBuildOverlay("Building workbook", "", 42);
    assert.equal(els.buildOverlayBar.style.width, "42%");
    assert.equal(els.buildOverlayPct.textContent, "Working…");
    assert.equal(classes.has("waiting"), false);
  });

  for (const pct of ["waiting", "indeterminate", null]) {
    test(`${pct} leaves the bar where it was and marks the overlay as waiting`, () => {
      const { els, classes } = overlayStub();
      sb.updateBuildOverlay("Building workbook", "", pct);
      assert.equal(els.buildOverlayBar.style.width, "17%");
      assert.equal(classes.has("waiting"), true);
    });
  }
});
