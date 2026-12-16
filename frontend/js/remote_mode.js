/* Remote mode (multi-user server): the one place the frontend learns it is served through the gateway; inert on the
   desktop until GET /api/ping answers {"remote_mode": true}. Provides window.RetirementRemote.enabled, class "remote-mode"
   on <html>, event "retirement-remote-mode"; ONE window.fetch wrapper sends a 401 to /login; keep-alive (15-minute idle
   clock: local ping answers while hidden or idle, a touch a minute while active, "Stay signed in" 3 minutes before expiry,
   a notice 10 minutes before the 12-hour limit). What counts as activity, and the banner, are in
   frontend/shared/session_warning.js (W0-02, W2-07), shared with Financial Insight;
   CSS-hides controls for routes a worker refuses (src/server/remote_allowlist.py); the Financial Insight header link. */
(function (global) {
  'use strict';
  const doc = global.document;
  const IDLE_MS = 15 * 60 * 1000, WARN_MS = 12 * 60 * 1000, ACTIVE_MS = 60 * 1000;
  const R = (global.RetirementRemote = { enabled: false, idleMs: IDLE_MS, warnMs: WARN_MS, now: () => Date.now() });
  const desktop = !global.location || global.location.protocol === 'file:' || !!(global.pywebview && global.pywebview.api);
  const rawFetch = global.fetch && global.fetch.bind(global);
  const SW = global.RetirementSessionWarning;
  let lastTouch = R.now(), lastActivity = R.now(), lastPing = { success: true, remote_mode: true }, absoluteAt = null;
  const HIDE = ['.local-backup-card', '.monarch-autoupdate-card',
    '.feature-card:has([data-on-click*="openSystemConfigurationConsole"])', '[data-on-click*="recoverYtdAccountSetup"]',
    '[data-on-click*="clearAppCache"]', '[data-on-click*="shutdown()"]', 'a[href="/system-configuration"]'];
  const synthetic = (obj) => ({ ok: true, status: 200, statusText: 'OK', headers: { get: () => 'application/json' },
    json: async () => obj, text: async () => JSON.stringify(obj), clone() { return synthetic(obj); } });

  R.loginUrl = () => '/login?next=' + encodeURIComponent((global.location.pathname || '/') + (global.location.search || ''));
  R.toLogin = function () {
    if (R.leaving) return;
    R.leaving = true;
    try { global.location.assign(R.loginUrl()); } catch (_e) {}
  };
  R.setEnabled = function (on) {
    if (R.enabled === !!on) return;
    R.enabled = !!on;
    if (!on || !doc) return;
    doc.documentElement.classList.add('remote-mode');
    const exit = doc.querySelector('button[data-on-click="exitApp()"]');
    if (exit) exit.textContent = 'Sign out';
    if (!doc.getElementById('remoteModeCss')) {
      const st = doc.createElement('style');
      st.id = 'remoteModeCss';
      st.textContent = 'html.remote-mode :is(' + HIDE.join(',') + '){display:none!important}' +
        'html:not(.remote-mode) .remote-only{display:none!important}';
      doc.head.appendChild(st);
    }
    if (global.dispatchEvent && global.CustomEvent) global.dispatchEvent(new global.CustomEvent('retirement-remote-mode'));
    const host = doc.getElementById('planSwitcher');   // Financial Insight link, only when the session says insights: true
    if (host && rawFetch) rawFetch('/api/auth/session', { cache: 'no-store' }).then((r) => r.json()).then((s) => {
      if (s && s.insights && !doc.getElementById('insightsLink')) host.insertAdjacentHTML('beforebegin', '<a id="insightsLink" class="btn tiny" href="/insights/">Financial Insight</a>');
    }).catch(() => {});
    try { if (typeof global.renderMain === 'function') global.renderMain(); } catch (_e) {}
  };

  // The gateway's "session over" 401 (or any 401 once we know we are remote).
  async function checkExpired(res) {
    let body = null;
    try { body = await res.clone().json(); } catch (_e) {}
    if (R.enabled || (body && body.authenticated === false)) R.toLogin();
  }
  R.wrapFetch = function (inner) {
    return async function (resource, opts) {
      const url = typeof resource === 'string' ? resource : String((resource && resource.url) || resource);
      const path = url.split('?')[0];
      const method = String((opts && opts.method) || 'GET').toUpperCase();
      const isPing = method === 'GET' && /(^|\/)api\/ping$/.test(path);
      if (R.enabled && isPing && (doc.hidden || R.now() - lastActivity > ACTIVE_MS)) return synthetic(lastPing);
      const res = await inner(resource, opts);
      if (res && res.status === 401 && /\/api\//.test(path) && !/\/api\/auth\/(login|totp)/.test(path)) await checkExpired(res);
      else if (res && res.ok && /\/api\//.test(path)) {
        lastTouch = R.now();
        hideBanner();
        if (/\/api\/auth\/session$/.test(path)) noteSession(res);
        if (isPing) {
          try { const j = await res.clone().json(); if (j && j.remote_mode) { lastPing = j; R.setEnabled(true); } } catch (_e) {}
        }
      }
      return res;
    };
  };

  const warn = SW && doc ? SW.createBanner(doc, { onStay: function () { R.touch(); }, onSignIn: function () { R.toLogin(); } }) : null;
  function hideBanner() { if (warn) warn.hide(); }
  // The gateway's session answer says how long is left before the 12-hour limit (session_seconds_left, seconds).
  async function noteSession(res) {
    try {
      const j = await res.clone().json();
      if (j && typeof j.session_seconds_left === 'number' && isFinite(j.session_seconds_left)) absoluteAt = R.now() + j.session_seconds_left * 1000;
    } catch (_e) {}
  }
  R.touch = function () { return rawFetch ? global.fetch('/api/auth/session', { cache: 'no-store' }).catch(function () {}) : null; };
  function tick() {
    if (!R.enabled || !doc || !warn) return;
    const state = SW.decide(R.now() - lastTouch, absoluteAt === null ? null : absoluteAt - R.now(),
      { idleMs: IDLE_MS, warnMs: WARN_MS });
    if (state) warn.show(state); else warn.hide();
  }
  R.tick = tick;
  function onActivity() {
    lastActivity = R.now();
    if (R.enabled && lastActivity - lastTouch > ACTIVE_MS) { lastTouch = lastActivity; R.touch(); }
  }
  R.signOutFlow = async function () {
    const dirty = global.unsavedChangeCount && global.unsavedChangeCount();
    if (dirty && !(await global.showInAppConfirm('You have unsaved changes that will be lost.', { title: 'Sign out', confirmLabel: 'Sign out anyway', variant: 'warn' }))) return;
    return R.signOut();
  };
  R.signOut = async function () {
    try { await global.RetirementApiClient.request('/api/auth/logout', { method: 'POST', body: '{}' }); } catch (_e) {}
    R.leaving = true;
    global.location.assign('/login');
  };

  if (!desktop && rawFetch) {
    global.fetch = R.wrapFetch(rawFetch);
    R.ready = global.fetch('/api/ping', { cache: 'no-store' }).catch(function () {});
    if (doc) {
      if (SW) SW.watchActivity(doc, onActivity);  // keys, clicks, taps and scrolling (W0-02)
      doc.addEventListener('visibilitychange', function () { if (!doc.hidden) onActivity(); });
      if (global.setInterval) global.setInterval(tick, 15000);
      R.ready.then(function () { if (R.enabled) R.touch(); });  // learn the 12-hour limit's time left
    }
  }
})(window);
