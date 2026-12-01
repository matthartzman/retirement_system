// W2-08 step 3 (system review 2026-11-28): every table that can be empty says in one sentence what fills it and
// offers the one action that does. Runs the real render functions in the load_dashboard.mjs vm sandbox.
import { test } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

// One empty-state block: a sentence and exactly one button.
function assertEmptyState(html, sentence, label, action) {
  const block = html.match(/<div class="empty-state" data-kind="state">([\s\S]*?)<\/div>/);
  assert.ok(block, `no empty state in: ${html.slice(0, 200)}`);
  assert.match(block[1], sentence);
  const buttons = [...block[1].matchAll(/<button [^>]*>([^<]*)<\/button>/g)];
  assert.equal(buttons.length, 1, "one action");
  assert.equal(buttons[0][1], label);
  assert.ok(buttons[0][0].includes(action), `${buttons[0][0]} should carry ${action}`);
}

test("emptyStateHtml escapes the sentence and label, and the action is optional", () => {
  const html = sb.emptyStateHtml("Nothing <here> yet.", { label: "Add A & B", attrs: 'data-on-click="x()"' });
  assert.equal(
    html,
    '<div class="empty-state" data-kind="state"><p>Nothing &lt;here&gt; yet.</p><button class="btn" type="button" data-on-click="x()">Add A &amp; B</button></div>',
  );
  assert.equal(sb.emptyStateHtml("Just a sentence."), '<div class="empty-state" data-kind="state"><p>Just a sentence.</p></div>');
});

test("supplemental tables: reserve, forced conversions, sale split and residency each offer their add action", () => {
  assertEmptyState(sb.renderLiquidityBuffers(), /no cash reserve/, "Add the first reserve rule", "addLiquidityBuffer()");
  assertEmptyState(sb.renderForcedConversionsTable(), /require a set Roth conversion/, "Add a forced conversion", "addForcedConversion()");
  assertEmptyState(sb.renderHomeSaleSplits(), /all sale proceeds go to one account/, "Add the first split row", "addHomeSaleSplit()");
  assertEmptyState(sb.renderResidencySchedule(), /planned move/, "Add the first period", "addResidencyPeriod()");
});

test("spending adjustments: an empty table explains the default and offers to add one", () => {
  assertEmptyState(sb.renderSpendingAdjustmentsTable(), /each category follows the model/, "Add the first adjustment", "addSpendingAdjustment()");
});

test("notes receivable start with a sentence and their add action", () => {
  sb.window.rows = [];
  assertEmptyState(sb.renderNoteReceivableTable(), /loan someone owes you/, "Add the first note", "addNoteReceivable()");
});
