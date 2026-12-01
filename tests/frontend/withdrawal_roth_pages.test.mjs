// Withdrawal and Roth pages. Replaces the frontend half of tests/test_withdrawal_roth_ui_cleanup.py,
// which grepped dashboard.js. The real functions run in the vm sandbox.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

describe("Withdrawal Strategy page", () => {
  test("shows the Withdrawal Policy rows but not the Roth conversion ones", () => {
    sb.window.rows = [
      { row_index: 1, section: "Withdrawal Policy", subsection: "Order", label: "withdrawal_order_mode", editable: true },
      { row_index: 2, section: "Withdrawal Policy", subsection: "roth_conversion", label: "roth_conversion_policy", editable: true },
      { row_index: 3, section: "Household", subsection: "", label: "member_1_name", editable: true },
    ];
    assert.deepEqual(Array.from(sb.rawRowsForStep("withdrawal_strategy")).map((r) => r.row_index), [1]);
  });

  test("states the account-type order as fixed and read-only, without asking the server", () => {
    const calls = [];
    sb.api = async (...a) => calls.push(a);
    const html = sb.renderWithdrawalOrderTable();
    const cascade = vm.runInContext("FIXED_WITHDRAWAL_CASCADE_DESCRIPTION", sb);
    assert.match(html, /<summary>Withdrawal order /);
    assert.ok(html.includes(`<b>Account-type order is fixed (not user-configurable):</b> ${cascade.replace(/&/g, "&amp;")}.`));
    assert.doesNotMatch(html, /<select|<input/);
    assert.deepEqual(calls, []);
  });
});

describe("Roth Conversion page", () => {
  test("groups fields in collapsible roth-section disclosures", () => {
    sb.rothCompactFieldsHtml = () => "<i>fields</i>";
    const html = sb.renderRothRows("Engine settings", "How the optimizer weighs outcomes.", [{ label: "roth_tax_discount_rate" }]);
    assert.match(html, /^<details class="roth-section"><summary>Engine settings<\/summary>/);
    assert.match(html, /How the optimizer weighs outcomes\./);
  });

  test("the engine group lists the conversion window and weights, not the legacy IRMAA base rows", () => {
    const groups = JSON.parse(
      vm.runInContext(
        "JSON.stringify([...ROTH_PRIMARY_LABELS, ...ROTH_IRMAA_LABELS, ...ROTH_ENGINE_LABELS, ...ROTH_LEGACY_LABELS, ...ROTH_WINDOW_LABELS])",
        sb,
      ),
    );
    const engine = JSON.parse(vm.runInContext("JSON.stringify(ROTH_ENGINE_LABELS)", sb));
    assert.ok(engine.includes("roth_conv_window_end_offset"));
    for (const legacy of ["irmaa_annual_inflator", "irmaa_tier2_mfj_base_year"]) assert.ok(!groups.includes(legacy), legacy);
  });
});

// Was tests/test_roth_user_ui_render_fix.py (a source grep of the Roth page).
describe("Roth Conversion page rows and choices", () => {
  test("the page takes Withdrawal Policy and Model Constants Roth rows, matching subsection names case-insensitively", () => {
    sb.window.rows = [
      { row_index: 1, section: "Withdrawal Policy", subsection: "Roth Conversion", label: "roth_conversion_policy", editable: true },
      { row_index: 2, section: "Model Constants", subsection: "roth_conversion", label: "roth_tax_discount_rate", editable: true },
      { row_index: 3, section: "Model Constants", subsection: "IRMAA", label: "irmaa_annual_inflator", editable: true },
    ];
    const ids = Array.from(sb.rawRowsForStep("roth_conversion")).map((r) => r.row_index);
    assert.ok(ids.includes(1) && ids.includes(2), JSON.stringify(ids));
    assert.ok(!ids.includes(3), "the retired IRMAA inflator is not shown");
  });

  test("the bracket strategy pull-down offers PHASE_VARYING", () => {
    const opts = Array.from(sb.choiceOptions({ label: "roth_bracket_strategy", units: "choice", schema: { type: "choice" } })).map((o) => sb.choiceValue(o));
    assert.ok(opts.includes("PHASE_VARYING"), JSON.stringify(opts));
  });

  test("the phase bracket fields sit with the primary Roth controls; IRMAA and legacy groups are as designed", () => {
    const get = (name) => JSON.parse(vm.runInContext(`JSON.stringify(${name})`, sb));
    const primary = get("ROTH_PRIMARY_LABELS");
    for (const l of ["roth_phase_first_bracket_rate", "roth_phase_second_bracket_rate", "roth_phase_third_bracket_rate", "roth_phase_count"]) {
      assert.ok(primary.includes(l), l);
    }
    assert.deepEqual(get("ROTH_IRMAA_LABELS"), ["irmaa_guardrail_mode", "roth_irmaa_target_tier", "roth_irmaa_headroom_usage_pct"]);
    assert.deepEqual(get("ROTH_LEGACY_LABELS").slice(0, 3), ["roth_objective_mode", "estate_tax_objective_mode", "legacy_objective_mode"]);
  });
});
