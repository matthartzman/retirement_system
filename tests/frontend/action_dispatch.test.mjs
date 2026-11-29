// The minimal action dispatcher (system review 2026-11-28, section 8.5): data-action elements call
// registered actions through one delegated listener, with parsed data-args and a per-element event.
import { test } from "node:test";
import assert from "node:assert/strict";

const listeners = {};
globalThis.document = { addEventListener: (type, fn, capture) => { listeners[type] = { fn, capture }; } };
const { registerAction, dispatchAction } = await import("../../frontend/js/action_dispatch.js");

function el(tag, attrs) {
  const node = {
    tagName: tag,
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    closest: (sel) => (sel === "[data-action]" && "data-action" in attrs ? node : null),
  };
  return node;
}

test("one capture-phase listener per event type, toggle and focus included", () => {
  for (const t of ["click", "change", "input", "focusin", "focusout", "toggle", "keydown"]) {
    assert.equal(typeof listeners[t]?.fn, "function", t);
    assert.equal(listeners[t].capture, true, t);
  }
});

test("a click on a button calls its action with the element, the event and the parsed args", () => {
  const seen = [];
  registerAction("saveThing", (node, ev, a, b) => seen.push([node.tagName, ev.type, a, b]));
  const btn = el("BUTTON", { "data-action": "saveThing", "data-args": '["plan", 2]' });
  assert.equal(dispatchAction({ type: "click", target: btn }), true);
  assert.deepEqual(seen, [["BUTTON", "click", "plan", 2]]);
});

test("inputs default to change, data-on overrides, other events are ignored", () => {
  const seen = [];
  registerAction("edit", (node, ev) => seen.push(ev.type));
  const input = el("INPUT", { "data-action": "edit" });
  assert.equal(dispatchAction({ type: "click", target: input }), false);
  assert.equal(dispatchAction({ type: "change", target: input }), true);
  const live = el("INPUT", { "data-action": "edit", "data-on": "input change" });
  dispatchAction({ type: "input", target: live });
  assert.deepEqual(seen, ["change", "input"]);
});

test("an unknown action or an element outside any data-action does nothing", () => {
  const errors = [];
  const orig = console.error;
  console.error = (m) => errors.push(m);
  try {
    assert.equal(dispatchAction({ type: "click", target: el("BUTTON", { "data-action": "nope" }) }), false);
    assert.equal(dispatchAction({ type: "click", target: el("DIV", {}) }), false);
  } finally {
    console.error = orig;
  }
  assert.equal(errors.length, 1);
});

test("a name cannot be registered twice with different functions", () => {
  registerAction("once", () => {});
  assert.throws(() => registerAction("once", () => {}), /already registered/);
});
