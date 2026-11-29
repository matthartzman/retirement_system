// Minimal action dispatcher (system review 2026-11-28, section 8.5; W2-01a). New UI writes
// data-action="name" (plus optional data-args='["json", 1]' and data-on="change") instead of an inline
// on*= handler. One delegated listener per event type on document finds the nearest [data-action]
// and calls ACTIONS[name](element, event, ...args). Default event: "change" for input, select and
// textarea, "click" for everything else. Modules import registerAction from this file (no script
// tag). The registry is shared through one internal global so a second copy of this module (the
// same file under another URL) still feeds the one listener.
const ACTIONS = (globalThis.__rpActionRegistry ||= Object.create(null));
const EVENTS = ["click", "change", "input", "focusin", "focusout", "toggle", "keydown"];

export function registerAction(name, fn) {
  if (typeof fn !== "function") throw new Error(`registerAction: ${name} needs a function`);
  if (ACTIONS[name] && ACTIONS[name] !== fn) throw new Error(`registerAction: ${name} is already registered`);
  ACTIONS[name] = fn;
}

function defaultEvent(el) {
  return /^(INPUT|SELECT|TEXTAREA)$/.test(el.tagName || "") ? "change" : "click";
}

function parseArgs(el) {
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
  const wanted = el.getAttribute("data-on") || defaultEvent(el);
  if (!wanted.split(/\s+/).includes(event.type)) return false;
  const fn = ACTIONS[el.getAttribute("data-action")];
  if (!fn) {
    console.error(`No action registered for data-action="${el.getAttribute("data-action")}"`);
    return false;
  }
  fn(el, event, ...parseArgs(el));
  return true;
}

// toggle does not bubble, so every listener is on the capture phase.
if (typeof document !== "undefined" && typeof document.addEventListener === "function" && !document.__rpActionsWired) {
  document.__rpActionsWired = true;
  for (const type of EVENTS) document.addEventListener(type, dispatchAction, true);
}
