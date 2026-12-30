import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('mail keyboard focus moves between the list, HTML body and detached reader', async ({ context, page }, testInfo) => {
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'mail@example.test';
  const actions: string[] = [];
  const rows = ['First letter', 'Another letter', 'Last letter'].map((subject, i) => ({
    account, subject, id: 'imap_' + (i + 1), imap_uid: String(i + 1), imap_folder: 'INBOX',
    source: 'imap', type: 'Received', sender: 'Ada <ada@example.test>', recipient: account,
    timestamp: 1_792_224_000 - i, is_read: i > 0, is_starred: false, has_attachments: false, snippet: 'Summary',
  }));
  await context.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
  } }));
  await context.route(url => mailApiPath(url) !== null, async route => {
    const path = mailApiPath(new URL(route.request().url()))!;
    const reply = (json: unknown) => route.fulfill({ json });
    if (path === '/api/mail/messages') return reply({ messages: rows, total: rows.length });
    if (path === '/api/mail/counts') {
      return reply({ INBOX: { total: rows.length, unread: rows.filter(m => !m.is_read).length } });
    }
    const index = rows.findIndex(item => path.split('/').includes(item.id));
    const row = rows[index];
    if (row && path.endsWith('/read')) {
      row.is_read = true;
      return reply({ status: 'success' });
    }
    if (row && /\/(trash|archive)$/.test(path)) {
      actions.push(path);
      rows.splice(index, 1);
      return reply({ status: 'success' });
    }
    if (row && path.endsWith('/' + row.id)) {
      if (row.id === 'imap_3') {
        return reply({ ...row, body_text: 'Plain message' + '\nLine'.repeat(100), attachments: [] });
      }
      return reply({ ...row, body_html: '<p>Text of ' + row.subject + '</p><div style="height:1800px">More text</div>', attachments: [] });
    }
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    if (path.endsWith('/tags') || path.endsWith('/views')) return reply([]);
    return reply({});
  });
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Close release notes' }).click({ timeout: 2300 }).catch(() => {});
  const list = page.locator('[data-role="mail-list-scroll"]');
  const first = list.getByText('First letter', { exact: true });
  const reader = page.locator('.mail-workspace__detail');
  const body = reader.frameLocator('iframe');
  await first.click();
  await expect(body.getByText('Text of First letter')).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath('reading.png') });
  await body.getByText('Text of First letter').click();
  const pane = reader.locator('[data-role="mail-viewer-scroll"]');
  const offset = () => pane.evaluate(node => node.scrollTop);
  await page.keyboard.press('ArrowDown');
  await expect.poll(offset).toBeGreaterThan(0);
  await page.keyboard.press('End');
  await expect.poll(offset).toBeGreaterThan(500);
  await page.keyboard.press('Home');
  await expect.poll(offset).toBe(0);
  await page.keyboard.press('Escape');
  await expect(list).toBeFocused();
  await expect(pane).toHaveCount(0);
  await page.keyboard.press('ArrowDown');
  await page.keyboard.press('Enter');
  await expect(body.getByText('Text of Another letter')).toBeVisible();
  expect(context.pages()).toHaveLength(1);
  await page.keyboard.press('PageDown');
  await expect.poll(offset).toBeGreaterThan(0);
  await page.keyboard.press('Escape');
  await expect(list).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await expect(body.getByText('Text of First letter')).toBeVisible();
  await page.keyboard.press('Enter');
  await expect(pane).toBeFocused();
  // Click the rendered message after the pane has expanded. The document
  // inside the frame can be replaced when cached content is refreshed.
  const frame = reader.locator('iframe');
  await expect.poll(() => frame.evaluate(node => node.clientHeight)).toBeGreaterThan(1700);
  await frame.click({ position: { x: 30, y: 12 } });
  await expect(frame).toBeFocused();
  const next = context.waitForEvent('page', { timeout: 5000 });
  await page.keyboard.press('Meta+Enter');
  const popup = await next;
  await expect(popup.frameLocator('iframe').getByText('Text of First letter')).toBeVisible({ timeout: 12000 });
  expect(popup.url()).not.toContain('imap_1');
  expect(popup.url()).not.toContain(account);
  await popup.screenshot({ path: testInfo.outputPath('window.png') });
  await popup.frameLocator('iframe').getByText('Text of First letter').click();
  await popup.keyboard.press('PageDown');
  await expect.poll(() => popup.locator('[data-role="mail-viewer-scroll"]').evaluate(node => node.scrollTop)).toBeGreaterThan(0);
  await popup.keyboard.down('Escape');
  await expect.poll(() => popup.isClosed()).toBe(true);
  await expect(list).toBeFocused();
  await page.bringToFront();
  const another = context.waitForEvent('page');
  await page.keyboard.press('Meta+Enter');
  const fromList = await another;
  await expect(fromList.frameLocator('iframe').getByText('Text of First letter')).toBeVisible();
  await fromList.keyboard.down('Escape');
  await expect.poll(() => fromList.isClosed()).toBe(true);
  await expect(list).toBeFocused();
  await page.bringToFront();
  await list.getByText('Last letter', { exact: true }).click();
  await reader.getByText('Plain message', { exact: false }).click({ position: { x: 8, y: 8 } });
  await expect(pane).toBeFocused();
  await page.keyboard.press('Home');
  await page.keyboard.press('ArrowDown');
  await expect.poll(offset).toBeGreaterThan(0);
  await page.keyboard.press('Escape');
  await expect(list).toBeFocused();
  await expect(pane).toHaveCount(0);
  // The compact layout displays only the list or the reader at once.
  await page.setViewportSize({ width: 680, height: 780 });
  await expect(list).toBeVisible();
  await page.keyboard.press('ArrowUp');
  await page.keyboard.press('Enter');
  await expect(body.getByText('Text of Another letter')).toBeVisible();
  await expect(list).toBeHidden();
  await page.keyboard.press('PageDown');
  await expect.poll(offset).toBeGreaterThan(0);
  await body.getByText('Text of Another letter').click();
  const compact = context.waitForEvent('page');
  await page.keyboard.press('Meta+Enter');
  const detached = await compact;
  await expect(detached.frameLocator('iframe').getByText('Text of Another letter')).toBeVisible();
  await detached.keyboard.down('Escape');
  await expect.poll(() => detached.isClosed()).toBe(true);
  await expect(list).toBeVisible();
  await expect(list).toBeFocused();
  expect(actions).toEqual([]);
  expect(audit.externalRequests).toEqual([]);
});
