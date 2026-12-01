// Scenarios page: templates, saved named scenario sets and the diff table. Replaces
// tests/test_scenario_templates_sets_functional.py, which grepped dashboard.js for the names.
// The real functions run in the vm sandbox with the plan rows, editValue and storage stubbed:
// a template or a saved set stages edits to existing fields (it never builds), and a saved set
// round-trips through local storage as a scenario_set_v1 record.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const SCENARIO_ROWS = {
  "High Inflation|inflation_override": { row_index: 11, key: "k11" },
  "Low Return|portfolio_return_override": { row_index: 12, key: "k12" },
  "Combined Stress Test|include_high_inflation": { row_index: 13, key: "k13" },
  "Combined Stress Test|include_low_return": { row_index: 14, key: "k14" },
};

function setup({ rows = SCENARIO_ROWS } = {}) {
  const sb = loadDashboardSandbox();
  const edits = [];
  const messages = [];
  const store = {};
  sb.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => {
      store[k] = String(v);
    },
    removeItem: (k) => delete store[k],
  };
  sb.scenarioFindRow = (subsection, label) => rows[`${subsection}|${label}`] || null;
  sb.editValue = (rowIndex, value) => edits.push([rowIndex, value]);
  sb.showMessage = (m) => messages.push(m);
  vm.runInContext("renderMain = () => {};", sb);
  return { sb, edits, messages, store };
}

describe("scenario templates", () => {
  test("offers the four starting templates", () => {
    const { sb } = setup();
    const titles = JSON.parse(vm.runInContext("JSON.stringify(SCENARIO_TEMPLATES.map((t) => t.title))", sb));
    for (const t of ["Conservative markets", "Spending pressure", "Retire later bridge", "Home-sale liquidity"]) {
      assert.ok(titles.includes(t), t);
    }
  });

  test("applying one stages edits to the existing scenario fields and says how many", () => {
    const { sb, edits, messages } = setup();
    sb.applyScenarioTemplate("conservative_markets");
    assert.deepEqual(edits, [
      [11, "4.50%"],
      [12, "4.00%"],
      [13, "TRUE"],
      [14, "TRUE"],
    ]);
    assert.deepEqual(messages, ["Conservative markets template applied to 4 scenario assumptions"]);
  });

  test("a field the plan does not have is reported, not invented", () => {
    const { sb, edits, messages } = setup({ rows: { "High Inflation|inflation_override": { row_index: 11 } } });
    sb.applyScenarioTemplate("conservative_markets");
    assert.deepEqual(edits, [[11, "4.50%"]]);
    assert.match(messages[0], /applied to 1 scenario assumption; 3 field\(s\) were not found\.$/);
  });
});

describe("saved named scenario sets", () => {
  test("Save current scenario set stores a scenario_set_v1 record under its key", async () => {
    const { sb, store, messages } = setup();
    sb.showInAppPrompt = async () => "  Stress mix ";
    sb.scenarioCurrentItems = () => [{ key: "k11", subsection: "High Inflation", label: "inflation_override", value: "4.50%" }];
    await sb.saveCurrentScenarioSet();
    const key = vm.runInContext("SCENARIO_SET_STORAGE_KEY", sb);
    assert.equal(key, "retirement.scenario_sets.v1");
    const sets = JSON.parse(store[key]);
    assert.equal(sets.length, 1);
    assert.equal(sets[0].schema, "scenario_set_v1");
    assert.equal(sets[0].name, "Stress mix");
    assert.equal(sets[0].items[0].value, "4.50%");
    assert.deepEqual(messages, ["Scenario set saved locally."]);
  });

  test("applying a saved set stages its values, matched by row key", async () => {
    const { sb, edits, messages } = setup();
    sb.showInAppPrompt = async () => "Stress mix";
    sb.scenarioCurrentItems = () => [{ key: "k12", subsection: "Low Return", label: "portfolio_return_override", value: "3.00%" }];
    await sb.saveCurrentScenarioSet();
    const [saved] = sb.scenarioStoredSets();
    sb.rawRowsForStep = () => [];
    sb.scenarioRowsForManagement = () => [SCENARIO_ROWS["Low Return|portfolio_return_override"]];
    sb.scenarioRowKey = (r) => r.key;
    sb.applySavedScenarioSet(saved.id);
    assert.deepEqual(edits, [[12, "3.00%"]]);
    assert.equal(messages.at(-1), 'Applied saved scenario set "Stress mix" to 1 assumption');
  });
});

describe("scenarioDiffTableHtml", () => {
  test("shows ten differences and counts the rest", () => {
    const { sb } = setup();
    const items = Array.from({ length: 12 }, (_, i) => ({ name: `Field ${i}`, current: "1", saved: "2" }));
    const html = sb.scenarioDiffTableHtml(items);
    assert.equal((html.match(/<tr><td>/g) || []).length, 10);
    assert.match(html, /\+2 additional differences\./);
  });

  test("says when there is nothing to compare", () => {
    const { sb } = setup();
    assert.equal(sb.scenarioDiffTableHtml([], "Nothing saved yet."), '<p class="small">Nothing saved yet.</p>');
  });
});

describe("the Scenario Change Sets panel", () => {
  test("groups templates, saved sets and current overrides under their own headings", () => {
    const { sb } = setup();
    sb.renderCurrentScenarioOverridesHtml = () => "";
    const html = sb.renderScenarioManagementPanel([]);
    assert.match(html, /<summary>Scenario templates<\/summary>/);
    assert.match(html, /<summary>Saved named scenario sets<\/summary>/);
    assert.match(html, /<summary>Current scenario overrides<\/summary>/);
    assert.match(html, /data-on-click="saveCurrentScenarioSet\(\)">Save current scenario set<\/button>/);
  });
});
