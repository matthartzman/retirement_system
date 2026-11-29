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

// A page-wide keyboard shortcut is not a template handler, so it listens directly; the Help
// button's state follows the body class whichever control opened or closed the pane.
if (typeof document !== "undefined" && typeof document.addEventListener === "function") {
  document.addEventListener("keydown", (e) => onShortcutKey(null, e));
  if (typeof MutationObserver === "function" && document.body)
    new MutationObserver(syncHelpButton).observe(document.body, { attributes: true, attributeFilter: ["class"] });
}
