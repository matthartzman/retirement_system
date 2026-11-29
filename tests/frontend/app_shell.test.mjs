// Header shell (system review 2026-11-28, W2-01): the "?" shortcut never fires inside a text field,
// can be switched off, and opens help otherwise.
import { test } from "node:test";
import assert from "node:assert/strict";

const store = {};
const classes = new Set();
globalThis.window = { localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = String(v); } } };
globalThis.document = { body: { classList: { contains: (c) => classes.has(c), add: (c) => classes.add(c), remove: (c) => classes.delete(c) } },
  getElementById: () => null, addEventListener: () => {} };
window.openStepHelp = () => classes.add("help-open");
const shell = await import("../../frontend/js/app_shell.js");

const key = (target, extra = {}) => ({ key: "?", target, preventDefault() { this.prevented = true; }, ...extra });

test("text inputs, selects, text areas and editable regions count as typing", () => {
  for (const tag of ["INPUT", "SELECT", "TEXTAREA"]) assert.equal(shell.isTypingTarget({ tagName: tag }), true, tag);
  assert.equal(shell.isTypingTarget({ tagName: "DIV", isContentEditable: true }), true);
  assert.equal(shell.isTypingTarget({ tagName: "BUTTON" }), false);
});

test("? inside a text field does nothing; outside it opens help", () => {
  classes.clear();
  shell.onShortcutKey(null, key({ tagName: "INPUT" }));
  assert.equal(classes.has("help-open"), false);
  const e = key({ tagName: "BODY" });
  shell.onShortcutKey(null, e);
  assert.equal(classes.has("help-open"), true);
  assert.equal(e.prevented, true);
});

test("the shortcut can be switched off, and modifier keys never trigger it", () => {
  classes.clear();
  store.retirementHelpShortcut = "0";
  shell.onShortcutKey(null, key({ tagName: "BODY" }));
  assert.equal(classes.has("help-open"), false);
  delete store.retirementHelpShortcut;
  shell.onShortcutKey(null, key({ tagName: "BODY" }, { ctrlKey: true }));
  assert.equal(classes.has("help-open"), false);
});
