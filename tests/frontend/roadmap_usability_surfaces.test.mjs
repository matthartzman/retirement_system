// Build preflight panel, Plan Status checklist, build-history provenance and the System Configuration
// page. Replaces tests/test_roadmap_usability_surfaces_regression.py, whose own docstring called it a
// substring trip-wire, "NOT that they render". These render the real functions in the vm sandbox.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const setPreflight = (p) => {
  sb.__p = p;
  vm.runInContext("buildPreflight = __p;", sb);
};

describe("renderBuildPreflightPanel", () => {
  test("a blocker titles the panel 'blocked' and lists each item by kind", () => {
    setPreflight({ blockers: ["1 required plan value(s) are blank."], warnings: ["Prices are stale."], recommendations: ["Build again."] });
    const html = sb.renderBuildPreflightPanel();
    assert.match(html, /Build preflight blocked/);
    assert.match(html, /Blocker[\s\S]*1 required plan value\(s\) are blank\./);
    assert.match(html, /Warning[\s\S]*Prices are stale\./);
    assert.match(html, /Next[\s\S]*Build again\./);
  });

  test("warnings alone, and a current package, get their own titles", () => {
    setPreflight({ warnings: ["Prices are stale."] });
    assert.match(sb.renderBuildPreflightPanel(), /Build preflight warnings/);
    setPreflight({ current: true });
    assert.match(sb.renderBuildPreflightPanel(), /Report package current/);
  });

  test("before any preflight it says when one runs", () => {
    setPreflight(null);
    assert.match(sb.renderBuildPreflightPanel(), /Preflight runs automatically before build/);
  });
});

describe("build-history provenance", () => {
  test("records pricing mode, the input hash and the output fingerprints from the preflight", () => {
    const prov = sb.buildHistoryProvenance({
      pricing_mode: "cached",
      pricing_status: "fresh",
      snapshot: { version: "15", input_fingerprint: { sha256: "a".repeat(64) } },
      output_fingerprints: [
        { file: "retirement_plan.xlsx", sha256: "b".repeat(64) },
        { file: "results_explorer_model.json", sha256: "c".repeat(64) },
      ],
    });
    assert.equal(prov.pricing_mode, "cached");
    assert.equal(prov.input_fingerprint, "a".repeat(64));
    assert.equal(prov.workbook_fingerprint, "b".repeat(64));
    assert.equal(prov.results_model_fingerprint, "c".repeat(64));
    const html = sb.buildHistoryProvenanceHtml({ provenance: prov });
    assert.match(html, /^<div class="build-history-provenance" aria-label="Build provenance">/);
    for (const chip of ["Pricing", "Input", "Workbook", "Results", "Version"]) assert.ok(html.includes(chip), chip);
  });

  test("shows nothing when a build has no provenance", () => {
    assert.equal(sb.buildHistoryProvenanceHtml({}), "");
  });
});

test("the Plan Status checklist walks from household to review and build", () => {
  const html = sb.firstRunChecklistHtml(false);
  const order = ["Household foundation", "Income", "Spending and actuals", "Assets and protection", "Strategy", "Stress tests", "Review and build"];
  let at = -1;
  for (const title of order) {
    const next = html.indexOf(title, at + 1);
    assert.ok(next > at, `${title} is missing or out of order`);
    at = next;
  }
});

test("System Configuration is one section with the console link", () => {
  for (const name of ["localBackupControlsHtml", "monarchAutoUpdateControlsHtml", "workbookDownloadControlsHtml", "recentChangesLogHtml"]) sb[name] = () => "";
  const html = sb.renderSystemConfiguration();
  assert.equal((html.match(/<section class="system-config-section/g) || []).length, 1);
  assert.match(html, /Open System Configuration Console/);
});
