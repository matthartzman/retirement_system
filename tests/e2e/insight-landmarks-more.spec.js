// W3-05 (system review 2026-12-14, R1214-UX-10): Financial Insight has a <main> landmark reached by a skip link, and
// the More button of a phone held sideways is a disclosure (a button that shows a list of plain buttons), not an ARIA
// menu. Escape closes the list and returns focus to More. The planner's guided steps are a navigation landmark.
//
// Like insight-account-dialog.spec.js, this serves Financial Insight's real frontend files from disk on a fake origin
// and answers the /api calls with fixed data. /api/whoami says "remote", so Sign out and Fingerprint sign-in move into
// More on a short landscape screen.
import { test, expect } from '@playwright/test';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = path.resolve(fileURLToPath(new URL('.', import.meta.url)), '..', '..');
const ORIGIN = 'http://insight.test';
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.webmanifest': 'application/json' };

async function serve(page, routeFile) {
  await page.route(`${ORIGIN}/**`, async (route) => {
    const p = new URL(route.request().url()).pathname;
    if (p === '/api/whoami') return route.fulfill({ json: { listener: 'remote' } });
    if (p === '/api/history') return route.fulfill({ json: [{ as_of_date: '2026-02-28', source: 'monarch' }] });
    if (p.startsWith('/api/')) return route.fulfill({ json: {} });
    const file = routeFile(p);
    if (!fs.existsSync(file) || !fs.statSync(file).isFile()) return route.fulfill({ status: 404, body: '' });
    return route.fulfill({ body: fs.readFileSync(file), contentType: MIME[path.extname(file)] || 'application/octet-stream' });
  });
}

// Same mapping as financial_trends_reporter/main.py: tokens and shared helpers come from the planner's frontend.
const insightFile = (p) => (p === '/tokens.css' ? path.join(ROOT, 'frontend', 'shared', 'tokens.css')
  : p === '/shared/runtime_history.js' ? path.join(ROOT, 'frontend', 'js', 'runtime_history.js')
  : p.startsWith('/shared/') ? path.join(ROOT, 'frontend', p.slice(1))
  : path.join(ROOT, 'financial_trends_reporter', 'frontend', p === '/' ? 'index.html' : p.slice(1)));

test('Financial Insight: the first Tab reaches a skip link that moves focus into <main>', async ({ page }) => {
  await serve(page, insightFile);
  await page.goto(`${ORIGIN}/`);
  await expect(page.getByRole('main')).toHaveCount(1);
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'Skip to main content' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.locator('#fiMain')).toBeFocused();
  expect(await page.locator('#fiMain').evaluate((m) => m.contains(document.getElementById('scopeBar')))).toBe(false);
});

test('Financial Insight on a phone held sideways: More is a disclosure and Escape returns focus to it', async ({ page }) => {
  await page.setViewportSize({ width: 844, height: 390 });
  await serve(page, insightFile);
  await page.goto(`${ORIGIN}/`);
  const more = page.locator('#moreBtn');
  await expect(more).toBeVisible();
  await expect(page.getByRole('menu')).toHaveCount(0);
  await more.click();
  await expect(more).toHaveAttribute('aria-expanded', 'true');
  const items = page.locator('#moreMenu button');
  await expect(items).toHaveText(['Sign out', 'Fingerprint sign-in']);
  await expect(items.first()).toBeFocused();
  await expect(page.getByRole('menuitem')).toHaveCount(0);
  await page.keyboard.press('Tab');
  await expect(items.nth(1)).toBeFocused();   // plain buttons: Tab moves through them
  await page.keyboard.press('Escape');
  await expect(page.locator('#moreMenu')).toBeHidden();
  await expect(more).toHaveAttribute('aria-expanded', 'false');
  await expect(more).toBeFocused();
});
