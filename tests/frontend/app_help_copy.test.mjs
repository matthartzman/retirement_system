// Plain-language copy lint for Financial Insights and the Admin app (system review 2026-11-28, W2-07,
// decision D3). Every help sentence group reads at grade 8 or below (the same Flesch-Kincaid estimate as
// tests/test_help_copy_lint_regression.py) and shows no internal names or codes. The help objects are
// evaluated, not pattern-matched.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const { INSIGHTS_HELP, INSIGHTS_GLOSSARY, GATEWAY_HELP, GATEWAY_GLOSSARY, helpHtml } = await import("../../frontend/shared/app_help.js");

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
  assert.deepEqual(Object.keys(INSIGHTS_HELP).sort(), ["live", "projections", "trends"]);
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
