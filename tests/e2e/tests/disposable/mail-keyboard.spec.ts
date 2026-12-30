import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('mail stays still during refresh and accepts shortcuts from the list and HTML body', async ({ context, page }, testInfo) => {
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'mail@example.test';
  const actions: string[] = [];
  const details: string[] = [];
  const rows = ['First letter', 'Another letter', 'Last letter'].map((subject, i) => ({
    account, subject, id: 'imap_' + (i + 1), imap_uid: String(i + 1), imap_folder: 'INBOX',
    source: 'imap', type: 'Received', sender: 'Ada <ada@example.test>', recipient: account,
    timestamp: 1_792_224_000 - i, is_read: i > 0, is_starred: false, has_attachments: false, snippet: 'Summary',
  }));
  let hold = false;
  const counts: { finish?: () => void } = {};
  await context.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
  } }));
  await context.route(url => mailApiPath(url) !== null, async route => {
    const path = mailApiPath(new URL(route.request().url()))!;
    const reply = (json: unknown) => route.fulfill({ json });
    if (path === '/api/mail/messages') return reply({ messages: rows, total: rows.length });
    if (path === '/api/mail/counts') {
      if (hold) await new Promise<void>(resolve => { counts.finish = resolve; });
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
      details.push(row.id);
      return reply({ ...row, body_html: '<style>body { margin: 28px }</style><p>Text of ' + row.subject + '</p><div style="height:1800px">More text</div>', attachments: [] });
    }
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    if (path.endsWith('/tags') || path.endsWith('/views')) return reply([]);
    return reply({});
  });
  await page.clock.install();
  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
  await page.getByRole('button', { name: 'Close release notes' }).click({ timeout: 2300 }).catch(() => {});
  const list = page.locator('[data-role="mail-list-scroll"]');
  const first = list.getByText('First letter', { exact: true });
  const reader = page.locator('.mail-workspace__detail');
  const body = reader.frameLocator('iframe');
  const top = () => reader.evaluate(node => node.getBoundingClientRect().top);
  await expect(first).toBeVisible();
  await expect(page.locator('[data-mail-counts-status]')).toHaveCount(0);
  const initialTop = await top();
  await first.hover();
  await page.waitForTimeout(540);
  expect.soft(details).toEqual([]);
  await expect.soft(page.locator('[data-testid="mail-message-preview"]')).toHaveCount(0, { timeout: 100 });
  hold = true;
  await first.click();
  await expect(body.getByText('Text of First letter')).toBeVisible();
  await expect.soft(body.locator('body')).toHaveCSS('margin-left', '0px');
  await expect.poll(() => typeof counts.finish).toBe('function');
  await page.screenshot({ path: testInfo.outputPath('reading.png') });
  expect.soft(await top()).toBe(initialTop);
  await expect.soft(page.locator('[data-mail-counts-status]')).toHaveCount(0, { timeout: 150 });
  hold = false;
  counts.finish!();
  await expect(page.locator('[data-mail-counts-status]')).toHaveCount(0);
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
  // The compact layout displays only the list or the reader at once.
  await page.setViewportSize({ width: 680, height: 780 });
  await body.getByText('Text of First letter').click();
  await page.keyboard.press('Escape');
  await expect(list).toBeFocused();
  await page.keyboard.press('ArrowDown');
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
  await page.bringToFront();
  await page.setViewportSize({ width: 1440, height: 900 });
  await list.getByText('Another letter', { exact: true }).click();
  await expect(body.getByText('Text of Another letter')).toBeVisible();
  await page.keyboard.press('Control+Meta+a');
  expect(actions).toEqual([]);
  await page.clock.fastForward(8_100);
  await expect.poll(() => actions).toEqual(['/api/mail/messages/imap_2/archive']);
  await expect(list.getByText('Another letter', { exact: true })).toHaveCount(0);
  await expect(body.getByText('Text of Last letter')).toBeVisible();
  await expect.poll(() => frame.evaluate(node => node.clientHeight)).toBeGreaterThan(1700);
  await frame.click({ position: { x: 30, y: 12 } });
  await expect(frame).toBeFocused();
  await expect(body.getByText('Text of Last letter')).toBeVisible();
  await page.keyboard.press('Backspace');
  await expect.poll(() => actions).toEqual(['/api/mail/messages/imap_2/archive', '/api/mail/messages/imap_3/trash']);
  await expect(list.getByText('Last letter', { exact: true })).toHaveCount(0);
  await expect(body.getByText('Text of First letter')).toBeVisible();
  await page.getByRole('button', { name: 'Add view', exact: true }).click();
  const viewTitle = page.locator('form h2').first();
  await viewTitle.click();
  for (const key of ['Delete', 'Control+Meta+a', 'ArrowDown', 'Enter']) await page.keyboard.press(key);
  await expect(viewTitle).toBeVisible();
  expect(actions).toHaveLength(2);
  expect(context.pages()).toHaveLength(1);
  await page.keyboard.press('Escape');
  await expect(viewTitle).toHaveCount(0);
  const search = page.locator('.mail-workspace__mailboxes input').first();
  await search.focus();
  await page.keyboard.press('Delete');
  await page.keyboard.press('Control+Meta+a');
  expect(actions).toHaveLength(2);
  await first.click();
  await page.keyboard.press('Delete');
  await expect.poll(() => actions.at(-1)).toBe('/api/mail/messages/imap_1/trash');
  expect(actions).toHaveLength(3);
  await expect(reader.locator('iframe')).toHaveCount(0);
  expect(audit.externalRequests).toEqual([]);
});
