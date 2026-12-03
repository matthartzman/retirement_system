// Draw Forecast page smoke test (design 8.2, 11, 13): the page renders against a built sample plan, turning the switch
// off hides the nav step, and Reserve Requirements (a hard dependency) cannot be left off while Draw Forecast is on.
// Every route is the real one; the switches are put back afterwards because a worker's server is shared.
import { test, expect } from './fixtures.js';
import { openCurrentPlan, navigateToStep, ensureWorkbookBuilt } from './helpers.js';

const H = { 'X-User-Role': 'admin' };
const navEntry = (page) => page.locator('[data-step-id="draw_forecast"]');

async function setFeature(page, key, on) {
  const resp = await page.request.post('/api/plan/feature', { headers: H, data: { key, on } });
  expect(resp.ok(), `${key} -> ${resp.status()} ${await resp.text()}`).toBeTruthy();
}

test('draw forecast page: renders, hides when off, keeps Reserve Requirements on', async ({ page }) => {
  test.setTimeout(420_000);
  const errors = [];
  page.on('pageerror', (e) => errors.push(String(e)));
  page.on('console', (m) => {
    if (m.type() === 'error' && !m.text().includes('Failed to load resource')) errors.push(m.text());
  });

  await openCurrentPlan(page);
  await ensureWorkbookBuilt(page);
  await openCurrentPlan(page);

  // On by default: the step is in the nav under Analyze and the page shows the three sections and the limits.
  await expect(navEntry(page)).toHaveCount(1);
  await expect(navEntry(page).locator('xpath=ancestor::details//summary')).toContainText('Analyze');
  await navigateToStep(page, 'draw_forecast', 'Draw Forecast');
  const pane = page.locator('#mainPane');
  await expect(pane.getByRole('heading', { name: /Next \d+ months/ })).toBeVisible({ timeout: 15_000 });
  await expect(pane.getByRole('heading', { name: 'By year' })).toBeVisible();
  await expect(pane.getByRole('heading', { name: 'This year so far' })).toBeVisible();
  await expect(pane.getByRole('heading', { name: 'Limits of this forecast' })).toBeVisible();
  await expect(pane.getByRole('button', { name: 'Export CSV' })).toBeEnabled();

  // Reserve Requirements is a hard dependency: its switch reads as required rather than as a free choice.
  await navigateToStep(page, 'optional_functions', 'Plan Features');
  const reserveRow = page.locator('.opt-module-row', { hasText: 'Reserve Requirements' }).first();
  await expect(reserveRow).toContainText('Required by Draw Forecast');

  // Leaving it off does not take: the catalog keeps it on and the row says it was enabled for Draw Forecast.
  await setFeature(page, 'reserve_requirements', false);
  try {
    await openCurrentPlan(page);
    await navigateToStep(page, 'optional_functions', 'Plan Features');
    await expect(reserveRow).toContainText('Auto-enabled');
    await expect(reserveRow).toContainText('Draw Forecast');
    expect((await (await page.request.get('/api/draw-forecast', { headers: H })).json()).enabled).toBe(true);
  } finally {
    await setFeature(page, 'reserve_requirements', true);
  }

  // Turning the switch off hides the step; turning it on again restores it.
  await setFeature(page, 'draw_forecast', false);
  try {
    await openCurrentPlan(page);
    await expect(navEntry(page)).toHaveCount(0);
  } finally {
    await setFeature(page, 'draw_forecast', true);
  }
  await openCurrentPlan(page);
  await expect(navEntry(page)).toHaveCount(1);
  expect(errors, 'console errors').toEqual([]);
});

// Financial Insight's "Next planned draw" card links to the Planner at /#draw_forecast (design 14).
test('the Insights link opens the Draw Forecast page once the plan is open', async ({ page }) => {
  await page.goto('/#draw_forecast');
  await expect(page.locator('#appStatus')).toHaveText('Ready', { timeout: 30_000 });
  await page.getByRole('button', { name: 'Open Current Plan' }).click();
  await expect(page.locator('#mainPane').getByRole('heading', { name: 'Draw Forecast' }).first()).toBeVisible({ timeout: 30_000 });
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('');
});
