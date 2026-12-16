// Text-size preference (100/115/130%) and desktop zoomable window.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

test("text_size module applies zoom and persists via /api/prefs", async () => {
  const style = {};
  const sel = { value: "100", addEventListener() {} };
  globalThis.document = {
    readyState: "complete",
    documentElement: { style },
    getElementById: (id) => (id === "textSizeSelect" ? sel : null),
    addEventListener() {},
  };
  const store = {};
  globalThis.localStorage = {
    getItem: (k) => (k in store ? store[k] : null),
    setItem: (k, v) => (store[k] = v),
  };
  const calls = [];
  globalThis.fetch = (url, opts) => {
    calls.push([url, opts]);
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ prefs: {} }), text: () => Promise.resolve("{}") });
  };
  // W2-10: writes go through the real shared client, which adds the CSRF token the gateway requires.
  globalThis.window = { __retirementCsrfToken: "tok-123" };
  vm.runInNewContext(fs.readFileSync("frontend/js/api_client.js", "utf8"), {
    window: globalThis.window,
    fetch: (...a) => globalThis.fetch(...a),
    AbortController,
    setTimeout,
    clearTimeout,
  });
  assert.ok(globalThis.window.RetirementApiClient, "api_client.js should install RetirementApiClient on window");
  const m = await import("../../frontend/js/text_size.js");
  assert.deepEqual(m.TEXT_SIZE_OPTIONS, [100, 115, 130, 150, 200]);
  assert.equal(m.normalizeTextSize("999"), 100);
  assert.equal(m.setTextSize("130"), 130);
  assert.equal(style.zoom, "1.3");
  assert.equal(store.rpTextSize, "130");
  const post = calls.find((c) => c[1] && c[1].method === "POST");
  assert.equal(post[0], "/api/prefs");
  assert.equal(JSON.parse(post[1].body).rpTextSize, 130);
  assert.equal(post[1].headers["X-CSRF-Token"], "tok-123");
  assert.equal(m.setTextSize("200"), 200);
  assert.equal(style.zoom, "2");
  assert.equal(m.setTextSize("150"), 150);
  assert.equal(style.zoom, "1.5");
  m.applyTextSize(100);
  assert.equal(style.zoom, "");
});

test("index.html loads text_size.js and has the selector; desktop window is zoomable", () => {
  const html = fs.readFileSync("frontend/index.html", "utf8");
  assert.match(html, /js\/text_size\.js/);
  assert.match(html, /id="textSizeSelect"/);
  const py = fs.readFileSync("src/desktop_app.py", "utf8");
  assert.match(py, /zoomable=True/);
});

test("no /api/prefs write bypasses the shared request path (W2-10)", () => {
  for (const f of fs.readdirSync("frontend/js").filter((n) => n.endsWith(".js"))) {
    const src = fs.readFileSync(`frontend/js/${f}`, "utf8");
    assert.ok(!/fetch\(\s*["']\/api\/prefs["']\s*,/.test(src), `${f} posts /api/prefs with a raw fetch (no CSRF token)`);
  }
});
