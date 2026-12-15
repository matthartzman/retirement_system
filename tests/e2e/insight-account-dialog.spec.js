// W3-01 / V-U4 (system review 2026-12-14): the Financial Insight account picker is a native modal <dialog>.
// Keyboard only: open it, toggle two checkboxes, focus stays inside; a failed save is announced inside the
// dialog; Escape closes it and returns focus to the button that opened it.
//
// Financial Insight has no e2e server of its own, so this serves its real frontend files from disk on a
// fake origin and answers the /api calls with fixed data. Plain @playwright/test: no planner server needed.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..');
const ORIGIN = 'http://insight.test';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.webmanifest': 'application/json' };

const accounts = ['Checking', 'Savings', 'Brokerage'].map((name, i) => ({
  account_key: `acct${i}`, display_name: name, type: i < 2 ? 'Cash' : 'Investment', active: true,
  enabled: { networth: true, holdings: true, flows: true },
}));
const balances = {
  dates: ['2026-01-31', '2026-02-28'], accounts,
  series: { acct0: [1000, 1100], acct1: [2000, 2100], acct2: [5000, 5200] },
};

async function openInsight(page, prefsStatus) {
  const posts = [];
  await page.route(`${ORIGIN}/**`, async (route) => {
    const url = new URL(route.request().url());
    const p = url.pathname;
    if (p === '/api/balances') return route.fulfill({ json: balances });
    if (p === '/api/account-prefs') {
      posts.push(route.request().postDataJSON());
      return prefsStatus === 200 ? route.fulfill({ json: { success: true } })
        : route.fulfill({ status: prefsStatus, json: { success: false, error: 'Forbidden' } });
    }
    if (p === '/api/history') return route.fulfill({ json: [{ as_of_date: '2026-02-28', source: 'monarch' }] });
    if (p.startsWith('/api/')) return route.fulfill({ json: {} });
    // Same mapping as financial_trends_reporter/main.py: tokens and shared helpers come from the planner's frontend.
    const file = p === '/tokens.css' ? path.join(ROOT, 'frontend', 'shared', 'tokens.css')
      : p === '/shared/runtime_history.js' ? path.join(ROOT, 'frontend', 'js', 'runtime_history.js')
      : p.startsWith('/shared/') ? path.join(ROOT, 'frontend', p.slice(1))
      : path.join(ROOT, 'financial_trends_reporter', 'frontend', p === '/' ? 'index.html' : p.slice(1));
    if (!fs.existsSync(file) || !fs.statSync(file).isFile()) return route.fulfill({ status: 404, body: '' });
    return route.fulfill({ body: fs.readFileSync(file), contentType: MIME[path.extname(file)] || 'application/octet-stream' });
  });
  await page.goto(`${ORIGIN}/`);
  return posts;
}

test('account dialog: keyboard toggles keep focus inside, Escape returns focus to the button', async ({ page }) => {
  const posts = await openInsight(page, 200);
  const button = page.locator('button[data-acct-chart="networth"]');
  await button.focus();
  await page.keyboard.press('Enter');
  const dialog = page.locator('dialog#acctPop');
  await expect(dialog).toBeVisible();
  expect(await dialog.evaluate((d) => d.matches(':modal'))).toBe(true);

  await dialog.locator('input[data-key="acct0"]').focus();
  await page.keyboard.press('Space');
  await expect(dialog.locator('input[data-key="acct0"]')).toBeFocused();
  await page.keyboard.press('Tab');
  await page.keyboard.press('Tab');   // acct1, then acct2
  await page.keyboard.press('Space');
  await expect.poll(() => posts.length).toBe(2);
  expect(await dialog.evaluate((d) => d.contains(document.activeElement))).toBe(true);
  await expect(dialog.locator('input:focus')).toHaveCount(1);

  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(button).toBeFocused();
});

test('account dialog: a rejected save is announced inside the dialog', async ({ page }) => {
  await openInsight(page, 403);
  await page.locator('button[data-acct-chart="networth"]').click();
  const dialog = page.locator('dialog#acctPop');
  await dialog.locator('input[data-key="acct0"]').click();
  const alert = dialog.getByRole('alert');
  await expect(alert).toContainText("Couldn't save the account selection");
  await expect(alert).toContainText('Forbidden');
});
