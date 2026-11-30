// The Admin console's Users UI, hosted by the gateway at /gateway/admin, in a real browser against a real gateway.
// Admin journeys (list, add, edit role, typed-username delete, last-admin refusal), the CSP (no violations), and an
// ordinary user who must not reach any of it.
import { test as base, expect } from '@playwright/test';
import { spawn, execFileSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { measureLabels } from '../e2e/label_fit.js';

const ROOT = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..');
const PY = process.platform === 'win32' ? 'python' : 'python3';

const test = base.extend({
  stack: [
    // eslint-disable-next-line no-empty-pattern
    async ({}, use) => {
      const child = spawn(PY, ['tools/gateway_e2e_server.py'], { cwd: ROOT, stdio: ['ignore', 'pipe', 'inherit'] });
      const info = await new Promise((resolve, reject) => {
        let buf = '';
        const timer = setTimeout(() => reject(new Error('gateway stack did not start')), 90_000);
        child.stdout.on('data', (d) => {
          buf += d.toString();
          const line = buf.split('\n').find((l) => l.startsWith('{'));
          if (line) { clearTimeout(timer); resolve(JSON.parse(line)); }
        });
        child.on('exit', () => reject(new Error('gateway stack exited early')));
      });
      await use({ ...info, url: `http://127.0.0.1:${info.port}`, cookies: {} });
      child.kill();
    },
    { scope: 'worker' },
  ],
  baseURL: async ({ stack }, use) => use(stack.url),
});

function totpNow(secret) {
  const code = `import time,sys;sys.path.insert(0,r'${ROOT}');from src.gateway import totp;print(totp.code_at('${secret}',int(time.time()//30)))`;
  return execFileSync(PY, ['-c', code]).toString().trim();
}

// One real sign-in per person per run; later tests reuse that person's cookies.
async function signIn(page, stack, who) {
  const creds = who === 'admin'
    ? { user: stack.admin_username, secret: stack.admin_totp_secret }
    : { user: stack.username, secret: stack.totp_secret };
  if (stack.cookies[who]) return page.context().addCookies(stack.cookies[who]);
  await page.goto('/login');
  const result = await page.evaluate(async ({ user, password, code }) => {
    const post = async (p, body, csrf) => {
      const r = await fetch(p, { method: 'POST', headers: { 'Content-Type': 'application/json', ...(csrf ? { 'X-CSRF-Token': csrf } : {}) }, body: JSON.stringify(body) });
      return { status: r.status, body: await r.json().catch(() => ({})) };
    };
    const login = await post('/api/auth/login', { username: user, password });
    if (login.status !== 200) return login;
    return post('/api/auth/totp/verify', { code }, login.body.csrf_token);
  }, { user: creds.user, password: stack.password, code: totpNow(creds.secret) });
  expect(result.status, JSON.stringify(result.body)).toBe(200);
  stack.cookies[who] = (await page.context().storageState()).cookies;
}

function watchCsp(page) {
  const violations = [];
  page.on('console', (m) => { if (/content security policy/i.test(m.text())) violations.push(m.text()); });
  page.on('pageerror', (e) => violations.push(`pageerror: ${e.message}`));
  return violations;
}

test.describe.configure({ mode: 'serial' });

test('an unsigned browser is sent to the login page, not shown the console or its scripts', async ({ page, request }) => {
  await page.goto('/gateway/admin');
  await expect(page).toHaveURL(/\/login/);
  const r = await request.get('/gateway/admin/static/users.js', { maxRedirects: 0 });
  expect(r.status()).toBe(302);
});

test('an admin sees the people list with no CSP violations and the gateway-only controls', async ({ page, stack }) => {
  const violations = watchCsp(page);
  await signIn(page, stack, 'admin');
  const resp = await page.goto('/gateway/admin');
  expect(resp.headers()['content-security-policy']).toContain("default-src 'self'");
  await expect(page.getByRole('heading', { name: 'Remote users' })).toBeVisible();
  const table = page.locator('table').first();
  await expect(table).toContainText('Root Admin');
  await expect(table).toContainText('Carol');
  // what the gateway has no meaning for is not offered
  await expect(page.getByText('Financial Insights')).toHaveCount(0);
  await expect(page.getByRole('columnheader', { name: 'Access' })).toHaveCount(0);
  await expect(page.getByRole('columnheader', { name: 'Expires' })).toBeVisible();
  await page.getByRole('button', { name: 'Add person' }).click();
  const d = page.locator('dialog');
  await expect(d).toContainText('Retirement Planner');
  await expect(d.getByLabel('Can sign in')).toBeChecked();
  await expect(d).toContainText('Financial Insights');
  await expect(d).toContainText('Modules:');
  await expect(d).not.toContainText('Require two-factor');
  const mods = d.locator('[data-module]');
  await expect(mods).toHaveCount(3);
  for (const label of ['Snapshot', 'Trends', 'Projections']) await expect(d.getByLabel(label)).not.toBeChecked();
  const ys = await mods.evaluateAll((els) => els.map((e) => Math.round(e.getBoundingClientRect().top)));
  expect(new Set(ys).size).toBe(1); // the three toggles sit on one row
  await expect(d).not.toContainText('Stored now'); // Financial Insight runs on the server, so no "not enforced yet" note
  const label = await d.getByText('Money shown as').boundingBox();
  const select = await d.locator('#gMoney').boundingBox();
  expect(Math.abs((label.y + label.height / 2) - (select.y + select.height / 2))).toBeLessThan(label.height); // one line
  expect(select.width).toBeLessThan(200); // a short pulldown, not full width
  await expect(page.locator('dialog')).toContainText('Notes');
  await expect(page.locator('dialog #fExpires')).toBeVisible();
  await expect(page.locator('dialog')).toContainText('12+ characters');
  await page.getByRole('button', { name: 'Close' }).click();
  expect(violations).toEqual([]);
});

// Regression: admin-gateway.css once gave every dialog <input> width:100%, which out-specified the 36px switch in
// admin.css, so each switch stretched to the card, its label was clipped and the dialog scrolled sideways.
for (const [name, width, height] of [['desktop', 1280, 800], ['phone', 390, 800]]) {
  test(`Add person dialog (${name}): switches stay switch-sized, labels are readable, nothing scrolls sideways`, async ({ page, stack }) => {
    await page.setViewportSize({ width, height });
    await signIn(page, stack, 'admin');
    await page.goto('/gateway/admin');
    await page.getByRole('button', { name: 'Add person' }).click();
    const d = page.locator('dialog');
    await expect(d.locator('.tog')).toHaveCount(4); // Can sign in + Snapshot, Trends, Projections
    if (process.env.DIALOG_SHOT_DIR) await page.screenshot({ path: `${process.env.DIALOG_SHOT_DIR}/add-person-${name}.png` });
    const dlg = await d.evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    expect(dlg.scroll).toBeLessThanOrEqual(dlg.client); // (a) no horizontal overflow
    const form = await d.locator('form').evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }));
    expect(form.scroll).toBeLessThanOrEqual(form.client);
    const rows = await d.locator('.tog').evaluateAll((els) => els.map((el) => {
      const box = el.querySelector('input').getBoundingClientRect(), span = el.querySelector('span');
      const r = document.createRange(); r.selectNodeContents(span);
      const text = r.getBoundingClientRect(), s = span.getBoundingClientRect(), dlgRect = el.closest('dialog').getBoundingClientRect();
      return { label: span.textContent.trim(), switchW: box.width, spanClipped: span.scrollWidth > span.clientWidth,
        textInside: text.left >= box.right - 1 && text.right <= dlgRect.right + 1 && s.width > 0 };
    }));
    for (const row of rows) {
      expect(row.switchW, row.label).toBeLessThan(80); // (b) a normal switch
      expect(row.spanClipped, row.label).toBe(false); // (c) the label is whole...
      expect(row.textInside, row.label).toBe(true); // ...and sits beside its switch, inside the dialog
    }
  });
}

// One Save and one Close, both in the sticky header beside each other, none in a footer: they never scroll away.
for (const [name, width, height] of [['desktop', 1280, 500], ['phone', 390, 600]]) {
  test(`Edit dialog (${name}): Close sits beside the one Save in the header, there is no footer, and both stay on screen when scrolled`, async ({ page, stack }) => {
    await page.setViewportSize({ width, height });
    await signIn(page, stack, 'admin');
    await page.goto('/gateway/admin');
    await page.locator('tr', { hasText: 'Carol' }).getByRole('button', { name: 'Edit' }).click();
    const d = page.locator('dialog');
    await expect(d.getByRole('button', { name: 'Save changes' })).toHaveCount(1);
    await expect(d.getByRole('button', { name: 'Close', exact: true })).toHaveCount(1);
    await expect(d.locator('.foot')).toHaveCount(0);
    await d.evaluate((el) => { el.scrollTop = el.scrollHeight; });
    if (process.env.DIALOG_SHOT_DIR) await page.screenshot({ path: `${process.env.DIALOG_SHOT_DIR}/edit-${name}.png` });
    const [head, close, save] = await Promise.all([d.locator('.dhead'), d.locator('#fCancel'), d.locator('#fSave')].map((l) => l.boundingBox()));
    const dlg = await d.boundingBox();
    for (const b of [close, save]) {
      expect(b.y).toBeGreaterThanOrEqual(dlg.y - 1);
      expect(b.y + b.height).toBeLessThanOrEqual(head.y + head.height + 1); // inside the header, still in view after scrolling
      expect(b.x + b.width).toBeLessThanOrEqual(dlg.x + dlg.width);
    }
    expect(Math.abs(close.y - save.y)).toBeLessThan(4); // side by side
    expect(close.x).toBeLessThan(save.x); // Close, then Save
    await expect(d.locator('#fSave')).toBeInViewport();
    await d.locator('#fCancel').click();
    await expect(d).toBeHidden();
  });
}

test('add a person: a short temporary password is refused, a good one creates them', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  await page.getByRole('button', { name: 'Add person' }).click();
  const dlg = page.locator('dialog');
  await dlg.locator('#fName').fill('Dana Example');
  await dlg.locator('#fUser').fill('dana');
  await dlg.locator('#fPw').fill('short-one');
  await dlg.locator('#fSave').click();
  await expect(dlg.locator('#formErr')).toContainText('at least 12 characters');
  await dlg.locator('#fPw').fill('a long enough temp password');
  await dlg.locator('#fSave').click();
  await expect(page.locator('dialog')).toBeHidden();
  await expect(page.locator('table').first()).toContainText('Dana Example');
});

test('edit: the role changes and the last admin cannot be demoted', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  await page.locator('tr', { hasText: 'Dana Example' }).getByRole('button', { name: 'Edit' }).click();
  const dlg = page.locator('dialog');
  await expect(dlg.locator('#fName')).not.toHaveAttribute('readonly', '');
  await dlg.locator('#fRole').selectOption('admin');
  await dlg.locator('#fSave').click();
  await expect(page.locator('dialog')).toBeHidden();
  await expect(page.locator('tr', { hasText: 'Dana Example' })).toContainText('admin');
  // demote her again, then try to demote the only remaining admin (root): refused with the store's message
  await page.locator('tr', { hasText: 'Dana Example' }).getByRole('button', { name: 'Edit' }).click();
  await page.locator('dialog #fRole').selectOption('user');
  await page.locator('dialog #fSave').click();
  await expect(page.locator('dialog')).toBeHidden();
  await page.locator('tr', { hasText: 'Root Admin' }).getByRole('button', { name: 'Edit' }).click();
  await page.locator('dialog #fRole').selectOption('user');
  await page.locator('dialog #fSave').click();
  await expect(page.locator('dialog #formErr')).toContainText(/last active admin/i);
  await page.getByRole('button', { name: 'Close' }).click();
});

test('edit: name, notes and access end are saved, a past date shows expired, End sessions is offered', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  const row = () => page.locator('tr', { hasText: 'Dana Example' });
  await row().getByRole('button', { name: 'Edit' }).click();
  const dlg = page.locator('dialog');
  await dlg.locator('#fName').fill('Dana Renamed');
  await dlg.locator('#fNotes').fill('contractor, ends in spring');
  await dlg.locator('#fExpires').fill('2020-01-01');
  await dlg.locator('#fSave').click();
  await expect(dlg).toBeHidden();
  await expect(page.locator('tr', { hasText: 'Dana Renamed' })).toContainText('expired');
  await page.locator('tr', { hasText: 'Dana Renamed' }).getByRole('button', { name: 'Edit' }).click();
  await expect(dlg.locator('#fNotes')).toHaveValue('contractor, ends in spring');
  await dlg.locator('details.acts summary').click();
  await expect(dlg.getByRole('button', { name: 'End sessions' })).toBeVisible();
  await dlg.getByRole('button', { name: 'End sessions' }).click();
  await expect(dlg).toBeHidden();
  await page.locator('tr', { hasText: 'Dana Renamed' }).getByRole('button', { name: 'Edit' }).click();
  await dlg.locator('#fExpires').fill('');
  await dlg.locator('#fName').fill('Dana Example');
  await dlg.locator('#fSave').click();
  await expect(dlg).toBeHidden();
  await expect(row()).not.toContainText('expired');
});

test('edit: Maintenance holds the controls and the two-factor note; Can sign in is the enabled state; modules are stored', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  const dlg = page.locator('dialog');
  const open = (name) => page.locator('tr', { hasText: name }).getByRole('button', { name: 'Edit' }).click();
  await open('Dana Example');
  await expect(dlg.getByText('Maintenance')).toBeVisible();
  await expect(dlg.getByText('Password, sessions and removal')).toHaveCount(0);
  await dlg.getByText('Maintenance').click();
  await expect(dlg).toContainText('Two-factor sign-in is always required on this server.');
  await expect(dlg.getByRole('button', { name: 'Disable', exact: true })).toHaveCount(0);
  await expect(dlg.locator('[type=checkbox]#fTotp')).toHaveCount(0);
  await dlg.getByLabel('Trends').check();
  await dlg.getByLabel('Can sign in').uncheck();
  page.once('dialog', (d) => d.dismiss());
  await dlg.locator('#fSave').click();
  await expect(dlg.locator('#formErr')).not.toHaveText('');
  page.once('dialog', (d) => d.accept());
  await dlg.locator('#fSave').click();
  await expect(dlg).toBeHidden();
  await expect(page.locator('tr', { hasText: 'Dana Example' })).toContainText('disabled');
  await open('Dana Example');
  await expect(dlg.getByLabel('Trends')).toBeChecked();
  await expect(dlg.getByLabel('Snapshot')).not.toBeChecked();
  await expect(dlg.getByLabel('Can sign in')).not.toBeChecked();
  await dlg.getByLabel('Can sign in').check();
  await dlg.locator('#fSave').click();
  await expect(dlg).toBeHidden();
  await expect(page.locator('tr', { hasText: 'Dana Example' })).not.toContainText('disabled');
});

test('delete needs the typed username and names the data loss', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  await page.locator('tr', { hasText: 'Dana Example' }).getByRole('button', { name: 'Edit' }).click();
  const dlg = page.locator('dialog');
  await dlg.getByText('Maintenance').click();
  await expect(dlg).toContainText('permanently removes their plans and data');
  const del = dlg.locator('#fDelete');
  await expect(del).toBeDisabled();
  await dlg.locator('#fConfirmDel').fill('dan');
  await expect(del).toBeDisabled();
  await dlg.locator('#fConfirmDel').fill('dana');
  await expect(del).toBeEnabled();
  await del.click();
  await expect(page.locator('dialog')).toBeHidden();
  await expect(page.locator('table').first()).not.toContainText('Dana Example');
});

test('the audit log shows the real admin as the actor', async ({ page, stack }) => {
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin#audit');
  await expect(page.getByRole('heading', { name: 'Admin audit' })).toBeVisible();
  const row = page.locator('tr', { hasText: 'user created' }).filter({ hasText: 'dana' });
  await expect(row.first()).toContainText('root');
  // a laptop-width window shows the whole audit table without sideways scrolling
  await page.setViewportSize({ width: 1280, height: 800 });
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth);
  expect(overflow).toBeLessThanOrEqual(0);
});

test('an ordinary user is refused the console, its scripts and its API', async ({ page, stack }) => {
  await signIn(page, stack, 'user');
  // page.goto follows redirects, so a 403 here also proves the session cookie was sent (no bounce to /login)
  for (const p of ['/gateway/admin', '/gateway/admin/static/users.js', '/gateway/users']) {
    const r = await page.goto(p);
    expect(r.status(), p).toBe(403);
  }
  const status = await page.evaluate(async () => (await fetch('/api/auth/admin/console/users')).status);
  expect(status).toBe(403);
  await page.goto('/');  // and the planner gives them no link to it
  await expect(page.locator('a[href^="/gateway/admin"]')).toHaveCount(0);
});

// Plan links (owner request 2026-11-30): the owner gives a member a copy of a plan file from the server's
// linkable_plans folder, sees the current link, and can remove it. The stack seeds the fictional demo plan there.
test('an admin links a plan to a member, sees the link, and removes it', async ({ page, stack }) => {
  const violations = watchCsp(page);
  page.on('dialog', (d) => d.accept());
  await signIn(page, stack, 'admin');
  await page.goto('/gateway/admin');
  await page.locator('tr', { hasText: 'Carol' }).getByRole('button', { name: 'Edit' }).click();
  const d = page.locator('dialog');
  await d.getByText('Linked plan', { exact: true }).click();
  await expect(d.locator('#gPlanLink')).toContainText('No linked plan');
  await expect(d.locator('#gPlanPick')).toHaveValue('Demo household.rpx');
  await d.getByRole('button', { name: 'Link this plan' }).click();
  await expect(d.locator('#gPlanLink')).toContainText('Linked: Demo household.rpx');
  const audit = await page.evaluate(async () => (await (await fetch('/api/auth/admin/audit')).json()).events.map((e) => e.event));
  expect(audit).toContain('plan linked');
  await d.getByRole('button', { name: 'Remove link' }).click();
  await expect(d.locator('#gPlanLink')).toContainText('No linked plan');
  expect(violations).toEqual([]);
});

for (const [width, height] of [[1440, 900], [1181, 900], [375, 812]]) {
  test(`console labels fit at ${width}px`, async ({ page, stack }) => {
    await page.setViewportSize({ width, height });
    await signIn(page, stack, 'admin');
    await page.goto('/gateway/admin');
    await page.locator('tr', { hasText: 'Carol' }).getByRole('button', { name: 'Edit' }).click();
    await page.locator('dialog details').evaluateAll((els) => els.forEach((e) => { e.open = true; }));
    const m = await measureLabels(page, 'dialog');
    expect(m.detached).toEqual([]);
    expect(m.wrapped, `wrapped labels at ${width}px`).toEqual([]);
  });
}
