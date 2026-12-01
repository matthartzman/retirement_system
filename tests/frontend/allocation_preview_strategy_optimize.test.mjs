// Ticket 323 / Phase 5: requestAllocationPreview() and its completion guard
// gate on activeStep === "allocation_assets" || "distribution_strategy". Both
// of those ids now redirect to strategy_optimize (see SECTION_REDIRECTS in
// navigation.js) -- activeStep can never actually equal either of them any
// more once a plan is loaded and the reader navigates there. Left unfixed,
// the preview would silently never fire on the redesigned nav: the request
// guard returns early, and even a preview started before the redesign landed
// would find its own completion guard false and drop the result on the
// floor.
//
// distribution_strategy is retired outright in this commit (renderMain's
// branch for it and renderDistributionStrategy() are both deleted), so this
// is not "add a third accepted value" -- allocation_assets and
// distribution_strategy are both replaced by strategy_optimize, the only id
// the allocation panel is ever actually shown under now.

import { test, describe, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sandbox = loadDashboardSandbox();

beforeEach(() => {
  sandbox.window.planLoaded = true;
  sandbox.window.allocationPreview = null;
  sandbox.window.allocationPreviewKey = "";
  sandbox.window.allocationPreviewLoading = false;
  sandbox.window.allocationPreviewSeq = 0;
  sandbox.window.rows = [];
  sandbox.api = async () => ({ success: true, target: {} });
});

describe("requestAllocationPreview() fires on the screen that actually hosts the panel", () => {
  test("fires when activeStep is strategy_optimize", () => {
    sandbox.window.activeStep = "strategy_optimize";
    let called = false;
    sandbox.api = async (...args) => {
      called = true;
      return { success: true, target: {} };
    };
    sandbox.requestAllocationPreview();
    assert.ok(called, "the preview request never fired on strategy_optimize");
  });

  test("does not fire on an unrelated step", () => {
    sandbox.window.activeStep = "holdings";
    let called = false;
    sandbox.api = async () => {
      called = true;
      return { success: true };
    };
    sandbox.requestAllocationPreview();
    assert.ok(!called, "the preview request fired on a step that doesn't host the panel");
  });

  test("the retired legacy ids no longer trigger it -- they never reach activeStep any more", () => {
    for (const legacy of ["allocation_assets", "distribution_strategy"]) {
      sandbox.window.activeStep = legacy;
      let called = false;
      sandbox.api = async () => {
        called = true;
        return { success: true };
      };
      sandbox.requestAllocationPreview();
      assert.ok(
        !called,
        `${legacy} still triggers the preview directly -- it must go through strategy_optimize now`,
      );
    }
  });
});

// Was tests/test_allocation_optimizer_preview_ui_functional.py (source text; W4-04): in a computed allocation
// mode the asset-class table shows the optimizer's targets beside the target the build will use, and asks for a
// preview; in user-target mode it shows the user's own targets.
describe("the asset-class selection table follows the allocation mode", () => {
  const rows = (mode) => [
    { row_index: 1, section: "Asset Allocation Policy", subsection: "Global", label: "allocation_selection_mode", value: mode, units: "", editable: true, schema: { type: "text" } },
    { row_index: 2, section: "Asset Allocation Policy", subsection: "US Large Cap", label: "target_pct", value: "40", units: "%", editable: true, schema: { type: "text" } },
  ];
  test("optimizer mode: Computed Optimizer Target % and Active Target Used %, and a preview is requested", () => {
    sandbox.window.rows = rows("optimizer_recommendation");
    const timers = [];
    sandbox.setTimeout = (fn) => timers.push(fn);
    const html = sandbox.renderAssetClassSelectionTable();
    assert.match(html, /<th>Computed Optimizer Target %<\/th><th>Active Target Used %<\/th>/);
    assert.ok(timers.includes(sandbox.requestAllocationPreview), "the table schedules the optimizer preview");
  });
  test("user-target mode: the user's own targets, no preview", () => {
    sandbox.window.rows = rows("user_target");
    const timers = [];
    sandbox.setTimeout = (fn) => timers.push(fn);
    const html = sandbox.renderAssetClassSelectionTable();
    assert.match(html, /<th>User Target %<\/th>/);
    assert.doesNotMatch(html, /Computed Optimizer Target %/);
    assert.equal(timers.length, 0);
  });
});

// Was the frontend half of tests/test_allocation_ui_backfill_functional.py (source text; W4-04): the Allocation
// Mode panel always renders its mode buttons, never an empty field group, and they are disabled (not missing)
// until the plan has the mode row.
describe("the Allocation Mode panel", () => {
  const modeRow = { row_index: 1, section: "Asset Allocation Policy", subsection: "Global", label: "allocation_selection_mode", value: "user_target", units: "", editable: true, schema: { type: "text" } };
  test("offers each mode as a button, the active one primary", () => {
    sandbox.window.rows = [modeRow];
    const html = sandbox.allocationModeHtml();
    const buttons = [...html.matchAll(/<button class="btn ([a-z]*)" type="button" data-on-click="setAllocationSelectionMode\('([a-z_]+)'\)"( disabled)?>([^<]+)</g)];
    assert.deepEqual(buttons.map((b) => b[2]), ["user_target", "optimizer_recommendation", "max_sharpe", "tangency", "real_loss_aware"]);
    assert.equal(buttons[0][1], "primary");
    assert.equal(buttons[0][4], "Use user-specified allocation");
    assert.equal(buttons[1][4], "Use allocation optimizer recommendation");
    assert.ok(buttons.every((b) => !b[3]), "enabled when the plan has the mode row");
    assert.doesNotMatch(html, /No fields in this step/);
  });
  test("an older plan without the mode row still gets the buttons, disabled", () => {
    sandbox.window.rows = [];
    const html = sandbox.allocationModeHtml();
    assert.equal([...html.matchAll(/data-on-click="setAllocationSelectionMode\('[a-z_]+'\)" disabled>/g)].length, 5);
    assert.doesNotMatch(html, /No fields in this step/);
  });
});
