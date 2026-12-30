import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';

test('the embedded reader displays the first EPUB chapter', async ({ page }) => {
  const assets = new URL('../../../../frontend/public/zotero-reader/', import.meta.url);
  await page.route('**/*', route => {
    const url = new URL(route.request().url());
    if (url.origin !== 'https://reader.test') return route.abort();
    if (url.pathname === '/') return route.fulfill({
      contentType: 'text/html',
      body: '<iframe width="960" height="640" src="/host.html"></iframe>',
    });
    const file = url.pathname === '/embedded.epub'
      ? new URL('./embedded.epub', import.meta.url)
      : new URL(url.pathname.slice(1), assets);
    return route.fulfill({ path: fileURLToPath(file) });
  });
  await page.goto('https://reader.test/');
  await page.evaluate(() => {
    window.frames[0]!.postMessage({
      target: 'zotero-reader', type: 'init',
      payload: { kind: 'epub', pdfUrl: '/embedded.epub', annotations: [] },
    }, location.origin);
  });
  const content = page.frameLocator('iframe').frameLocator('#primary-view iframe');
  await expect(content.getByText('An embedded chapter')).toBeVisible();
});
