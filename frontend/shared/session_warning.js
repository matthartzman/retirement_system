/* Remote session warning shared by the planner (frontend/js/remote_mode.js) and Financial Insight in worker mode
   (financial_trends_reporter/frontend/index.html, served as /shared/session_warning.js). R1214-UX-03, W2-07.

   Session activity policy (owner decision W0-02, 2026-12-16): a key press, a click or tap, the tab coming back into
   view, and scrolling (wheel, trackpad or scroll bar) count as activity. Each page turns activity into at most one
   gateway touch a minute (a plain request to /api/auth/session). Background polls never count and never extend a
   session (src/gateway/app.py, the X-Background-Poll rule). The gateway's limits stay 15 minutes idle and 12 hours in
   all (src/gateway/store.py IDLE_SECONDS, ABSOLUTE_SECONDS); this file only warns before either one.

   A plain script with no imports or exports, so it runs the same as a classic script, a module script or in a vm
   (tests/frontend/session_warning.test.mjs). It sets globalThis.RetirementSessionWarning. */
(function (global) {
  'use strict';
  const MINUTE = 60 * 1000;
  const IDLE_MS = 15 * MINUTE, WARN_MS = 12 * MINUTE, ABSOLUTE_WARN_MS = 10 * MINUTE, TOUCH_EVERY_MS = MINUTE;
  const ACTIVITY_EVENTS = ['keydown', 'pointerdown', 'touchstart', 'wheel', 'scroll'];
  const CSS = '#remoteSessionBanner{position:fixed;left:16px;right:16px;top:8px;z-index:100000;padding:10px 14px;' +
    'background:var(--warn-soft);color:var(--warn);border:1px solid var(--warn-line);border-radius:8px;display:flex;' +
    'gap:12px;align-items:center;flex-wrap:wrap}#remoteSessionBanner button[hidden]{display:none}';

  const plural = (n) => n + ' minute' + (n === 1 ? '' : 's');

  // What to show, or null. sinceTouchMs: time since the gateway last saw this session; absoluteLeftMs: time left
  // before the 12-hour limit (null when unknown). The sooner of the two limits wins.
  function decide(sinceTouchMs, absoluteLeftMs, limits) {
    const L = Object.assign({ idleMs: IDLE_MS, warnMs: WARN_MS, absoluteWarnMs: ABSOLUTE_WARN_MS }, limits || {});
    const idleLeft = L.idleMs - sinceTouchMs;
    const absLeft = typeof absoluteLeftMs === 'number' && isFinite(absoluteLeftMs) ? absoluteLeftMs : Infinity;
    if (idleLeft <= 0 || absLeft <= 0) {
      return { kind: 'expired', text: 'Your session has expired. Sign in again to keep working.', button: 'Sign in' };
    }
    if (absLeft <= L.absoluteWarnMs && absLeft <= idleLeft) {
      const m = Math.max(1, Math.ceil(absLeft / MINUTE));
      return { kind: 'absolute', button: null,
        text: 'Your session reaches its 12-hour limit in about ' + plural(m) + '. Save your work, then sign in again.' };
    }
    if (sinceTouchMs >= L.warnMs) {
      const m = Math.max(1, Math.ceil(idleLeft / MINUTE));
      return { kind: 'idle', button: 'Stay signed in',
        text: 'Your session expires in about ' + plural(m) + ' because of inactivity.' };
    }
    return null;
  }

  // One banner per page. The element and its button are made once and kept: a tick changes the text only when it
  // differs, so a focused button is never replaced and a screen reader is not interrupted every 15 seconds. The
  // first appearance is an alert; later countdown changes are announced politely.
  function createBanner(doc, handlers) {
    let el = null, span = null, btn = null, shown = '', kind = '';
    function ensureStyle() {
      if (!doc.head || doc.getElementById('remoteSessionBannerCss')) return;
      const st = doc.createElement('style');
      st.id = 'remoteSessionBannerCss';
      st.textContent = CSS;
      doc.head.appendChild(st);
    }
    function show(state) {
      if (!state) return hide();
      if (!el) {
        ensureStyle();
        el = doc.createElement('div');
        el.id = 'remoteSessionBanner';
        el.setAttribute('role', 'alert');
        span = doc.createElement('span');
        btn = doc.createElement('button');
        btn.type = 'button';
        btn.className = 'btn';
        btn.onclick = function () {
          if (kind === 'expired') { if (handlers.onSignIn) handlers.onSignIn(); }
          else if (handlers.onStay) handlers.onStay();
        };
        el.appendChild(span);
        el.appendChild(btn);
        doc.body.appendChild(el);
      } else if (state.text !== shown) {
        el.setAttribute('role', 'status');
        el.setAttribute('aria-live', 'polite');
      }
      if (state.text !== shown) { span.textContent = state.text; shown = state.text; }
      if (state.kind !== kind) {
        kind = state.kind;
        btn.hidden = !state.button;
        btn.textContent = state.button || '';
      }
      return el;
    }
    function hide() {
      if (el) { el.remove(); el = span = btn = null; shown = kind = ''; }
      return null;
    }
    return { show, hide, element: () => el };
  }

  // Calls onActivity for every activity event (capture phase, so scrolling inside any panel counts too).
  function watchActivity(target, onActivity) {
    ACTIVITY_EVENTS.forEach(function (ev) { target.addEventListener(ev, onActivity, { passive: true, capture: true }); });
  }

  global.RetirementSessionWarning = { decide, createBanner, watchActivity, ACTIVITY_EVENTS,
    IDLE_MS, WARN_MS, ABSOLUTE_WARN_MS, TOUCH_EVERY_MS };
})(typeof window !== 'undefined' ? window : globalThis);
