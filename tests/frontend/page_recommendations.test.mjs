// Page recommendations (page_recommendations_v1). Replaces tests/test_page_recommendations_functional.py,
// which grepped for the function names and checked that the recommendations file never names
// editValue/saveAll/runBuild. Here the real functions run in the vm sandbox: each page asks its own
// engine, the panel is labelled as suggestions only and links each item to its source field, and
// producing recommendations never edits, saves or builds.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

function setup() {
  const sb = loadDashboardSandbox();
  vm.runInContext("planLoaded = true;", sb);
  const sideEffects = [];
  for (const name of ["editValue", "saveAll", "runBuild", "api"]) sb[name] = (...a) => sideEffects.push([name, ...a]);
  return { sb, sideEffects };
}

describe("pageRecommendationsForStep", () => {
  const ENGINES = {
    roth_conversion: "rothPageRecommendations",
    allocation_assets: "allocationPageRecommendations",
    allocation_policy: "allocationPageRecommendations",
    spending_core: "spendingPageRecommendations",
    income_retirement: "socialSecurityPageRecommendations",
  };
  for (const [step, engine] of Object.entries(ENGINES)) {
    test(`${step} asks ${engine}`, () => {
      const { sb } = setup();
      for (const name of new Set(Object.values(ENGINES))) sb[name] = () => [{ from: name }];
      assert.deepEqual(JSON.parse(JSON.stringify(sb.pageRecommendationsForStep(step))), [{ from: engine }]);
    });
  }

  test("other pages, and a page with no plan loaded, get none", () => {
    const { sb } = setup();
    assert.equal(sb.pageRecommendationsForStep("household_people").length, 0);
    vm.runInContext("planLoaded = false;", sb);
    assert.equal(sb.pageRecommendationsForStep("roth_conversion").length, 0);
  });

  test("an engine error becomes a visible 'Recommendations unavailable' item", () => {
    const { sb } = setup();
    sb.rothPageRecommendations = () => {
      throw new Error("bad value");
    };
    const [item] = sb.pageRecommendationsForStep("roth_conversion");
    assert.equal(item.title, "Recommendations unavailable");
    assert.equal(item.impact, "bad value");
  });

  test("a plan with no Roth policy is told to choose one, and nothing is edited, saved or built", () => {
    const { sb, sideEffects } = setup();
    sb.recFindStepRow = () => null;
    const items = sb.pageRecommendationsForStep("roth_conversion");
    assert.ok(items.some((i) => i.title === "Choose a Roth conversion policy"));
    for (const step of ["allocation_assets", "spending_core", "income_retirement"]) sb.pageRecommendationsForStep(step);
    assert.deepEqual(sideEffects, []);
  });
});

describe("pageRecommendationsHtml", () => {
  test("labels the panel as suggestions only and links each item to its source field", () => {
    const { sb } = setup();
    sb.rothPageRecommendations = () => [
      { level: "warn", title: "Review the bracket", body: "Check it.", stepId: "roth_conversion", row: { row_index: 42 }, actionLabel: "Review" },
    ];
    const html = sb.pageRecommendationsHtml("roth_conversion");
    assert.match(html, /^<details class="page-recommendations" data-contract="page_recommendations_v1">/);
    assert.match(html, /Suggestions only; nothing changes automatically\./);
    assert.match(html, /Suggested reviews before the next build \(1\)/);
    assert.match(html, /class="btn tiny recommendation-source-jump"[^>]*data-on-click="jumpRecommendationSource\('roth_conversion',42\)">Review</);
  });

  test("is empty when there is nothing to suggest", () => {
    const { sb } = setup();
    assert.equal(sb.pageRecommendationsHtml("household_people"), "");
  });
});
