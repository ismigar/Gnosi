import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

const account = 'second+team@example.test';
const mail = { view: 'mail', account, imap_uid: '42', uidvalidity: '72', internet_message_id: 'target@example.test' };

test('notification opens exact mail detail and accepts a second desktop click', async ({ context, page }) => {
  await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const details: string[] = [];
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: 'other@example.test' }, { email: account }], default_mail: 'other@example.test',
  } }));
  await page.route('**/api/system/notifications?*', route => route.fulfill({ json: {
    items: [{ id: 'notice', title: 'Open this item', category: 'mail', is_read: false,
      action_target: mail }],
    unread_count: 1, total: 1, has_more: false, offset: 0, limit: 20,
  } }));
  await page.route('**/api/system/notifications/*/read', route => route.fulfill({ json: { status: 'ok' } }));
  await page.route(url => mailApiPath(url) !== null, route => {
    const url = new URL(route.request().url());
    const path = mailApiPath(url)!;
    const reply = (json: unknown) => route.fulfill({ json });
    if (path.endsWith('/messages')) return reply({ messages: [], total: 0 });
    if (path.endsWith('/counts')) return reply({ INBOX: { total: 1, unread: 1 } });
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    const uid = /messages\/imap_(\d+)$/u.exec(path)?.[1];
    if (!uid) return reply([]);
    details.push([url.searchParams.get('email'), url.searchParams.get('folder'), uid].join('/'));
    return reply({ id: 'imap_' + uid, imap_uid: uid, source: 'imap', account, imap_folder: 'INBOX',
      uidvalidity: '72', internet_message_id: 'target@example.test', thread_id: 'imap_' + uid,
      sender: 'Ada <ada@example.test>', subject: 'Actual message ' + uid, is_read: true,
      body_text: 'Notification body ' + uid, attachments: [], date: '2031-07-01T11:00:00Z' });
  });
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  const close = page.getByRole('button', { name: /close release notes|tanca les notes/i });
  await close.waitFor({ timeout: 2000 }).then(() => close.click()).catch(() => {});
  await page.getByRole('button', { name: /^(Notifications|Notificacions)$/i }).click();
  await page.getByText('Open this item').click();
    await expect(page.getByText('Notification body 42')).toBeVisible({ timeout: 8000 });
    expect(details).toEqual([account + '/INBOX/42']);
  await page.screenshot({ path: test.info().outputPath('mail-opened.png') });
  await page.evaluate(actionTarget => {
    window.dispatchEvent(new CustomEvent('navigate-notification', { detail: { actionTarget } }));
  }, { ...mail, imap_uid: '51' });
    await expect(page.getByText('Notification body 51')).toBeVisible();
    expect(details.at(-1)).toBe(account + '/INBOX/51');
    await page.evaluate(actionTarget => {
      window.dispatchEvent(new CustomEvent('navigate-notification', { detail: { actionTarget } }));
    }, { ...mail, uidvalidity: '71' });
    await expect(page.locator('[data-mail-reader-error="message"]')).toBeVisible();
    await expect(page.getByText('Notification body 42')).toHaveCount(0);
});
