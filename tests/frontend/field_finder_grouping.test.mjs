// Field Finder ("All Assumptions"): fields are grouped by the left nav's top-level areas in nav order,
// sorted alphabetically within an area, and each row names its source page (plus the subsection when two
// fields share a label). Replaces tests/test_field_finder_category_grouping_functional.py, which grepped
// dashboard.js. renderFieldFinderGroups runs in the vm sandbox with the row helpers stubbed.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const STEPS = JSON.parse(vm.runInContext("JSON.stringify(STEPS.map((s) => ({ id: s.id, group: s.group, title: s.title, desc: s.desc })))", sb));
const groupOrder = [...new Set(STEPS.map((s) => s.group || "Uncategorized"))];
// Two steps in different nav groups, the later group's step listed first so the test proves the ordering.
const early = STEPS.find((s) => s.group === groupOrder[1]);
const late = STEPS.find((s) => s.group === groupOrder[groupOrder.length - 1]);

const h = (s) => s.replace(/&/g, "&amp;"); // titles are HTML-escaped on the page

function render(rows) {
  sb.sourceStepForRow = (r) => r.step;
  sb.stepTitleById = (id) => STEPS.find((s) => s.id === id).title;
  sb.humanLabel = (label) => label;
  sb.friendlyGroup = (r) => r.qualifier || "";
  sb.fieldHtml = (r) => `<i>${r.label}</i>`;
  vm.runInContext('searchText = "";', sb);
  return sb.renderFieldFinderGroups(rows);
}

describe("renderFieldFinderGroups", () => {
  const html = render([
    { section: "B", label: "Zeta", step: late.id },
    { section: "A", label: "Beta", step: early.id },
    { section: "A", label: "Alpha", step: early.id },
    { section: "A", label: "Alpha", step: early.id }, // a duplicate row is shown once
  ]);

  test("groups by nav area, in nav order, with a field count", () => {
    const summaries = [...html.matchAll(/<summary><b>([^<]+)<\/b><span class="small"> (\d+) fields?<\/span>/g)].map((m) => [m[1], m[2]]);
    assert.deepEqual(summaries, [
      [h(early.group), "2"],
      [h(late.group), "1"],
    ]);
  });

  test("sorts fields alphabetically inside an area", () => {
    assert.ok(html.indexOf("<i>Alpha</i>") < html.indexOf("<i>Beta</i>"));
  });

  test("each row names its source page", () => {
    assert.ok(html.includes(`<div class="field-source-page small">${h(early.title)}</div><i>Alpha</i>`));
  });

  test("same-labelled fields carry their subsection and sort by it", () => {
    const twins = render([
      { section: "I", subsection: "s2", label: "Additional Income", qualifier: "Member 2 Pension", step: early.id },
      { section: "I", subsection: "s1", label: "Additional Income", qualifier: "Member 1 Annuity", step: early.id },
    ]);
    const a = twins.indexOf(`${h(early.title)} · Member 1 Annuity`);
    const b = twins.indexOf(`${h(early.title)} · Member 2 Pension`);
    assert.ok(a > 0 && b > a, twins);
  });

  test("says when nothing matches", () => {
    assert.equal(render([]), '<div class="field-list"><p>No fields match.</p></div>');
  });
});
