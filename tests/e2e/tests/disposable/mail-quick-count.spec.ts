import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('Mail keeps a confirmed unread count before quick access opens', async ({ context, page }, info) => {
  await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  const account = 'inbox@example.test';
  await page.route('**/api/vault/plugins', route => route.fulfill({ json: {
    enabled_builtin: ['mail', 'calendar'],
    settings: { 'app-sidebar': { pinnedRoutes: ['/vault', '/calendar'] } },
  } }));
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, enabled: true }], default_mail: account,
  } }));
  let countRequests = 0;
  await page.route(url => mailApiPath(url) !== null, route => {
    const path = mailApiPath(new URL(route.request().url()))!;
    if (path.endsWith('/counts')) {
      countRequests++;
      return route.fulfill({ json: { INBOX: { total: 17, unread: 4 } } });
    }
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    return route.fulfill({ json: path.endsWith('/messages') ? { messages: [], total: 0 } : [] });
  });
  await page.goto('/@synthetic/knowledge', { waitUntil: 'domcontentloaded' });
  const close = page.getByRole('button', { name: /tanca les notes/i });
  await close.waitFor({ timeout: 2000 }).then(() => close.click()).catch(() => {});
  const more = page.getByRole('button', { name: 'Més aplicacions', exact: true });
  await expect(more).toBeVisible();
  await expect(page.locator('.app-sidebar__nav a[href$="/mail"]')).toHaveCount(0);
  await expect.poll(() => countRequests).toBeGreaterThan(0);
  await more.click();
  const mail = page.getByRole('menuitem', { name: 'Correu', exact: true });
  await expect(mail).toHaveText('4');
  await expect(mail).toHaveAttribute('aria-description', '4 sense llegir');
  await page.screenshot({ path: info.outputPath('mail-quick-count.png') });
});
