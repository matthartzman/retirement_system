// Left-nav status vocabulary (R1214-UX-06, W3-03): every badge kind has text a screen reader announces, the words are
// the same everywhere, and the over-budget warning is no longer hidden by an Edited step.
import { test, describe, before } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

let sb;
before(() => { sb = loadDashboardSandbox(); });

const spoken = (html) => [...html.matchAll(/<span class="sr-only">([^<]*)<\/span>/g)].map((m) => m[1]);

describe("stepBadgeHtml", () => {
  test("missing fields are spoken as a sentence, not a bare number", () => {
    assert.deepEqual(spoken(sb.stepBadgeHtml({ missing: 3 })), ["3 required fields missing"]);
    assert.deepEqual(spoken(sb.stepBadgeHtml({ missing: 1 })), ["1 required field missing"]);
    assert.match(sb.stepBadgeHtml({ missing: 3 }), /<span aria-hidden="true">3<\/span>/);
  });

  test("each state has its own visible word and spoken text", () => {
    const cases = [
      [{ edited: 1 }, "Edited", "Edited: unsaved changes on this page"],
      [{ stale: true }, "Out of date", "Out of date: build again to refresh the reports"],
      [{ ok: 2 }, "OK", "All required fields are complete"],
    ];
    for (const [state, shown, said] of cases) {
      const html = sb.stepBadgeHtml(state);
      assert.match(html, new RegExp(`<span aria-hidden="true">${shown}</span>`));
      assert.deepEqual(spoken(html), [said]);
    }
  });

  test("the state badge is the first that applies: missing beats edited beats out of date beats OK", () => {
    assert.deepEqual(spoken(sb.stepBadgeHtml({ missing: 2, edited: 1, stale: true, ok: 1 })), ["2 required fields missing"]);
    assert.deepEqual(spoken(sb.stepBadgeHtml({ edited: 1, stale: true, ok: 1 })), ["Edited: unsaved changes on this page"]);
    assert.deepEqual(spoken(sb.stepBadgeHtml({ stale: true, ok: 1 })), ["Out of date: build again to refresh the reports"]);
    assert.equal(sb.stepBadgeHtml({}), "");
  });

  test("over budget is added to the state badge, so an Edited step still shows it", () => {
    const html = sb.stepBadgeHtml({ edited: 1, overBudget: true });
    assert.deepEqual(spoken(html), ["Edited: unsaved changes on this page",
      "Over budget: annualized spending is more than 3% over the annual budget"]);
    assert.match(html, /nav-badge--warn[^>]*title="Annualized spending/);
  });
});

describe("group header", () => {
  test("a group's missing count is spoken with its unit", () => {
    assert.deepEqual(spoken(sb.missingBadgeHtml(4)), ["4 required fields missing"]);
    assert.equal(sb.missingBadgeHtml(0), "");
  });
});

describe("rendered nav", () => {
  test("a step button carries the badge text and keeps the Needs your action tag after it", () => {
    const box = { innerHTML: "", classList: { toggle() {}, add() {}, remove() {} } };
    const stub = sb.document.getElementById;
    sb.document.getElementById = (id) => (id === "steps" ? box : stub(id));
    sb.window.attention = { badge: (ids) => (ids.length === 1 && ids[0] === "actual_spending"
      ? `<span class="nav-badge nav-badge--warn"><span class="sr-only">Needs your action: x</span></span>` : ""), list: () => "" };
    sb.window.planLoaded = true;
    sb.window.activeStep = "start";
    sb.renderSteps();
    const html = box.innerHTML;
    assert.match(html, /data-step-id="actual_spending"[\s\S]*?Needs your action: x/);
    assert.doesNotMatch(html, /class="badge warn">Stale</);
    assert.doesNotMatch(html, /<span class="badge bad">\d+<\/span>/, "no bare number badge is left");
  });
});
