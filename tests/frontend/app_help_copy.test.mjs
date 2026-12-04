// Plain-language copy lint for Financial Insights and the Admin app (system review 2026-11-28, W2-07,
// decision D3). Every help sentence group reads at grade 8 or below (the same Flesch-Kincaid estimate as
// tests/test_help_copy_lint_regression.py) and shows no internal names or codes. The help objects are
// evaluated, not pattern-matched.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const { INSIGHTS_HELP, INSIGHTS_GLOSSARY, GATEWAY_HELP, GATEWAY_GLOSSARY, helpHtml, insightsHelpKey } = await import("../../frontend/shared/app_help.js");

function adminHelp() {
  const src = fs.readFileSync(new URL("../../admin_app/frontend/admin.js", import.meta.url), "utf8");
  const start = src.indexOf("const ADMIN_HELP = {");
  const end = src.indexOf("\n};", start) + 3;
  const ctx = {};
  vm.runInNewContext(src.slice(start, end).replace("const ADMIN_HELP", "this.ADMIN_HELP"), ctx);
  return ctx.ADMIN_HELP;
}

function grade(text) {
  const words = text.match(/[A-Za-z]+/g) || [];
  if (words.length < 8) return 0;
  const sentences = Math.max(1, (text.match(/[.!?]+(\s|$)/g) || []).length);
  const syl = words.reduce((n, w) => {
    const v = (w.toLowerCase().match(/[aeiouy]+/g) || []).length;
    return n + Math.max(1, v - (w.toLowerCase().endsWith("e") && w.length > 3 ? 1 : 0));
  }, 0);
  return 0.39 * (words.length / sentences) + 11.8 * (syl / words.length) - 15.59;
}

function texts() {
  const out = {};
  for (const [k, e] of Object.entries(INSIGHTS_HELP)) {
    out[`insights:${k}.summary`] = e.summary;
    e.sections.forEach(([h, p], i) => (out[`insights:${k}.${i}`] = p));
  }
  for (const [t, d] of Object.entries(INSIGHTS_GLOSSARY)) out[`insights:glossary.${t}`] = d;
  for (const [k, e] of Object.entries(GATEWAY_HELP)) {
    out[`gateway:${k}.summary`] = e.summary;
    e.sections.forEach(([h, p], i) => (out[`gateway:${k}.${i}`] = p));
  }
  for (const [t, d] of Object.entries(GATEWAY_GLOSSARY)) out[`gateway:glossary.${t}`] = d;
  for (const [k, e] of Object.entries(adminHelp())) for (const s of ["purpose", "impact", "consider"]) if (e[s]) out[`admin:${k}.${s}`] = e[s];
  return out;
}

test("every Insights view and Admin area has help", () => {
  assert.deepEqual(Object.keys(INSIGHTS_HELP).sort(), ["live", "projections", "realized", "trends"]);
  assert.ok(Object.keys(adminHelp()).length >= 11);
});

test("every gateway page has help and loads the shared panel", () => {
  const pages = fs.readdirSync(new URL("../../src/gateway/pages/", import.meta.url)).filter((f) => f.endsWith(".html"));
  for (const page of pages) {
    const html = fs.readFileSync(new URL(`../../src/gateway/pages/${page}`, import.meta.url), "utf8");
    const key = (html.match(/<body data-page="([^"]+)"/) || [])[1];
    assert.ok(GATEWAY_HELP[key], `${page}: no help for data-page "${key}"`);
    assert.match(html, /<script type="module" src="\/gateway\/static\/app_help\.js"><\/script>/, page);
  }
});

test("help reads at grade 8 or below", () => {
  const hard = Object.entries(texts()).filter(([, t]) => grade(t) > 8).map(([k, t]) => `${k} (${grade(t).toFixed(1)})`);
  assert.deepEqual(hard, []);
});

test("no snake_case names or ALL-CAPS codes reach the reader", () => {
  const bad = Object.entries(texts()).filter(([, t]) => /\b[a-z]+_[a-z0-9_]+\b|\b[A-Z]{3,}_[A-Z_]+\b/.test(t)).map(([k]) => k);
  assert.deepEqual(bad, []);
});

test("the panel renders the view's help with its glossary, escaped", () => {
  const html = helpHtml({ title: "T<b>", summary: "S", sections: [["H", "P"]] }, { Term: "Def" });
  assert.match(html, /T&lt;b&gt;/);
  assert.match(html, /<dt>Term<\/dt><dd>Def<\/dd>/);
});

// ---- Financial Insights help follows the page's own navigation, controls and vocabulary ----

const INDEX_HTML = fs.readFileSync(new URL("../../financial_trends_reporter/frontend/index.html", import.meta.url), "utf8");
const navLabel = (attr, value) => (INDEX_HTML.match(new RegExp(`${attr}="${value}"[^>]*>([^<]+)<`)) || [])[1];
const helpText = (key) => {
  const e = INSIGHTS_HELP[key];
  return [e.title, e.summary, ...e.sections.flat()].join(" ");
};

test("each Insights view and Snapshot tab is titled with the label on its button", () => {
  assert.equal(navLabel("data-view", "trends"), "Trends");
  assert.equal(navLabel("data-view", "live"), "Snapshot");
  assert.equal(navLabel("data-view", "projections"), "Projections");
  assert.equal(navLabel("data-live-tab", "holdings"), "Holdings");
  assert.equal(navLabel("data-live-tab", "realized"), "Realized");
  assert.equal(INSIGHTS_HELP.trends.title, "Trends");
  assert.equal(INSIGHTS_HELP.projections.title, "Projections");
  assert.equal(INSIGHTS_HELP.live.title, "Snapshot: Holdings");
  assert.equal(INSIGHTS_HELP.realized.title, "Snapshot: Realized");
});

test("the help key follows the view and the Snapshot tab", () => {
  const doc = (view, tab) => ({
    querySelector: (sel) => (sel.includes("data-view") ? { getAttribute: () => view }
      : sel.includes("data-live-tab") && tab ? { getAttribute: () => tab } : null),
  });
  assert.equal(insightsHelpKey(doc("trends")), "trends");
  assert.equal(insightsHelpKey(doc("projections")), "projections");
  assert.equal(insightsHelpKey(doc("live", "holdings")), "live");
  assert.equal(insightsHelpKey(doc("live", "realized")), "realized");
  assert.equal(insightsHelpKey(doc(null)), "trends");
});

test("each view's help names every control and function the page offers there", () => {
  const needs = {
    trends: ["Time scope", "Custom", "$ and %", "Accounts", "Show full-year budget", "Net Worth", "Liquid Investments and Cash",
      "Investment Net Flows", "Spending", "Updating Data", "Try again", "Exit"],
    live: ["After-tax net worth", "Group by", "Sort by", "Sub-class", "Asset class", "Symbol", "Account", "Lot", "Start",
      "Bought/sold since", "Current", "Share", "Day", "Market gain", "Return", "Annualized", "Refresh now", "Next planned draw",
      "Non-liquid assets", "Checking", "Debt", "Estimated tax"],
    realized: ["Group by", "Sort by", "Symbol", "Account", "Term", "Proceeds", "Basis", "Gain", "Return", "Source", "Flags", "1099-B",
      "Taxable accounts only", "Wash-flagged only", "Include unconfirmed", "Sales ledger"],
    projections: ["Net Worth", "Cash Flow", "Years", "Expand all", "Collapse all", "Year", "total", "Planner"],
  };
  const missing = [];
  for (const [key, words] of Object.entries(needs)) for (const w of words) if (!helpText(key).includes(w)) missing.push(`${key}: ${w}`);
  assert.deepEqual(missing, []);
});

test("help describes what the page shows, not what it no longer shows", () => {
  assert.doesNotMatch(helpText("projections"), /\blines?\b/i);          // the Projections view is two tables
  assert.doesNotMatch(helpText("live"), /grouped by kind of account/i);  // the Snapshot groups by sub-class, class, symbol, account, lot
  assert.doesNotMatch(Object.values(INSIGHTS_HELP).map((e) => helpText(Object.keys(INSIGHTS_HELP).find((k) => INSIGHTS_HELP[k] === e))).join(" "), /\bRebuild\b/);
});

test("each view lists only its own words, and every word is defined and used", () => {
  const used = new Set();
  for (const [key, e] of Object.entries(INSIGHTS_HELP)) {
    assert.ok(Array.isArray(e.terms) && e.terms.length, `${key}: no words list`);
    for (const t of e.terms) { assert.ok(INSIGHTS_GLOSSARY[t], `${key}: "${t}" is not defined`); used.add(t); }
    const html = helpHtml(e, INSIGHTS_GLOSSARY);
    for (const t of Object.keys(INSIGHTS_GLOSSARY)) assert.equal(html.includes(`<dt>${t}</dt>`), e.terms.includes(t), `${key}: ${t}`);
  }
  assert.deepEqual(Object.keys(INSIGHTS_GLOSSARY).filter((t) => !used.has(t)), []);
});
