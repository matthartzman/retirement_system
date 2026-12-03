// ── In-app confirm/prompt/dialog modals ──
// Extracted verbatim from dashboard_decomp_row_model.js (W4-06, ARC-005): the focus-trapping modal
// primitives (confirm, prompt, static dialogs, save/discard/stay). Bare-global bridge below.
// Shared shell: overlay, a {selector: value | () => value} button map, Escape and backdrop resolve `dismiss`, Tab trap,
// focus restore. onKeyExtra(e, close) may handle a key first (return true). Returns the overlay.
export function modalShell(resolve, html, buttons, dismiss, focusSel, onKeyExtra) {
  const previouslyFocused = document.activeElement;
  const overlay = document.createElement("div");
  overlay.className = "inapp-modal-overlay";
  overlay.innerHTML = html;
  document.body.appendChild(overlay);
  function close(v) {
    overlay.remove();
    document.removeEventListener("keydown", onKey);
    if (previouslyFocused && typeof previouslyFocused.focus === "function") previouslyFocused.focus();
    resolve(v);
  }
  Object.entries(buttons).forEach(([sel, v]) => { overlay.querySelector(sel).onclick = () => close(typeof v === "function" ? v() : v); });
  overlay.onclick = (e) => { if (e.target === overlay) close(dismiss); };
  function onKey(e) {
    if (e.key === "Escape") close(dismiss);
    else if (!(onKeyExtra && onKeyExtra(e, close)) && e.key === "Tab") _trapTabWithinModal(e, overlay);
  }
  document.addEventListener("keydown", onKey);
  setTimeout(() => { const b = overlay.querySelector(focusSel); if (b) b.focus(); }, 30);
  return overlay;
}
export function showInAppConfirm(message, opts) {
  opts = opts || {};
  return new Promise(function (resolve) {
    const variant = opts.variant || "";
    const bodyHtml = opts.bodyIsHtml ? message : "<p>" + esc(message) + "</p>";
    const id = "inapp-modal-title-" + _inAppModalIdSeq++;
    modalShell(resolve,
      '<div class="inapp-modal' + (variant ? " modal-" + variant : "") + '" role="dialog" aria-modal="true" aria-labelledby="' + id + '"><b class="inapp-modal-title" id="' + id + '">' +
      esc(opts.title || "Confirm") + '</b><div class="inapp-modal-body">' + bodyHtml +
      '</div><div class="inapp-modal-actions"><button class="btn inapp-cancel" type="button">' + esc(opts.cancelLabel || "Cancel") +
      '</button><button class="btn primary inapp-confirm" type="button">' + esc(opts.confirmLabel || "Confirm") + "</button></div></div>",
      { ".inapp-confirm": true, ".inapp-cancel": false }, false, ".inapp-cancel");
  });
}
let _inAppModalIdSeq = 0;
function _trapTabWithinModal(e, overlay) {
  const focusable = overlay.querySelectorAll(
    'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
  );
  if (!focusable.length) return;
  const first = focusable[0];
  const last = focusable[focusable.length - 1];
  if (e.shiftKey && document.activeElement === first) {
    e.preventDefault();
    last.focus();
  } else if (!e.shiftKey && document.activeElement === last) {
    e.preventDefault();
    first.focus();
  }
}

// UX-004 (system review 2026-09-25, WI-502): the static dialogs declared in
// index.html (#exitModal, #chartModal) carry role=dialog/aria-modal but used
// to be opened/closed by toggling style.display alone -- no focus move, no
// Tab trap, no Escape, no focus restore. These two helpers give them the
// same behaviour showInAppConfirm/showSaveDiscardStayModal already have.
//   opts.display       CSS display value to show with (default "flex")
//   opts.initialFocus  selector (inside modal) for the safe default button
//   opts.onEscape      called on Escape (default: closeStaticDialog(modal))
export function openStaticDialog(modal, opts) {
  if (!modal) return;
  opts = opts || {};
  if (modal.__staticDialog) closeStaticDialog(modal, { restoreFocus: false });
  const opener = document.activeElement;
  function onKey(e) {
    if (e.key === "Escape") {
      e.preventDefault();
      if (typeof opts.onEscape === "function") opts.onEscape();
      else closeStaticDialog(modal);
      return;
    }
    if (e.key === "Tab") _trapTabWithinModal(e, modal);
  }
  modal.__staticDialog = { opener: opener, onKey: onKey };
  modal.style.display = opts.display || "flex";
  document.addEventListener("keydown", onKey);
  const target =
    (opts.initialFocus && modal.querySelector(opts.initialFocus)) ||
    modal.querySelector(
      'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])',
    );
  if (target && typeof target.focus === "function") target.focus();
}

export function closeStaticDialog(modal, opts) {
  if (!modal) return;
  const state = modal.__staticDialog;
  modal.style.display = "none";
  if (!state) return;
  modal.__staticDialog = null;
  document.removeEventListener("keydown", state.onKey);
  if (
    !(opts && opts.restoreFocus === false) &&
    state.opener &&
    typeof state.opener.focus === "function"
  )
    state.opener.focus();
}

export function showSaveDiscardStayModal(message, opts) {
  opts = opts || {};
  return new Promise(function (resolve) {
    const bodyHtml = opts.bodyIsHtml ? message : "<p>" + esc(message) + "</p>";
    const id = "inapp-modal-title-" + _inAppModalIdSeq++;
    modalShell(resolve,
      '<div class="inapp-modal modal-warn" role="dialog" aria-modal="true" aria-labelledby="' + id + '"><b class="inapp-modal-title" id="' + id + '">' +
      esc(opts.title || "Unsaved Changes") + '</b><div class="inapp-modal-body">' + bodyHtml +
      '</div><div class="inapp-modal-actions"><button class="btn sds-stay" type="button">Stay</button> <button class="btn warn sds-discard" type="button">Discard changes</button> <button class="btn primary sds-save" type="button">Save &amp; leave</button></div></div>',
      { ".sds-save": "save", ".sds-discard": "discard", ".sds-stay": "stay" }, "stay", ".sds-stay");
  });
}

// UX-010 / WI-020: same dialog pattern as showInAppConfirm (role=dialog, aria-modal, labelled,
// Tab trap, Escape, focus restored). opts.choices = [string | {value,label}] turns the free-text
// box into a <select> for enumerated values (state, trust type); the result is then always one of them.
export function showInAppPrompt(message, defaultValue, opts) {
  defaultValue = defaultValue || "";
  opts = opts || {};
  return new Promise(function (resolve) {
    const title = opts.title || message;
    const placeholder = opts.placeholder || "";
    const seq = _inAppModalIdSeq++;
    const titleId = "inapp-modal-title-" + seq;
    const labelId = "inapp-modal-label-" + seq;
    const inputId = "inapp-modal-input-" + seq;
    const showLabel = !!message && message !== title;
    const labelledBy = titleId + (showLabel ? " " + labelId : "");
    const choices = Array.isArray(opts.choices) ? opts.choices : null;
    const control = choices
      ? '<select class="inapp-modal-input compact-input" id="' +
        inputId +
        '" aria-labelledby="' +
        labelledBy +
        '">' +
        choices
          .map(function (c) {
            const v = typeof c === "object" ? c.value : c;
            const l = typeof c === "object" ? c.label || c.value : c;
            return (
              '<option value="' + esc(v) + '"' + (String(v) === String(defaultValue) ? " selected" : "") + ">" + esc(l) + "</option>"
            );
          })
          .join("") +
        "</select>"
      : '<input class="inapp-modal-input compact-input" id="' +
        inputId +
        '" type="text" aria-labelledby="' +
        labelledBy +
        '" value="' +
        esc(defaultValue) +
        '" placeholder="' +
        esc(placeholder) +
        '">';
    const accept = () => String(input.value || "").trim() || null;
    const overlay = modalShell(resolve,
      '<div class="inapp-modal" role="dialog" aria-modal="true" aria-labelledby="' + titleId + '"><b class="inapp-modal-title" id="' + titleId + '">' +
      esc(title) + '</b><div class="inapp-modal-body">' +
      (showLabel ? '<label class="inapp-modal-label" id="' + labelId + '" for="' + inputId + '">' + esc(message) + "</label>" : "") +
      control +
      '</div><div class="inapp-modal-actions"><button class="btn inapp-cancel" type="button">Cancel</button><button class="btn primary inapp-confirm" type="button">OK</button></div></div>',
      { ".inapp-confirm": accept, ".inapp-cancel": null }, null, ".inapp-modal-input",
      (e, close) => {
        if (e.key !== "Enter" || document.activeElement !== input) return false;
        if (e.preventDefault) e.preventDefault();
        close(accept());
        return true;
      });
    const input = overlay.querySelector(".inapp-modal-input");
    if (!choices) setTimeout(() => { if (input && input.select) input.select(); }, 30);
  });
}
Object.assign(window, {
  closeStaticDialog, modalShell, openStaticDialog, showInAppConfirm, showInAppPrompt, showSaveDiscardStayModal,
});
