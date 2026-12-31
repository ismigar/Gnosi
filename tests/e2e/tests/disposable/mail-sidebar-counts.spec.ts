import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('folder counts and app badges follow confirmed reads across selections and draft changes', async ({ context, page }, testInfo) => {
  test.setTimeout(90_000);
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'mail@example.test';
  let unread = 2;
  let drafts = 1;
  let reads = 0;
  const saves: (string | undefined)[] = [];
  let finishRead = () => {};
  const waitForRead = new Promise<void>(resolve => { finishRead = resolve; });
  const rows = ['First message', 'Second message'].map((subject, index) => ({
    account, subject, id: 'imap_' + (index + 1), imap_uid: String(index + 1), imap_folder: 'INBOX',
    source: 'imap', type: 'Received', sender: 'Ada <ada@example.test>', recipient: account,
    date: '2026-10-17T08:00:00Z', timestamp: 1_792_224_000 - index, is_read: index === 1,
    is_starred: false, has_attachments: false, snippet: 'Preview',
  }));
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
  } }));
  await page.route('**/api/system/notifications?*', route => route.fulfill({ json: {
    items: ['calendar', 'mail', 'contacts'].map(view => ({
      id: view, action_target: { view }, category: 'system', is_read: false, title: view,
    })),
    unread_count: 3, total: 3, has_more: false, offset: 0, limit: 20,
  } }));
  await page.route('**/reader/inventory*', route => route.fulfill({ json: { count: 7, unread_count: 7, feeds: [] } }));
  await page.route(url => mailApiPath(url) !== null, async route => {
    const path = mailApiPath(new URL(route.request().url()))!;
    const reply = (json: unknown) => route.fulfill({ json });
    if (path === '/api/mail/messages') return reply({ messages: rows, total: rows.length });
    if (path === '/api/mail/counts') return reply({
      INBOX: { total: 4, unread }, all: { total: 150, unread: unread + 104 }, DRAFTS: { total: drafts, unread: 0 },
    });
    if (path.endsWith('/read')) {
      reads++;
      await waitForRead;
      unread--;
      rows[0]!.is_read = true;
      return reply({ status: 'success' });
    }
    const row = rows.find(item => path.endsWith('/' + item.id));
    if (row) return reply({ ...row, body_text: row.subject + ' contents', attachments: [] });
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    if (path.endsWith('/tags') || path.endsWith('/views')) return reply([]);
    if (path.endsWith('/drafts')) {
      saves.push((route.request().postDataJSON() as { draft_id?: string }).draft_id);
      drafts = 2;
      return reply({ status: 'success', draft_id: 'draft_demo', imap_uid: '5' });
    }
    if (path.endsWith('/drafts/draft_demo')) {
      drafts = 1;
      return reply({ status: 'deleted' });
    }
    return reply({});
  });
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  const closeNotes = page.getByRole('button', { name: 'Close release notes' });
  await closeNotes.waitFor({ timeout: 3000 }).then(() => closeNotes.click()).catch(() => {});
  const list = page.locator('[data-role="mail-list-scroll"]');
  const folder = (name: string) => page.locator('.mail-workspace__mailboxes button').filter({ hasText: name }).last();
  const badge = (route: string) => page.locator('.app-sidebar__nav a[href$="/' + route + '"]');
  await expect(list.getByText('First message', { exact: true })).toBeVisible({ timeout: 30_000 });
  await expect(folder('Inbox')).toContainText('2');
  await expect(folder('All mail')).toContainText('106');
  await expect(badge('mail')).toHaveText('2');
  await expect.soft(badge('mail')).toHaveAttribute('aria-description', '2 unread');
  await page.screenshot({ path: testInfo.outputPath('before.png') });
  await list.getByText('First message', { exact: true }).click();
  await expect.poll(() => reads).toBe(1);
  await page.keyboard.press('ArrowDown'); await page.keyboard.press('Enter');
  await expect(page.locator('.mail-workspace__detail')).toContainText('Second message');
  finishRead();
  await expect(folder('Inbox')).toContainText('1');
  await page.screenshot({ path: testInfo.outputPath('after.png') });
  await expect(folder('All mail')).toContainText('105');
  await expect(folder('Drafts')).toContainText('1');
  await expect(badge('mail')).toHaveText('1');
  await expect.soft(badge('mail')).toHaveAttribute('aria-description', '1 unread');
  await page.locator('.mail-workspace__mailboxes').getByRole('button', { name: 'Compose' }).click();
  const subject = page.getByPlaceholder('No subject');
  await subject.fill('Synthetic draft');
  await expect(folder('Drafts')).toContainText('2', { timeout: 8000 });
  await subject.fill('Updated draft');
  await expect.poll(() => saves.length).toBe(2);
  expect(saves).toEqual([undefined, 'draft_demo']);
  await expect(badge('mail')).toHaveText('1');
  await page.screenshot({ path: testInfo.outputPath('draft.png') });
  await page.locator('.mail-workspace__detail').getByRole('button', { name: 'Discard' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Discard' }).click();
  await expect(folder('Drafts')).toContainText('1');
  await expect(subject).toBeHidden();
  expect(audit.externalRequests).toEqual([]);
});

test('the app counts only visible inboxes and clears notification badges after acknowledgement', async ({ context, page }, testInfo) => {
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  const primary = 'personal@example.test';
  const secondary = 'feina@example.test';
  const requested = new Set<string>();
  let notified = true;
  await page.route('**/api/vault/plugins', route => route.fulfill({
    json: {
      enabled_builtin: ['mail', 'calendar', 'feeds-reader'],
      settings: { 'app-sidebar': { pinnedRoutes: ['/vault', '/calendar', '/mail'] } },
    },
  }));
  await page.route('**/reader/inventory*', route => route.fulfill({ json: { count: 7, unread_count: 7, feeds: [] } }));
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: primary }, { email: secondary }, { email: 'off@example.test', enabled: false }],
    emails: [{ username: primary.toUpperCase() }], default_mail: primary,
  } }));
  await page.route('**/api/system/notifications?*', route => route.fulfill({ json: {
    items: notified ? [{ id: 'event', action_target: { view: 'calendar' }, category: 'calendar', is_read: false, title: 'Reunió' }] : [],
    unread_count: Number(notified), total: Number(notified), has_more: false, offset: 0, limit: 20,
  } }));
  await page.route('**/api/system/notifications/read-all', route => {
    notified = false;
    return route.fulfill({ json: { status: 'ok', updated: 1 } });
  });
  await page.route(url => mailApiPath(url) !== null, route => {
    const url = new URL(route.request().url());
    const path = mailApiPath(url)!;
    if (path.endsWith('/counts')) {
      const account = url.searchParams.get('email') || '';
      requested.add(account);
      return route.fulfill({ json: {
        INBOX: { total: 14, unread: account === primary ? 2 : 3 },
        all: { total: 203, unread: 106 }, DRAFTS: { total: 1, unread: 0 },
      } });
    }
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    if (path.endsWith('/messages')) return route.fulfill({ json: {
      messages: ['Reunió de dijous', 'Proposta de calendari'].map((subject, index) => ({
        account: primary, subject, id: 'imap_' + (index + 1), imap_uid: String(index + 1), imap_folder: 'INBOX',
        source: 'imap', type: 'Received', sender: 'Ada <ada@example.test>', recipient: primary,
        date: '2026-10-17T08:00:00Z', timestamp: 1_792_224_000 - index, is_read: false,
        is_starred: false, has_attachments: false, snippet: 'Bon dia',
      })), total: 2,
    } });
    return route.fulfill({ json: [] });
  });
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  const close = page.getByRole('button', { name: /tanca les notes/i });
  await close.waitFor({ timeout: 2000 }).then(() => close.click()).catch(() => {});
  const mail = page.locator('.app-sidebar__nav a[href$="/mail"]');
  const boxes = page.locator('.mail-workspace__mailboxes');
  await expect(mail).toHaveText('5', { timeout: 15_000 });
  await expect(boxes.getByRole('button', { name: /Safata d.entrada/ })).toContainText('2');
  expect(requested).toEqual(new Set([primary, secondary]));
  await page.getByRole('button', { name: 'Notificacions', exact: true }).click();
  await page.getByRole('button', { name: 'Marcar-les totes com a llegides' }).click();
  await expect(mail).toHaveText('5');
  const selector = boxes.locator('button[aria-expanded]').first();
  await selector.click();
  await boxes.getByRole('switch', { name: /feina@example.test/ }).click();
  await expect(mail).toHaveText('2');
  await boxes.getByRole('switch', { name: /personal@example.test/ }).click();
  await expect(mail.locator('.app-sidebar__badge')).toHaveCount(0);
  await boxes.getByRole('switch', { name: /personal@example.test/ }).click();
  await expect(mail).toHaveText('2');
  await selector.click();
  await page.screenshot({ path: testInfo.outputPath('comptadors.png') });
  expect(audit.externalRequests).toEqual([]);
  expect(audit.unknownApiRequests).toEqual([]);
});
