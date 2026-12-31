import { expect, test, type Page } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

for (const trigger of ['row', 'reader', 'reader after navigation', 'keyboard', 'archive after read', 'archive during read', 'archive refused before read'] as const) {
  const archive = trigger.startsWith('archive');
  const lateRead = trigger === 'archive refused before read';
  const action = archive ? 'archive' : 'trash';
  test('mail action from ' + trigger + ' updates before the provider responds', async ({ context, page }, testInfo) => {
    const audit = await installDisposableNetwork(context);
    await seedDisposableBrowser(context);
    await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
    const account = 'mail@example.test';
    const rows = ['First letter', 'Another letter', 'Last letter'].map((subject, index) => ({
      account, subject, id: 'imap_' + (index + 1), thread_id: 'imap_' + (index + 1),
      imap_uid: String(index + 1), imap_folder: 'INBOX', source: 'imap', type: 'Received',
      sender: 'Ada <ada@example.test>', recipient: account, date: '2026-10-17T08:00:00Z',
      timestamp: 1_792_224_000 - index, is_read: index !== 0 || (trigger !== 'row' && !archive),
      is_starred: false, has_attachments: false, snippet: 'Summary',
    }));
    let finish!: () => void;
    const pending = new Promise<void>(resolve => { finish = resolve; });
    const requests: string[] = [];
    let completed = false;
    let reads = 0;
    let readConfirmed = false;
    let allowRead!: () => void;
    const readGate = new Promise<void>(resolve => { allowRead = resolve; });
    await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
      mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
    } }));
    await page.route(url => mailApiPath(url) !== null, async route => {
      const url = new URL(route.request().url());
      const path = mailApiPath(url)!;
      const reply = (json: unknown) => route.fulfill({ json });
      if (path === '/api/mail/messages') return reply({ messages: rows, total: rows.length });
      if (path === '/api/mail/counts') return reply({
        INBOX: { total: 10, unread: readConfirmed ? 1 : 2 }, all: { total: 20, unread: readConfirmed ? 10 : 11 },
      });
      if (path.endsWith('/read')) {
        reads++;
        if (trigger === 'archive during read' || lateRead) await readGate;
        readConfirmed = true;
        return reply({ status: 'success' });
      }
      if (path.endsWith('/' + action)) {
        requests.push(path);
        await pending;
        completed = true;
        if (trigger !== 'keyboard') return route.fulfill({ status: 403, json: { detail: 'Refused' } });
        rows.shift();
        return reply({ status: 'success' });
      }
      const row = rows.find(item => path.endsWith('/' + item.id));
      if (row) return reply({ ...row, body_text: 'Message ' + row.subject, attachments: [] });
      if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
      if (path.endsWith('/tags') || path.endsWith('/views')) return reply([]);
      return reply({});
    });
    if (archive) await page.clock.install();
    await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
    const list = page.locator('[data-role="mail-list-scroll"]');
    const first = list.getByText('First letter', { exact: true });
    const detail = page.locator('.mail-workspace__detail');
    const folder = (name: string) => page.locator('.mail-workspace__mailboxes button').filter({ hasText: name }).last();
    await expect(first).toBeVisible({ timeout: 20_000 });
    const close = page.getByRole('button', { name: 'Close release notes' });
    if (await close.count()) await close.click();
    await expect(folder('Inbox')).toContainText('2');
    try {
      if (trigger === 'row') {
        await first.hover();
        await list.locator('[data-mail-index="0"]').getByRole('button', { name: 'Delete', exact: true }).click();
      } else {
        await first.click();
        await expect(detail).toContainText('First letter');
        if (archive) {
          await expect.poll(() => reads).toBe(1);
          await expect(folder('Inbox')).toContainText('1');
          if (trigger === 'archive after read') await expect.poll(() => readConfirmed).toBe(true);
          const archiveButton = detail.getByRole('button', { name: 'Archive', exact: true });
          await archiveButton.click();
          await expect(first).toHaveCount(0);
          expect(requests).toEqual([]);
          if (trigger === 'archive after read') {
            await page.keyboard.press('Meta+z');
            await expect(first).toBeVisible();
            await expect(detail).toContainText('First letter');
            await page.clock.fastForward(8_100);
            expect(requests).toEqual([]);
            await archiveButton.click();
          }
          await page.clock.fastForward(8_100);
        } else if (trigger !== 'keyboard') await detail.getByRole('button', { name: 'Delete', exact: true }).click();
        else await page.keyboard.press('Backspace');
      }
      await expect.poll(() => requests).toEqual(['/api/mail/messages/imap_1/' + action]);
      await expect(first).toHaveCount(0);
      if (trigger !== 'row') await expect(detail).toContainText('Another letter');
      await expect(folder('Inbox')).toContainText(archive || trigger === 'row' ? '1' : '2');
      await expect(folder('All mail')).toContainText(archive || trigger === 'row' ? '10' : '11');
      expect(completed).toBe(false);
      await page.screenshot({ path: testInfo.outputPath('pending.png') });
      if (archive && !lateRead) {
        allowRead();
        await expect.poll(() => readConfirmed).toBe(true);
      }
      if (trigger === 'reader after navigation') await list.getByText('Last letter', { exact: true }).click();
    } finally { finish(); }
    await expect.poll(() => completed).toBe(true);
    if (trigger === 'keyboard') {
      await expect(page.getByRole('button', { name: 'Undo', exact: true })).toBeVisible();
      await expect(first).toHaveCount(0);
    } else {
      await expect(first).toBeVisible();
      await expect(folder('Inbox')).toContainText(archive ? '1' : '2');
      await expect(folder('All mail')).toContainText(archive ? '10' : '11');
      await expect(page.getByRole('button', { name: 'Undo', exact: true })).toHaveCount(0);
      if (trigger === 'reader' || archive) await expect(detail).toContainText('First letter');
      if (archive) {
        await expect(detail).toContainText('Message First letter');
        allowRead();
        await expect.poll(() => readConfirmed).toBe(true);
        expect(reads).toBe(1);
      }
      if (trigger === 'reader after navigation') await expect(detail).toContainText('Last letter');
    }
    expect(requests).toHaveLength(1);
    expect(audit.externalRequests).toEqual([]);
  });
}

async function prepareUndo(page: Page) {
  const context = page.context();
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'timing@example.test';
  const rows = ['One', 'Two', 'Three'].map((subject, index) => ({
    account, subject, id: 'imap_' + (index + 1), thread_id: 'imap_' + (index + 1),
    imap_uid: String(index + 1), imap_folder: 'INBOX', source: 'imap', type: 'Received',
    sender: 'Ada <ada@example.test>', recipient: account, date: '2026-10-17T08:00:00Z',
    timestamp: 1_792_224_000 - index, is_read: true, is_starred: false, has_attachments: false, snippet: 'Summary',
  }));
  const requests: string[] = [];
  let release!: () => void;
  const gate = new Promise<void>(resolve => { release = resolve; });
  let draftDeleted = false;
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
  } }));
  await page.route(url => mailApiPath(url) !== null, async route => {
    const url = new URL(route.request().url());
    const path = mailApiPath(url);
    const reply = (json: unknown) => route.fulfill({ json });
    if (path === '/api/mail/messages') {
      const messages = url.searchParams.get('folder') === 'DRAFTS'
        ? rows.slice(draftDeleted ? 1 : 0).map(row => ({
          ...row, subject: 'Draft ' + row.subject, imap_folder: 'Drafts', type: 'Draft',
        })) : rows;
      return reply({ messages, total: messages.length });
    }
    if (path === '/api/mail/counts') return reply({ INBOX: { total: 3, unread: 0 }, all: { total: 3, unread: 0 } });
    if (path && /\/(archive|trash|move)$/.test(path)) {
      requests.push(path);
      if (path.endsWith('/trash')) {
        await gate;
        draftDeleted = true;
      }
      return reply({ status: 'success' });
    }
    if (path?.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    return reply([]);
  });
  await page.clock.install();
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  const list = page.locator('[data-role="mail-list-scroll"]');
  const message = (subject: string) => list.getByText(subject, { exact: true });
  const row = (subject: string) => list.locator('[data-mail-index]').filter({ has: page.getByText(subject, { exact: true }) });
  const clickAction = async (subject: string, name: string) => {
    await message(subject).hover();
    await row(subject).getByRole('button', { name, exact: true }).click();
    await expect(message(subject)).toHaveCount(0);
  };
  await message('One').waitFor({ timeout: 20_000 });
  const close = page.getByRole('button', { name: 'Close release notes' });
  if (await close.count()) await close.click();
  const openDrafts = async () => {
    await page.getByRole('button', { name: 'Drafts', exact: true }).filter({ hasText: /^Drafts$/ }).click();
    await message('Draft Two').waitFor();
  };
  return { audit, requests, release, message, row, list, clickAction, openDrafts };
}

test('single archives keep separate deadlines across list selections, slow trash and navigation', async ({ page }) => {
  const { audit, requests, release, message, row, list, clickAction, openDrafts } = await prepareUndo(page);
  await message('One').hover();
  await row('One').locator('input[type=checkbox]').check();
  await page.keyboard.press('Control+Meta+a');
  await expect(message('One')).toHaveCount(0);
  await clickAction('Two', 'Archive');
  await page.keyboard.press('Meta+z');
  await expect(message('Two')).toBeVisible();
  await page.keyboard.press('Meta+z');
  await expect(message('One')).toBeVisible();
  await page.clock.fastForward(8_100);
  expect(requests).toEqual([]);

  await clickAction('One', 'Delete');
  await clickAction('Two', 'Archive');
  const acknowledged = page.waitForResponse(response => response.url().includes('/imap_1/trash'));
  release();
  await acknowledged;
  await page.keyboard.press('Meta+z');
  await expect(message('Two')).toBeVisible();
  await expect(message('One')).toHaveCount(0);
  await page.clock.fastForward(8_100);
  await openDrafts();
  await clickAction('Draft Two', 'Archive');
  await page.keyboard.press('Meta+z');
  await expect(message('Draft Two')).toBeVisible();
  await clickAction('Draft Two', 'Archive');
  await clickAction('Draft Three', 'Archive');
  await page.locator('a[href$="/reader"]').first().click();
  await expect(list).toHaveCount(0);
  await page.keyboard.press('Meta+z');
  await page.getByRole('button', { name: 'Undo', exact: true }).click();
  await page.clock.fastForward(8_100);
  expect(requests).toEqual(['/api/mail/messages/imap_1/trash']);
  expect(audit.externalRequests).toEqual([]);
});

for (const switchScope of [false, true]) {
  const scope = switchScope ? 'after switching user and vault' : 'in the original mailbox';
  test('late IMAP draft deletion cannot steal archive undo ' + scope, async ({ page }) => {
    const { audit, requests, release, message, clickAction, openDrafts } = await prepareUndo(page);
    await openDrafts();
    await clickAction('Draft One', 'Delete');
    await clickAction('Draft Two', 'Archive');
    if (switchScope) {
      await page.evaluate(() => {
        localStorage.setItem('gnosi_user_id', 'second-user');
        localStorage.setItem('gnosi_active_vault', 'second-vault');
      });
    }
    const acknowledged = page.waitForResponse(response => response.url().includes('/imap_1/trash'));
    release();
    await (await acknowledged).finished();
    await page.clock.fastForward(350);
    await page.keyboard.press('Meta+z');
    if (!switchScope) await expect(message('Draft Two')).toBeVisible();
    await page.clock.fastForward(8_100);
    await expect(page.getByRole('button', { name: 'Undo', exact: true })).toHaveCount(0);
    expect(requests).toEqual(['/api/mail/messages/imap_1/trash']);
    expect(audit.externalRequests).toEqual([]);
  });
}
