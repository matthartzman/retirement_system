// Controls that decide what else matters come first, and only the relevant follow-up fields are shown.
// Replaces tests/test_ui_dependency_ordering_functional.py (a source grep). Its other checks already
// run elsewhere: the special_strategies redirect (strategy_section_redirects.test.mjs), declared HELOC
// gates (feature_gated_note_off_states.test.mjs, strategy_section_lazy_body.test.mjs), the Monte Carlo
// engine toggle (mc_engine_toggle.test.mjs) and the HSA "Start here" help (help_panel_follow_focus.test.mjs).
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

describe("Roth conversion: the policy decides which strategy fields show", () => {
  const sb = loadDashboardSandbox();
  vm.runInContext('searchText = "";', sb);
  const groups = [];
  sb.orderedRowsByLabel = (labels) => (groups.push(Array.from(labels)), []);
  sb.irmaaModeValue = () => "";
  const strategyFor = (policy) => {
    groups.length = 0;
    sb.rothPolicyValue = () => policy;
    try {
      sb.renderRothConversion();
    } catch (_e) {
      // Rendering past the field groups needs more of the page; the groups are already recorded.
    }
    return groups[1]; // [0] is the policy control itself
  };

  test("the policy control is asked for first", () => {
    strategyFor("fixed_dollar");
    assert.deepEqual(groups[0], ["roth_conversion_policy"]);
  });

  test("fixed dollar leads with the annual amount", () => {
    assert.equal(strategyFor("fixed_dollar")[0], "roth_fixed_annual_amount");
  });

  test("bracket fill leads with the bracket strategy and target rate", () => {
    assert.deepEqual(strategyFor("fill_to_bracket").slice(0, 2), ["roth_bracket_strategy", "roth_target_bracket_rate"]);
  });

  test("the optimizer shows the bracket fields but not the legacy objective", () => {
    const fields = strategyFor("optimizer");
    assert.equal(fields[0], "roth_bracket_strategy");
    assert.ok(!fields.includes("roth_objective_mode"));
  });

  test("no conversions shows only the conversion window", () => {
    assert.deepEqual(strategyFor("none"), ["max_conversion_years"]);
  });
});

test("the Admin editor ranks mode and policy controls before their dependents", () => {
  const file = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js", "settings_renderer.js");
  const sandbox = { window: {}, document: { getElementById: () => null, querySelectorAll: () => [], addEventListener() {} }, console };
  sandbox.window = sandbox;
  vm.createContext(sandbox);
  vm.runInContext(fs.readFileSync(file, "utf8"), sandbox);
  const rank = (k) => sandbox.adminDependencyRank(k);
  assert.equal(rank("mc_engine_mode"), "00");
  assert.equal(rank("roth_conversion_policy"), "00");
  assert.ok(rank("withdrawal_method") < rank("roth_target_bracket_rate"));
  assert.ok(rank("roth_target_bracket_rate") < rank("max_conversion_years"));
});
