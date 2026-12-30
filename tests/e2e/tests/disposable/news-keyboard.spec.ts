import { expect, test } from '@playwright/test';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('article keyboard navigation in the dashboard and detached reader', async ({ context, page }, testInfo) => {
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  const articles = [11, 12].map(id => ({
    id, title: 'News ' + id, source_id: 7, source_name: 'Daily', is_read: true,
    created_at: '2026-08-30T12:00:00Z', url: 'https://example.test/news',
  }));
  await context.route(url => url.pathname.startsWith('/api/') && url.pathname.includes('/reader/'), route => {
    const path = new URL(route.request().url()).pathname.split('/reader/')[1];
    const row = articles.find(item => path === 'articles/' + item.id);
    return route.fulfill({ json: row ? { ...row, content: '<p>Story</p>'.repeat(120) }
      : path === 'articles' ? articles : path === 'inventory' ? { count: 0, feeds: [] } : [] });
  });
  await page.goto('/@synthetic/reader', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Close release notes' }).click({ timeout: 2300 }).catch(() => {});
  const row = page.locator('[data-article-id="11"]');
  await row.focus();
  await page.keyboard.press('Enter');
  const pane = page.locator('[data-visit-scroll="article-11"]');
  await expect(pane).toBeFocused({ timeout: 3000 });
  await expect(pane.frameLocator('iframe').locator('p').first()).toBeVisible();
  await page.keyboard.press('ArrowDown');
  await expect.poll(() => pane.evaluate(node => node.scrollTop)).toBeGreaterThan(0);
  await page.keyboard.press('ArrowUp');
  await expect.poll(() => pane.evaluate(node => node.scrollTop)).toBe(0);
  await page.screenshot({ path: testInfo.outputPath('reading.png') });
  await pane.frameLocator('iframe').locator('p').first().click();
  await page.keyboard.press('Escape');
  await expect(row).toBeFocused();
  await page.keyboard.press('ArrowDown');
  const next = page.locator('[data-article-id="12"]');
  await expect(next).toBeFocused();
  const opened = context.waitForEvent('page', { timeout: 5000 });
  await page.keyboard.press('Meta+Enter');
  const popup = await opened;
  await expect(popup.getByRole('heading', { name: 'News 12' })).toBeVisible();
  await expect(popup.frameLocator('iframe').locator('p').first()).toBeVisible();
  await popup.screenshot({ path: testInfo.outputPath('window.png') });
  await popup.keyboard.press('ArrowDown');
  await expect.poll(() => popup.locator('article').evaluate(node => node.parentElement!.scrollTop)).toBeGreaterThan(0);
  await popup.keyboard.down('Escape');
  await expect.poll(() => popup.isClosed()).toBe(true);
  await expect(next).toBeFocused();
  await page.bringToFront();
  await page.keyboard.press('Enter');
  await expect(page.locator('[data-visit-scroll="article-12"]')).toBeFocused();
  const fromBody = context.waitForEvent('page', { timeout: 5000 });
  await page.keyboard.press('Meta+Enter');
  const second = await fromBody;
  await expect(second.getByRole('heading', { name: 'News 12' })).toBeVisible();
  await second.frameLocator('iframe').locator('p').first().click();
  await second.keyboard.down('Escape');
  await expect.poll(() => second.isClosed()).toBe(true);
  await expect(next).toBeFocused();
  await expect(page.locator('article')).toHaveCount(0);
  expect(audit.externalRequests).toEqual([]);
});
