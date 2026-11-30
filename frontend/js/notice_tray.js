// Notice tray (Wave 6, owner request 2026-11-30): every transient Planner notice lives in the header row.
// The chip in the header shows the most important notice on one line, with "+n" for the rest; the panel under it
// (an overlay, so it never pushes the page down) holds the full notices and their actions. The existing writers keep
// writing to their own hosts (#actionMessage, #saveErrorSummary, #conversionNotice, #planStateBanner), which now sit
// inside the panel; this module only watches those hosts and summarises them. Errors open the panel; everything else
// waits for a click. "Snooze for 1 hour" quiets the chip for warnings and information, never for errors.
const SNOOZE_KEY = "rpNoticeSnoozeUntil";
const SNOOZE_MS = 60 * 60 * 1000;
const ICON = { bad: "✕", warn: "!", info: "i", ok: "✓" };  // shape, not only colour, tells the level
const LEVEL_WORD = { bad: "Problem", warn: "Attention", info: "Notice", ok: "OK" };
const byId = (id) => document.getElementById(id);
const textOf = (el, sel) => ((sel ? el.querySelector(sel) : el) || {}).textContent || "";
const oneLine = (s) => String(s || "").replace(/\s+/g, " ").trim();
let lastAnnounced = "";
let lastErrors = "";  // errors open the panel once, when they first appear, so Escape can close it

function snoozedUntil() {
  try { return Number(sessionStorage.getItem(SNOOZE_KEY)) || 0; } catch (_e) { return 0; }
}

// Each host becomes zero or one notice: {level, text, rank}. Lower rank wins the chip. A notice put off with
// "Remind me tomorrow" (snoozeNotice in dashboard_decomp_step_stats.js) carries .sr-snoozed and is skipped.
const notSnoozed = (el) => el && !el.classList.contains("sr-snoozed");
function collectNotices() {
  const out = [];
  const msg = byId("actionMessage");
  if (msg && !msg.classList.contains("hidden") && oneLine(msg.textContent)) {
    const bad = msg.classList.contains("bad");
    out.push({ level: bad ? "bad" : msg.classList.contains("warn") ? "warn" : "info", text: textOf(msg, ".msg-text"), rank: bad ? 0 : 2, own: true });
  }
  const sum = byId("saveErrorSummary");
  if (sum && !sum.hidden && oneLine(sum.textContent)) out.push({ level: "bad", text: textOf(sum, "h2"), rank: 1 });
  const conv = byId("conversionNotice");
  if (notSnoozed(conv) && oneLine(conv.textContent)) {
    const blocked = !!conv.querySelector(".conversion-blocked");
    out.push({ level: blocked ? "bad" : "info", text: textOf(conv, "strong"), rank: blocked ? 1 : 4 });
  }
  const plan = byId("planStateBanner");
  if (notSnoozed(plan) && oneLine(plan.textContent)) {
    const warn = plan.classList.contains("warn");
    out.push({ level: warn ? "warn" : plan.classList.contains("ok") ? "ok" : "info", text: textOf(plan, "b"), rank: warn ? 3 : 5 });
  }
  return out.sort((a, b) => a.rank - b.rank);
}

function render() {
  const chip = byId("noticeChip");
  if (!chip) return;
  const notices = collectNotices();
  const errors = notices.filter((n) => n.level === "bad");
  const snoozed = !errors.length && snoozedUntil() > Date.now();
  const top = notices[0];
  // Every write below is change-only: other page code watches the document, and a no-op write still counts as a
  // mutation to it, which can bounce back here and never settle.
  const put = (el, prop, v) => { if (el[prop] !== v) el[prop] = v; };
  put(chip, "hidden", !top);
  if (!top) { setOpen(false); return; }
  put(chip, "className", "notice-chip level-" + top.level + (snoozed ? " snoozed" : ""));
  put(chip.querySelector(".notice-icon"), "textContent", ICON[top.level]);
  put(chip.querySelector(".notice-text"), "textContent", snoozed ? "Notices snoozed" : oneLine(top.text));
  const more = notices.length - 1;
  const moreHtml = more > 0 ? "+" + Number(more) + '<span class="notice-more-word"> more</span>' : "";  // a number only
  put(chip.querySelector(".notice-more"), "innerHTML", moreHtml);
  // The accessible name is the chip's own content (level word for screen readers, text, "+n more"), not an
  // aria-label: an aria-label repeating the notice would make the chip answer to the label of the field it names.
  put(chip.querySelector(".notice-level"), "textContent", snoozed ? "" : LEVEL_WORD[top.level] + ": ");
  // The message writer announces its own text; the other hosts are announced once per change of headline.
  const headline = top.own ? "" : top.level + oneLine(top.text);
  if (headline && headline !== lastAnnounced && !snoozed && top.level !== "ok") {
    const live = byId(top.level === "bad" ? "rpAlert" : "rpLive");
    if (live) live.textContent = oneLine(top.text);
  }
  lastAnnounced = headline || lastAnnounced;
  const snoozeBtn = byId("noticeSnoozeBtn");
  if (snoozeBtn && snoozeBtn.hidden !== !!errors.length) snoozeBtn.hidden = !!errors.length;  // inside the observed panel: write only on change
  const errorKey = errors.map((n) => oneLine(n.text)).join("|");
  if (errorKey && errorKey !== lastErrors) setOpen(true);
  lastErrors = errorKey;
}

function setOpen(open) {
  const chip = byId("noticeChip"), panel = byId("noticePanel");
  if (!chip || !panel || panel.hidden === !open) return;  // no-op writes would re-trigger the observer
  panel.hidden = !open;
  chip.setAttribute("aria-expanded", open ? "true" : "false");
}

export function openNoticePanel() { setOpen(true); }

function init() {
  const chip = byId("noticeChip"), panel = byId("noticePanel"), tray = byId("noticeTray");
  if (!chip || !panel || !tray) return;
  chip.addEventListener("click", () => setOpen(panel.hidden));
  document.addEventListener("rp:open-notices", () => setOpen(true));  // e.g. the save-error summary, before it takes focus
  const snooze = byId("noticeSnoozeBtn");
  if (snooze) snooze.addEventListener("click", () => {
    try { sessionStorage.setItem(SNOOZE_KEY, String(Date.now() + SNOOZE_MS)); } catch (_e) { /* page-only */ }
    setOpen(false); render(); chip.focus();
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !panel.hidden) { setOpen(false); chip.focus(); }
  });
  document.addEventListener("click", (e) => {
    if (!panel.hidden && !tray.contains(e.target) && document.contains(e.target)) setOpen(false);
  });
  new MutationObserver(render).observe(panel, { subtree: true, childList: true, characterData: true, attributes: true, attributeFilter: ["class", "hidden"] });
  setInterval(render, 60 * 1000);  // a snooze running out shows the notices again
  render();
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
else init();
