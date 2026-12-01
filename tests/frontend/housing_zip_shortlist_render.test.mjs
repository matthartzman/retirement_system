// The housing optimizer's ZIP shortlist table. Replaces tests/test_zip_screen_shortlist_render_functional.py,
// which grepped the panel source for column keys. renderHousingZipShortlistHtml runs in the vm sandbox
// against a screen payload: every column, a cross-state warning, collapsed neighbours, partial data
// coverage, the university adjustment, the funnel line and the relaxation hint are all shown.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();

const FUNNEL = {
  in_radius: 120,
  with_data: 100,
  above_score: 60,
  matching_area_type: 50,
  under_population_cap: 45,
  affordable: 30,
  distinct: 25,
  near_family: 25,
  promoted: 10,
};

const ZIP = {
  zip: "80014",
  city: "Aurora",
  state: "CO",
  nearest_anchor_zip: "80202",
  distance_miles: 12.5,
  area_type: "suburban",
  population: 38000,
  nss: 72,
  band: "Stable",
  est_price: 525000,
  coverage_pct: 80,
  cross_state: "KS",
  upi_adjusted: true,
  collapsed: ["80012", "80013"],
};

describe("renderHousingZipShortlistHtml", () => {
  const html = sb.renderHousingZipShortlistHtml({ zip_screen: { funnel: FUNNEL, shortlist: [ZIP], disclosure: "Screening only." } });

  test("shows the funnel from range to the optimizer", () => {
    assert.match(html, /120 ZIPs in range → 100 with data → 60 above the score floor → .* → 10 sent to the optimizer/);
  });

  test("shows each column for a ZIP", () => {
    for (const th of ["ZIP", "Anchor", "Distance", "Area type", "Population", "Stability score"]) {
      assert.ok(html.includes(`<th>${th}</th>`), th);
    }
    assert.match(html, /80014 — Aurora, CO/);
    assert.match(html, /<td>12\.5 mi<\/td>/);
    assert.match(html, /<td>Suburban<\/td>/);
    assert.match(html, /<td>38,000<\/td>/);
    assert.match(html, /72 <span class="small">Stable<\/span>/);
    assert.match(html, /525/);
  });

  test("flags a different state, collapsed neighbours, partial data and the university adjustment", () => {
    assert.match(html, /KS — different state tax treatment/);
    assert.match(html, /\+2 similar nearby: 80012, 80013/);
    assert.match(html, /\(80% data coverage\)/);
    assert.match(html, /\(university-adjusted\)/);
    assert.match(html, /Screening only\./);
  });

  test("full coverage and no adjustment add no notes", () => {
    const plain = sb.renderHousingZipShortlistHtml({
      zip_screen: { funnel: FUNNEL, shortlist: [{ ...ZIP, coverage_pct: 100, upi_adjusted: false, cross_state: "", collapsed: [] }] },
    });
    assert.doesNotMatch(plain, /data coverage|university-adjusted|different state|similar nearby/);
  });

  test("an empty shortlist explains which stage emptied it and what to relax", () => {
    const empty = sb.renderHousingZipShortlistHtml({
      zip_screen: {
        funnel: FUNNEL,
        shortlist: [],
        relaxation: { field: "min_score", stage: "above_score", suggested: 40, would_return: 12 },
      },
    });
    assert.match(empty, /The &quot;above score&quot; stage emptied the funnel\. Relaxing .+ to 40 would return 12\./);
    assert.doesNotMatch(empty, /<table/);
  });

  test("no screen payload renders nothing", () => {
    assert.equal(sb.renderHousingZipShortlistHtml({}), "");
  });
});
