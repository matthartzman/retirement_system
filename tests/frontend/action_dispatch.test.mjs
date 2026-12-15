// The action dispatcher (system review 2026-11-28, section 8.5; W2-01a, W3-01): data-action elements and
// data-on-<event> call lists run registered actions through one delegated listener per event type, with no eval.
import { test } from "node:test";
import assert from "node:assert/strict";

const listeners = {};
globalThis.document = { addEventListener: (type, fn, capture) => { listeners[type] = { fn, capture }; } };
const { registerAction, dispatchAction, dispatchCallLists, parseCallList } = await import("../../frontend/js/action_dispatch.js");
const registry = globalThis.__rpActionRegistry;

function el(tag, attrs, parent = null) {
  const node = {
    tagName: tag,
    parentNode: parent,
    value: attrs.value,
    checked: attrs.checked,
    dataset: attrs.dataset || {},
    getAttribute: (k) => (k in attrs ? attrs[k] : null),
    closest: (sel) => (sel === "[data-action]" && "data-action" in attrs ? node : null),
  };
  return node;
}

function ev(type, target) {
  return {
    type,
    target,
    key: "Enter",
    cancelBubble: false,
    defaultPrevented: false,
    stopPropagation() { this.cancelBubble = true; },
    preventDefault() { this.defaultPrevented = true; },
  };
}

test("bubbling events are handled after the target, as inline handlers were; focus, blur and toggle on capture", () => {
  for (const t of ["click", "change", "input", "keydown", "submit", "drop"]) assert.equal(listeners[t]?.capture, false, t);
  for (const t of ["focus", "blur", "toggle", "focusin", "focusout"]) assert.equal(listeners[t]?.capture, true, t);
});

test("a click on a button calls its action with the element, the event and the parsed args", () => {
  const seen = [];
  registerAction("saveThing", (node, e, a, b) => seen.push([node.tagName, e.type, a, b]));
  const btn = el("BUTTON", { "data-action": "saveThing", "data-args": '["plan", 2]' });
  assert.equal(dispatchAction({ type: "click", target: btn }), true);
  assert.deepEqual(seen, [["BUTTON", "click", "plan", 2]]);
});

test("inputs default to change, data-on overrides, other events are ignored", () => {
  const seen = [];
  registerAction("edit", (node, e) => seen.push(e.type));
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
    assert.equal(dispatchAction({ type: "click", target: el("BUTTON", { "data-action": "toString" }) }), false);
  } finally {
    console.error = orig;
  }
  assert.equal(errors.length, 2);
});

test("a name cannot be registered twice with different functions", () => {
  registerAction("once", () => 1);
  assert.throws(() => registerAction("once", () => 2), /already registered/);
});

test("the call-list grammar: literals, this/event reads, flags; anything else is refused", () => {
  assert.deepEqual(parseCallList("f(1,-2.5,'a\\'b',\"c\",true,null,undefined,[1,'x'],{k:'v'})")[0].args.map((a) => a.lit),
    [1, -2.5, "a'b", "c", true, null, undefined, [1, "x"], { k: "v" }]);
  assert.deepEqual(parseCallList("g(this, this.value, this.dataset.key, this.files[0], event, event.key)")[0].args.map((a) => a.ref),
    [["this"], ["this", "value"], ["this", "dataset", "key"], ["this", "files", 0], ["event"], ["event", "key"]]);
  assert.deepEqual(parseCallList("event.stopPropagation(); a.b(); return false"), [{ stop: true }, { name: "a.b", args: [] }, { prevent: true }]);
  for (const bad of ["f(x)", "f(1+2)", "f(this.value())", "x=1", "f() g()", "return true", "f(window)", "f(`t`)"]) {
    assert.throws(() => parseCallList(bad), SyntaxError, bad);
  }
});

test("a data-on list runs its calls in order with this = the element, and resolves element reads", () => {
  const seen = [];
  registry.lstA = function (i, v, node) { seen.push(["A", this.tagName, i, v, node.tagName]); };
  registry.lstB = function () { seen.push(["B"]); };
  const input = el("INPUT", { "data-on-input": "lstA(3,this.value,this);lstB()", value: "42" });
  assert.equal(dispatchCallLists(ev("input", input)), true);
  assert.deepEqual(seen, [["A", "INPUT", 3, "42", "INPUT"], ["B"]]);
});

test("lists bubble to ancestors until a call stops propagation; return false prevents the default", () => {
  const seen = [];
  registry.lstRow = () => seen.push("row");
  registry.lstBtn = () => seen.push("btn");
  const row = el("TR", { "data-on-click": "lstRow()" });
  const btn = el("BUTTON", { "data-on-click": "lstBtn();return false" }, row);
  const e1 = ev("click", btn);
  dispatchCallLists(e1);
  assert.deepEqual(seen, ["btn", "row"]);
  assert.equal(e1.defaultPrevented, true);
  seen.length = 0;
  const stopper = el("BUTTON", { "data-on-click": "event.stopPropagation();lstBtn()" }, row);
  dispatchCallLists(ev("click", stopper));
  assert.deepEqual(seen, ["btn"]);
});

test("focus, blur and toggle lists run only on their own element", () => {
  const seen = [];
  registry.lstFocus = () => seen.push("focus");
  const card = el("DIV", { "data-on-focus": "lstFocus()" });
  const input = el("INPUT", {}, card);
  dispatchCallLists(ev("focus", input));
  assert.deepEqual(seen, []);
  dispatchCallLists(ev("focus", card));
  assert.deepEqual(seen, ["focus"]);
});

test("an unregistered name or a broken list is reported, not run, and the next ancestor still runs", () => {
  const seen = [];
  const reported = [];
  const origReport = globalThis.reportError;
  globalThis.reportError = (e) => reported.push(String(e.message));
  registry.lstOuter = () => seen.push("outer");
  try {
    const outer = el("DIV", { "data-on-click": "lstOuter()" });
    dispatchCallLists(ev("click", el("BUTTON", { "data-on-click": "notRegistered()" }, outer)));
    dispatchCallLists(ev("click", el("BUTTON", { "data-on-click": "constructor()" }, outer)));
    dispatchCallLists(ev("click", el("BUTTON", { "data-on-click": "alert(1+1)" }, outer)));
  } finally {
    globalThis.reportError = origReport;
  }
  assert.deepEqual(seen, ["outer", "outer", "outer"]);
  assert.equal(reported.length, 3);
  assert.match(reported[0], /no action registered for notRegistered/);
});

test("a rejected async action is reported with a message instead of an unhandled rejection (W2-04)", async () => {
  const shown = [];
  globalThis.showMessage = (...args) => shown.push(args);
  registry.asyncBoom = () => Promise.reject(new Error("403"));
  registry.asyncFine = () => Promise.resolve();
  dispatchCallLists(ev("click", el("BUTTON", { "data-on-click": "asyncBoom()" })));
  dispatchCallLists(ev("click", el("BUTTON", { "data-on-click": "asyncFine()" })));
  await new Promise((resolve) => setTimeout(resolve, 0));
  assert.equal(shown.length, 1);
  assert.match(shown[0][0], /did not finish/);
  delete globalThis.showMessage;
  delete registry.asyncBoom;
  delete registry.asyncFine;
});
