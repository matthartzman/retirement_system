// Status region (system review 2026-11-28, W2-03 follow-up): one notice at a time with "n more",
// a one-day snooze, and a plain-language lint over every notice the region can show. The notices
// are rendered in the dashboard sandbox, not pattern-matched in the source.
import { test, describe } from "node:test";
import assert from "node:assert/strict";
import vm from "node:vm";
import { loadDashboardSandbox } from "./load_dashboard.mjs";

const sb = loadDashboardSandbox();
const run = (code) => vm.runInContext(code, sb);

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
// A bold title reads as its own sentence; the plan-source label and the buttons are not notice text.
const plain = (html) => String(html).replace(/<div class="plan-state-actions">.*$/s, "").replace(/<\/b>|<\/strong>/g, ". ").replace(/<button[^>]*>.*?<\/button>/g, " ").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();

function bannerTexts() {
  const el = { className: "", innerHTML: "" };
  const getById = sb.document.getElementById;
  sb.document.getElementById = (id) => (id === "planStateBanner" ? el : null);
  const out = {};
  const states = {
    closed: "planLoaded = false;",
    unsaved: "planLoaded = true; unsavedChangeCount = () => 2;",
    missing: "planLoaded = true; unsavedChangeCount = () => 0; overallStats = () => ({ missing: [1, 2] });",
    no_package: "planLoaded = true; unsavedChangeCount = () => 0; overallStats = () => ({ missing: [] }); planStateArtifactsReady = () => false;",
    stale: "planLoaded = true; unsavedChangeCount = () => 0; overallStats = () => ({ missing: [] }); planStateArtifactsReady = () => true; planStateFresh = () => false;",
    current: "planLoaded = true; unsavedChangeCount = () => 0; overallStats = () => ({ missing: [] }); planStateArtifactsReady = () => true; planStateFresh = () => true;",
  };
  for (const [k, code] of Object.entries(states)) {
    run(code);
    sb.updatePlanStateBanner();
    out[`banner:${k}`] = el.innerHTML;
  }
  sb.document.getElementById = getById;
  return out;
}

function conversionTexts() {
  const reasons = run("REASONS");
  const out = {
    "conversion:needed": sb.conversionNoticeHtml({ needed: true }),
    "conversion:mid_demo": sb.conversionNoticeHtml({ needed: true, mode: "mid_demo" }),
    "conversion:running": sb.conversionNoticeHtml({ running: true }),
    "conversion:done": sb.conversionNoticeHtml({ last_result: { status: "done" } }),
    "conversion:check_passed": sb.conversionNoticeHtml({ last_result: { status: "dry_run" } }),
  };
  for (const r of Object.keys(reasons)) out[`conversion:${r}`] = sb.conversionNoticeHtml({ last_result: { status: "blocked", blocked_reason: r } });
  return out;
}

describe("notice copy lint", () => {
  const texts = Object.fromEntries(Object.entries({ ...bannerTexts(), ...conversionTexts() }).map(([k, v]) => [k, plain(v)]));

  test("every state renders some text", () => {
    assert.ok(Object.keys(texts).length >= 18);
    for (const [k, t] of Object.entries(texts)) assert.ok(t.length > 10, k);
  });

  test("no internal names (snake_case) in any notice", () => {
    const bad = Object.entries(texts).filter(([, t]) => /\b[a-z][a-z0-9]*(?:_[a-z0-9]+)+\b/.test(t)).map(([k]) => k);
    assert.deepEqual(bad, []);
  });

  test("every notice reads at grade 8 or below", () => {
    const bad = Object.entries(texts).filter(([, t]) => grade(t) > 8).map(([k, t]) => `${k} (${grade(t).toFixed(1)}): ${t}`);
    assert.deepEqual(bad, []);
  });
});

describe("layoutStatusRegion", () => {
  function el(id, className, text) {
    const classes = new Set();
    return {
      id, className, textContent: text, style: {},
      classList: { toggle: (c, on) => (on ? classes.add(c) : classes.delete(c)), contains: (c) => classes.has(c) },
      querySelector: () => null,
      remove() { region.children = region.children.filter((x) => x !== this); },
      setAttribute(k, v) { this[k] = v; },
    };
  }
  let region;
  function setup(snoozeStore) {
    const conv = el("conversionNotice", "", "One-time update. Your plan is stored in the old file format.");
    const banner = el("planStateBanner", "plan-state-banner warn", "No current report package");
    region = { children: [conv, banner], appendChild(c) { this.children.push(c); } };
    const store = snoozeStore || new Map();
    sb.localStorage = { getItem: (k) => store.get(k) ?? null, setItem: (k, v) => store.set(k, v), removeItem: (k) => store.delete(k) };
    sb.document.getElementById = (id) => (id === "statusRegion" ? region : region.children.find((c) => c.id === id) || null);
    sb.document.createElement = () => el("", "", "");
    return { conv, banner, store };
  }

  test("two notices: the warning shows, the other folds behind '1 more'", () => {
    const { conv, banner } = setup();
    sb.layoutStatusRegion();
    assert.equal(banner.classList.contains("sr-folded"), false);
    assert.equal(conv.classList.contains("sr-folded"), true);
    const more = region.children.find((c) => c.id === "statusMore");
    assert.equal(more.textContent, "1 more notice");
    assert.equal(more["aria-expanded"], "false");
  });

  test("'1 more' unfolds every notice and offers 'Show less'", () => {
    const { conv } = setup();
    sb.layoutStatusRegion();
    sb.toggleStatusMore();
    assert.equal(conv.classList.contains("sr-folded"), false);
    assert.equal(region.children.find((c) => c.id === "statusMore").textContent, "Show less");
    sb.toggleStatusMore();
  });

  test("a snoozed notice hides for a day and the '1 more' button goes away", () => {
    const { banner, conv, store } = setup();
    sb.snoozeNotice("planStateBanner");
    assert.equal(banner.classList.contains("sr-snoozed"), true);
    assert.equal(conv.classList.contains("sr-folded"), false);
    assert.equal(region.children.some((c) => c.id === "statusMore"), false);
    const saved = JSON.parse(store.get("statusRegionSnooze")).planStateBanner;
    assert.ok(saved.until - Date.now() > 23 * 3600 * 1000);
  });

  test("a snoozed notice comes back when its text changes", () => {
    const store = new Map();
    const first = setup(store);
    sb.snoozeNotice("planStateBanner");
    const again = setup(store);
    again.banner.textContent = "Reports may be stale";
    sb.layoutStatusRegion();
    assert.equal(again.banner.classList.contains("sr-snoozed"), false);
    assert.ok(first);
  });
});
