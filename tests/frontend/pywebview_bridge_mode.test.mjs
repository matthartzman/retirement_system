// The PyWebView bridge only takes over fetch in the desktop window. In browser/server mode (http: and
// no window.pywebview) it must leave the page alone. Was a source grep in
// tests/test_local_folder_save_and_cache_guard_functional.py; here the real script runs in a vm.
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const BRIDGE = fs.readFileSync(
  path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "..", "frontend", "js", "pywebview_bridge.js"),
  "utf8",
);

function runBridge(protocol, pywebview) {
  const listeners = [];
  const originalFetch = async () => "network";
  const window = {
    location: { protocol, href: `${protocol}//x/` },
    fetch: originalFetch,
    EventSource: function EventSource() {},
    addEventListener: (type) => listeners.push(type),
    pywebview,
  };
  const sb = { window, document: { addEventListener() {} }, console, setTimeout: () => 0, clearTimeout() {} };
  sb.globalThis = sb;
  vm.createContext(sb);
  vm.runInContext(BRIDGE, sb);
  return { listeners, fetchReplaced: window.fetch !== originalFetch };
}

test("in browser/server mode the bridge is inert", () => {
  const out = runBridge("http:", undefined);
  assert.deepEqual(out, { listeners: [], fetchReplaced: false });
});

test("in the desktop window it waits for pywebview and takes over fetch", () => {
  const out = runBridge("file:", undefined);
  assert.ok(out.listeners.includes("pywebviewready"));
  assert.equal(out.fetchReplaced, true);
});
