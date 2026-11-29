// App shell actions (system review 2026-11-28: W2-01 help shell, W2-05 phone header). Wired through
// the action dispatcher, so the header needs no inline handlers.
// - Help (header button, every width): opens the help pane on the current page, or closes it; the
//   choice is remembered (retirementHelpOpen), the same preference the pane's own toggle keeps.
// - "?" key: opens page help, except inside a text field; it can be turned off in the help pane
//   (retirementHelpShortcut = "0"), as WCAG 2.1.4 asks of single-key shortcuts.
// - Menu (phone width only): shows or hides the header's secondary controls.
import { registerAction } from "./action_dispatch.js";

const SHORTCUT_PREF = "retirementHelpShortcut";

function pref(key) {
  try {
    return window.localStorage ? window.localStorage.getItem(key) : null;
  } catch (_e) {
    return null;
  }
}
function setPref(key, value) {
  try {
    if (window.localStorage) window.localStorage.setItem(key, value);
  } catch (_e) {}
}

export function helpIsOpen() {
  return document.body.classList.contains("help-open");
}

export function toggleHelp() {
  if (helpIsOpen()) {
    if (typeof window.toggleHelpSheet === "function") window.toggleHelpSheet();
    else document.body.classList.remove("help-open");
  } else {
    setPref("retirementHelpOpen", "1");
    if (typeof window.openStepHelp === "function") window.openStepHelp(window.activeStep);
    else document.body.classList.add("help-open");
  }
  syncHelpButton();
}

export function syncHelpButton() {
  const btn = document.getElementById("headerHelpBtn");
  if (btn) btn.setAttribute("aria-expanded", helpIsOpen() ? "true" : "false");
}

export function shortcutEnabled() {
  return pref(SHORTCUT_PREF) !== "0";
}

export function isTypingTarget(t) {
  if (!t) return false;
  if (t.isContentEditable) return true;
  return /^(INPUT|SELECT|TEXTAREA)$/.test(t.tagName || "");
}

export function onShortcutKey(el, e) {
  if (e.key !== "?" || e.ctrlKey || e.metaKey || e.altKey || !shortcutEnabled() || isTypingTarget(e.target)) return;
  e.preventDefault();
  if (!helpIsOpen()) toggleHelp();
}

registerAction("toggleHelp", () => toggleHelp());
registerAction("toggleHelpShortcut", (el) => setPref(SHORTCUT_PREF, el.checked ? "1" : "0"));
registerAction("toggleHeaderMenu", (el) => {
  const menu = document.getElementById(el.getAttribute("aria-controls"));
  if (!menu) return;
  const open = !menu.classList.contains("open");
  menu.classList.toggle("open", open);
  el.setAttribute("aria-expanded", open ? "true" : "false");
});

// WCAG 4.1.2 / 3.3.2 (W2-06 audit): many table renderers emit bare <select>/<input> cells. After each
// render, a control with no accessible name gets one from its column header and its row's first cell.
export function labelTableControls(root) {
  const scope = root || document.getElementById("mainPane");
  if (!scope || !scope.querySelectorAll) return 0;
  let n = 0;
  for (const el of scope.querySelectorAll("table select, table input:not([type=hidden]), table textarea")) {
    if (el.getAttribute("aria-label") || el.getAttribute("aria-labelledby") || el.closest("label")) continue;
    if (el.id && scope.querySelector(`label[for="${CSS.escape(el.id)}"]`)) continue;
    const cell = el.closest("td,th");
    const row = el.closest("tr");
    const table = el.closest("table");
    if (!cell || !row || !table) continue;
    const head = table.querySelector("thead tr") || table.querySelector("tr");
    const col = head && head !== row ? head.children[cell.cellIndex] : null;
    const colName = (col ? col.textContent : "").trim();
    const first = row.children[0];
    const rowName = first && first !== cell ? first.textContent.trim() : "";
    const name = [colName, rowName || `row ${row.rowIndex}`].filter(Boolean).join(", ");
    if (name) {
      el.setAttribute("aria-label", name.slice(0, 80));
      n++;
    }
  }
  return n;
}

// A page-wide keyboard shortcut is not a template handler, so it listens directly; the Help
// button's state follows the body class whichever control opened or closed the pane.
if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
  document.addEventListener("keydown", (e) => onShortcutKey(null, e));
  if (typeof MutationObserver === "function" && document.body)
    new MutationObserver(syncHelpButton).observe(document.body, { attributes: true, attributeFilter: ["class"] });
  if (window.RPHooks) window.RPHooks.after("renderMain", () => labelTableControls(), 950);
}
