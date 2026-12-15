// "Needs your action" dismissals (R1214-UX-02, W2-04): a failed dismissal says so, and a successful one keeps keyboard
// focus inside the list instead of dropping it to <body>. The check is stubbed so the test does not depend on the plan.
import { test, expect } from './fixtures.js';
import { openCurrentPlan } from './helpers.js';

const item = (n) => ({ kind: 'import', step: 'system_configuration', count: 1, reason: `Import problem ${n}.`,
  go: { step: 'system_configuration' }, keys: [`k${n}`] });

async function openList(page, { failDismiss }) {
  let open = [1, 2, 3].map(item);
  await page.route('**/api/attention', (route) => route.fulfill({ json: { success: true, failed: [], items: open,
    steps: open.length ? { system_configuration: { count: open.length, reason: 'x' } } : {} } }));
  await page.route('**/api/attention/dismiss', async (route) => {
    if (failDismiss) return route.fulfill({ status: 500, json: { success: false, error: 'boom' } });
    const { keys } = route.request().postDataJSON();
    open = open.filter((i) => !i.keys.some((k) => keys.includes(k)));
    return route.fulfill({ json: { success: true } });
  });
  await openCurrentPlan(page);
  await page.evaluate(() => window.setStep('start'));
  await expect(page.locator('#attentionList li')).toHaveCount(3);
}

test('a dismissal that fails shows an error and leaves the item in place', async ({ page }) => {
  await openList(page, { failDismiss: true });
  await page.locator('#attentionList li').nth(1).getByRole('button', { name: 'Dismiss' }).click();
  await expect(page.locator('#noticePanel')).toBeVisible();
  await expect(page.locator('#actionMessage')).toContainText('Could not save that');
  await expect(page.locator('#attentionList li')).toHaveCount(3);
});

test('a dismissal made with the keyboard keeps focus inside the list', async ({ page }) => {
  await openList(page, { failDismiss: false });
  const first = page.locator('#attentionList li').first().getByRole('button', { name: 'Dismiss' });
  await first.focus();
  await page.keyboard.press('Enter');
  await expect(page.locator('#attentionList li')).toHaveCount(2);
  const inside = () => page.evaluate(() => !!document.activeElement?.closest('#attentionList'));
  await expect.poll(inside).toBe(true);
  await expect.poll(() => page.evaluate(() => document.activeElement?.textContent)).toBe('Go there'); // the next item's first button
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter'); // the keyboard can carry on from where it landed
  await expect(page.locator('#attentionList li')).toHaveCount(1);
  await page.keyboard.press('Tab');
  await page.keyboard.press('Enter');
  await expect(page.locator('#attentionList')).toContainText('Nothing needs your action');
  await expect.poll(inside).toBe(true);
});
