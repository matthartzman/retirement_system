// Stale reports say why: the plan data changed, the app's calculations were updated, or both.
// The preflight sends ``stale_because``; planStaleReason() turns it into the words on the banner and the Build page.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);
const reason = (because) => {
  run(`buildPreflight = ${JSON.stringify(because === undefined ? null : { stale_because: because })};`);
  return sb.planStaleReason();
};

describe("demo plan note on the welcome page", () => {
  test("says plainly where you are and how to leave, with no template code showing", () => {
    run("demoModeActive = true;");
    const html = sb.renderWelcome();
    run("demoModeActive = false;");
    const note = html.match(/<div class="section-note"[^>]*start\.demo_plan[^>]*>.*?<\/div>/s)?.[0] || "";
    assert.match(note, /You are viewing the demo plan/);
    assert.match(note, /Click <b>Open Current Plan<\/b>/);
    assert.ok(!html.includes("${"), "a code fragment is showing in the page");
  });
});

describe("planStaleReason", () => {
  test("a plan change names the plan, not the app", () => {
    const r = reason({ plan: true, app: false });
    assert.match(r.title, /^Plan data changed/);
    assert.doesNotMatch(r.detail, /calculation/);
  });

  test("an app update says the plan data did not change", () => {
    const r = reason({ plan: false, app: true });
    assert.match(r.title, /^App updated/);
    assert.match(r.detail, /your plan data did not/);
  });

  test("both changed says both", () => {
    const r = reason({ plan: true, app: true });
    assert.match(r.title, /Plan data and app changed/);
  });

  test("no preflight yet falls back to the plan wording", () => {
    assert.match(reason(undefined).title, /^Plan data changed/);
    assert.match(reason({}).title, /^Plan data changed/);
  });

  test("the banner shows the reason", () => {
    const el = { className: "", innerHTML: "" };
    const getById = sb.document.getElementById;
    sb.document.getElementById = (id) => (id === "planStateBanner" ? el : null);
    run("planLoaded = true; unsavedChangeCount = () => 0; overallStats = () => ({ missing: [] }); planStateArtifactsReady = () => true; planStateFresh = () => false;");
    run('buildPreflight = { stale_because: { plan: false, app: true } };');
    sb.updatePlanStateBanner();
    sb.document.getElementById = getById;
    assert.match(el.innerHTML, /calculation code changed/);
    assert.doesNotMatch(el.innerHTML, /plan changed after the last build/i);
  });
});
