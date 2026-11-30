// Header notice tray (owner request 2026-11-30): transient notices live in the header row only.
// A notice must never push the page down: the main area starts at the same place with and without notices, an
// error opens the overlay panel (keyboard closable), and the phone header stays one row.
import { test, expect } from './fixtures.js';
import { openCurrentPlan } from './helpers.js';

const mainTop = (page) => page.evaluate(() => Math.round(document.querySelector('main').getBoundingClientRect().top));

for (const [width, height] of [[1440, 900], [375, 812]]) {
  test(`notices stay in the header row at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height });
    await openCurrentPlan(page);
    const chip = page.locator('#noticeChip');
    await expect(chip).toBeVisible();
    const headerHeight = await page.locator('header').evaluate((h) => h.getBoundingClientRect().height);
    const before = await mainTop(page);

    await page.evaluate(() => window.showMessage('A test problem that must not push the page down', 'error'));
    await expect(page.locator('#noticePanel')).toBeVisible();          // errors open the panel
    await expect(chip).toHaveAttribute('aria-expanded', 'true');
    await expect(chip.locator('.notice-icon')).toHaveText('✕');  // shape, not only colour
    expect(await mainTop(page)).toBe(before);
    expect(await page.locator('header').evaluate((h) => h.getBoundingClientRect().height)).toBe(headerHeight);
    await expect(page.locator('#actionMessage')).toContainText('A test problem');

    await page.keyboard.press('Escape');
    await expect(page.locator('#noticePanel')).toBeHidden();
    await expect(chip).toBeFocused();
    await page.keyboard.press('Enter');                                 // keyboard reaches the panel too
    await expect(page.locator('#noticePanel')).toBeVisible();
  });
}

test('snooze quiets warnings but the chip stays', async ({ page }) => {
  await openCurrentPlan(page);
  await page.evaluate(() => window.showMessage('Unsaved edits test', 'warn', { persistent: true }));
  await page.locator('#noticeChip').click();
  await page.locator('#noticeSnoozeBtn').click();
  await expect(page.locator('#noticePanel')).toBeHidden();
  await expect(page.locator('#noticeChip')).toHaveClass(/snoozed/);
  await expect(page.locator('#noticeChip .notice-text')).toHaveText('Notices snoozed');
});
