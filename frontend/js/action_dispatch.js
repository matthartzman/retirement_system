// Action dispatcher (system review 2026-11-28, section 8.5; W2-01a, W3-01). The page has no inline on*= handlers,
// so the content security policy needs no 'unsafe-inline' for scripts. Markup names registered actions instead:
//
// * data-action="name" [data-args='["json", 1]'] [data-on="input change"] calls ACTIONS[name](el, event, ...args).
//   Default event: change for input, select and textarea, click for everything else.
// * data-on-<event>="name(args); other(args)" is what the inline handlers became. It is a list of calls of
//   registered actions, run in order with `this` set to the element. Arguments are literals (numbers, strings,
//   true, false, null, undefined, arrays and objects of literals) or property reads of `this` and `event`
//   (this.value, this.dataset.key, this.files[0], event.key). event.stopPropagation(), event.preventDefault()
//   and "return false" (prevent the default) are allowed. Nothing is evaluated: there are no operators.
//   click, change, input, key, submit and drag events bubble from the target up, as inline handlers did, until
//   a call stops propagation; focus, blur and toggle run only on their own element.
//
// Registering: every file adds its actions to one global object, with no import, so the same line works in ES
// modules, classic scripts (the Plan assumptions page, the Admin app) and the Node test sandboxes, in any load order:
//   Object.assign((globalThis.__rpActionRegistry ||= Object.create(null)), { saveAll, editValue });
// A function the page only reaches through window (reassigned at run time, or declared in more than one module) is
// registered as a lookup at event time, as the inline attribute did: { renderMain: (...a) => window.renderMain(...a) }.
// `node tools/js_codemod/inline_handlers.mjs --check` (and its pytest) fails on an unregistered name, a list outside
// this grammar, a name registered by two files, or an inline on*= handler. registerAction is the W2 form for
// data-action.
const rpActionRegistry = (globalThis.__rpActionRegistry ||= Object.create(null));
const rpBubbleEvents = ["click", "change", "input", "keydown", "keyup", "submit", "dragstart", "dragover", "dragenter", "dragleave", "drop", "dragend"];
const rpOwnEvents = ["focus", "blur", "toggle", "focusin", "focusout"];
const rpOwnOnly = new Set(["focus", "blur", "toggle"]);
const rpHas = (name) => Object.prototype.hasOwnProperty.call(rpActionRegistry, name);

export function registerAction(name, fn) {
  if (typeof fn !== "function") throw new Error(`registerAction: ${name} needs a function`);
  if (rpHas(name) && rpActionRegistry[name] !== fn) throw new Error(`registerAction: ${name} is already registered`);
  rpActionRegistry[name] = fn;
}

function rpDefaultEvent(el) {
  return /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName || "") ? "change" : "click";
}

function rpDataArgs(el) {
  const raw = el.getAttribute("data-args");
  if (!raw) return [];
  try {
    const v = JSON.parse(raw);
    return Array.isArray(v) ? v : [v];
  } catch (_e) {
    return [raw];
  }
}

export function dispatchAction(event) {
  const el = event.target && event.target.closest ? event.target.closest("[data-action]") : null;
  if (!el) return false;
  const wanted = el.getAttribute("data-on") || rpDefaultEvent(el);
  if (!wanted.split(/\s+/).includes(event.type)) return false;
  const fn = rpHas(el.getAttribute("data-action")) ? rpActionRegistry[el.getAttribute("data-action")] : null;
  if (!fn) {
    console.error(`No action registered for data-action="${el.getAttribute("data-action")}"`);
    return false;
  }
  fn(el, event, ...rpDataArgs(el));
  return true;
}

// ---- data-on-<event> call lists ----

const RP_ESCAPES = { n: "\n", t: "\t", r: "\r", b: "\b", f: "\f", v: "\v", 0: "\0" };

export function parseCallList(src) {
  let i = 0;
  const fail = (msg) => { throw new SyntaxError(`data-on: ${msg} at ${i} in "${src}"`); };
  const ws = () => { while (i < src.length && /\s/.test(src[i])) i++; };
  const eat = (s) => { ws(); if (src.startsWith(s, i)) { i += s.length; return true; } return false; };
  const ident = () => {
    ws();
    const m = /^[A-Za-z_$][\w$]*/.exec(src.slice(i));
    if (!m) fail("name expected");
    i += m[0].length;
    return m[0];
  };
  const str = (q) => {
    let out = "";
    for (i++; i < src.length && src[i] !== q; i++) {
      if (src[i] !== "\\") { out += src[i]; continue; }
      const c = src[++i];
      if (c === "u" || c === "x") {
        const m = c === "x" ? /^[0-9a-fA-F]{2}/.exec(src.slice(i + 1)) : /^(\{[0-9a-fA-F]+\}|[0-9a-fA-F]{4})/.exec(src.slice(i + 1));
        if (!m) fail("bad escape");
        out += String.fromCodePoint(parseInt(m[0].replace(/[{}]/g, ""), 16));
        i += m[0].length;
      } else if (c !== "\n") out += RP_ESCAPES[c] ?? c;
    }
    if (src[i] !== q) fail("unterminated string");
    i++;
    return out;
  };
  const value = (allowRef) => {
    ws();
    const c = src[i];
    if (c === "'" || c === '"') return { lit: str(c) };
    if (c === "[") {
      i++;
      const arr = [];
      if (!eat("]")) {
        do arr.push(value(false).lit); while (eat(","));
        if (!eat("]")) fail("] expected");
      }
      return { lit: arr };
    }
    if (c === "{") {
      i++;
      const obj = {};
      if (!eat("}")) {
        do {
          ws();
          const key = src[i] === "'" || src[i] === '"' ? str(src[i]) : ident();
          if (!eat(":")) fail(": expected");
          obj[key] = value(false).lit;
        } while (eat(","));
        if (!eat("}")) fail("} expected");
      }
      return { lit: obj };
    }
    const num = /^-?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?/.exec(src.slice(i));
    if (num) { i += num[0].length; return { lit: Number(num[0]) }; }
    const word = ident();
    if (word === "true" || word === "false") return { lit: word === "true" };
    if (word === "null") return { lit: null };
    if (word === "undefined") return { lit: undefined };
    if (allowRef && (word === "this" || word === "event")) {
      const path = [word];
      for (;;) {
        if (src[i] === ".") { i++; path.push(ident()); continue; }
        const m = /^\[(\d+)\]/.exec(src.slice(i));
        if (!m) break;
        path.push(Number(m[1]));
        i += m[0].length;
      }
      return { ref: path };
    }
    return fail(`"${word}" is not a literal`);
  };
  const steps = [];
  for (;;) {
    ws();
    if (i >= src.length) break;
    if (eat("return")) {
      if (ident() !== "false") fail("only return false is allowed");
      steps.push({ prevent: true });
    } else {
      let name = ident();
      while (src[i] === ".") { i++; name += "." + ident(); }
      if (!eat("(")) fail("( expected");
      const args = [];
      if (!eat(")")) {
        do args.push(value(true)); while (eat(","));
        if (!eat(")")) fail(") expected");
      }
      if (name === "event.stopPropagation" || name === "event.preventDefault") {
        if (args.length) fail(`${name} takes no arguments`);
        steps.push(name === "event.stopPropagation" ? { stop: true } : { prevent: true });
      } else steps.push({ name, args });
    }
    ws();
    if (i < src.length && !eat(";")) fail("; expected");
  }
  return steps;
}

const rpParsed = new Map();

function rpArg(a, el, event) {
  if (!a.ref) return a.lit !== null && typeof a.lit === "object" ? JSON.parse(JSON.stringify(a.lit)) : a.lit;
  let v = a.ref[0] === "this" ? el : event;
  for (let k = 1; k < a.ref.length; k++) v = v[a.ref[k]];
  return v;
}

export function runCallList(el, event, text) {
  let steps = rpParsed.get(text);
  if (!steps) {
    steps = parseCallList(text);
    if (rpParsed.size > 5000) rpParsed.clear();
    rpParsed.set(text, steps);
  }
  for (const s of steps) {
    if (s.stop) event.stopPropagation();
    else if (s.prevent) event.preventDefault();
    else {
      const fn = rpHas(s.name) ? rpActionRegistry[s.name] : null;
      if (typeof fn !== "function") throw new Error(`data-on: no action registered for ${s.name}`);
      const out = fn.apply(el, s.args.map((a) => rpArg(a, el, event)));
      // A rejected async action used to be an unhandled rejection with no message (W2-04); actions that report their own failure resolve.
      if (out && typeof out.catch === "function") out.catch((e) => (typeof showMessage === "function" ? showMessage("That did not finish: " + (e?.message || e) + ". Try it again.", "error") : console.error(e)));
    }
  }
}

export function dispatchCallLists(event) {
  const type = event.type;
  const ownOnly = rpOwnOnly.has(type);
  let ran = false;
  for (let el = event.target; el && el.getAttribute; el = ownOnly ? null : el.parentNode) {
    const text = el.getAttribute(`data-on-${type}`);
    if (text == null) continue;
    ran = true;
    try {
      runCallList(el, event, text);
    } catch (e) {
      if (typeof reportError === "function") reportError(e);
      else console.error(e);
    }
    if (event.cancelBubble) break;
  }
  return ran;
}

function rpOnEvent(event) {
  if (event.type !== "focus" && event.type !== "blur") dispatchAction(event);
  if (event.type !== "focusin" && event.type !== "focusout") dispatchCallLists(event);
}

// Bubbling events are handled where inline handlers ran: after the target, on the way up. focus, blur and
// toggle do not bubble, so they (and focusin/focusout for data-action) are caught on the capture phase.
if (typeof document !== "undefined" && typeof document.addEventListener === "function" && !document.__rpActionsWired) {
  document.__rpActionsWired = true;
  for (const type of rpBubbleEvents) document.addEventListener(type, rpOnEvent, false);
  for (const type of rpOwnEvents) document.addEventListener(type, rpOnEvent, true);
}
