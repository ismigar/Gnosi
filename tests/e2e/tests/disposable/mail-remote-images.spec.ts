import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('remote images wait for permission and remember only the chosen sender', async ({ context, page }, testInfo) => {
  test.setTimeout(60_000);
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'mail@example.test';
  const images: string[] = [];
  let refresh = 0;
  let holdDetails = false;
  const pendingDetails: Array<() => void> = [];
  const subjects = ['Newsletter', 'Next edition', 'Other sender', 'Junk message',
    'Junk in list', 'Junk in thread', 'Gmail alias', 'Localized folder', 'Unopened junk'];
  const rows = subjects.map((subject, i) => ({
    account, subject, id: 'imap_' + (i + 1), imap_uid: String(i + 1), imap_folder: i >= 7 ? '[Gmail]/Indésirables' : 'INBOX',
    ...(i >= 4 && i <= 6 ? { thread_id: 'thread-' + i, internet_message_id: '<' + i + '@example.test>' } : {}),
    source: 'imap', type: 'Received', sender: i === 2 ? 'Ada <other@example.test>' : 'Ada <ada@example.test>',
    recipient: account, timestamp: 1_792_224_000 - i, is_read: true, is_spam: i === 3 || i === 4,
    is_starred: false, has_attachments: false, snippet: 'Weekly roundup',
  }));
  // The reader and speculative image checks can await different threads
  // concurrently. Release only the selected thread, keeping all others held.
  const threadReplies = new Map<string, () => void>();
  const delayed: { trash?: () => void } = {};
  await context.route('**/api/identity', route => route.fulfill({ json: { full_name: 'Synthetic user' } }));
  await context.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', enabled: true }], default_mail: account,
  } }));
  await context.route(url => mailApiPath(url) !== null, async route => {
    const path = mailApiPath(new URL(route.request().url()))!;
    const reply = (json: unknown) => route.fulfill({ json });
    if (path === '/api/mail/messages') {
      const spam = new URL(route.request().url()).searchParams.get('folder') === 'SPAM';
      const messages = spam ? rows.slice(-2) : rows.slice(0, -2).map(row =>
        refresh && row.subject === 'Next edition' ? { ...row, is_spam: refresh === 1 || undefined,
          snippet: refresh === 1 ? 'New junk warning' : 'Sparse refresh' } : row);
      return reply({ messages, total: messages.length });
    }
    if (path.startsWith('/api/mail/threads/')) {
      const item = rows.find(row => path.endsWith('/' + row.thread_id))!;
      await new Promise<void>(resolve => { threadReplies.set(item.subject, resolve); });
      const alias = item.subject === 'Gmail alias'
        ? { id: 'imap_901', imap_uid: '901', imap_folder: '[Gmail]/All Mail' } : {};
      return reply({ messages: [{ ...item, ...alias, is_spam: item.subject === 'Junk in thread' }] });
    }
    if (path.endsWith('/trash')) {
      await new Promise<void>(resolve => { delayed.trash = resolve; });
      return reply({ status: 'success' });
    }
    if (path === '/api/mail/remote-images/fetch') {
      const source = (route.request().postDataJSON() as { url: string }).url;
      images.push(source);
      const icon = source.endsWith('/one.png') ? 'app-icon-mail.png' : 'app-icon-calendar.png';
      return route.fulfill({ path: fileURLToPath(new URL('../../../../frontend/public/' + icon, import.meta.url)) });
    }
    const row = rows.find(item => path.endsWith('/' + item.id));
    if (holdDetails && row?.subject === 'Next edition') {
      await new Promise<void>(resolve => { pendingDetails.push(resolve); });
    }
    if (row) return reply({ ...row, is_spam: undefined, body_html: '<p>Welcome to our weekly newsletter.</p>' +
      '<img width="112" alt="Cover" src="https://images.example.test/' + row.id + '/one.png">' +
      '<img width="112" alt="Map" src="https://images.example.test/' + row.id + '/two.png">', attachments: [] });
    if (path.endsWith('/events')) return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
    if (path.endsWith('/tags') || path.endsWith('/views')) return reply([]);
    return reply({});
  });
  const visit = async () => {
    await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded' });
    const closeNotes = page.getByRole('button', { name: 'Close release notes' });
    await closeNotes.waitFor({ timeout: 2000 }).then(() => closeNotes.click()).catch(() => {});
  };
  await visit();
  const list = page.locator('[data-role="mail-list-scroll"]');
  const detail = page.locator('.mail-workspace__detail');
  const frame = detail.frameLocator('iframe');
  const open = async (subject: string) => {
    await list.getByText(subject, { exact: true }).click({ timeout: 20_000 });
    await expect(detail.getByRole('heading', { name: subject, exact: true })).toBeVisible();
    await expect(frame.getByText('Welcome to our weekly newsletter.')).toBeAttached();
  };
  await open('Newsletter');
  await expect(frame.locator('[data-gnosi-remote-image="recovery-offered"]')).toHaveCount(2);
  expect(images).toEqual([]);
  await page.screenshot({ path: testInfo.outputPath('ask.png') });
  const once = detail.getByRole('button', { name: 'Load images', exact: true });
  await expect(once).toBeVisible();
  const always = detail.getByRole('button', { name: 'Always load images from ada@example.test' });
  const loaded = frame.locator('img[data-gnosi-remote-image="loaded"]');
  const offers = frame.locator('[data-gnosi-remote-image="recovery-offered"]');
  const firstIcon = offers.first().locator('.gnosi-remote-image-icon');
  await expect(offers.first()).toHaveCSS('width', '18px');
  await expect(offers.first()).toHaveCSS('height', '18px');
  await expect(offers.first().locator('.gnosi-remote-image-actions')).toBeHidden();
  await firstIcon.click();
  await expect(offers.first().locator('.gnosi-remote-image-recover')).toBeVisible();
  expect(images).toEqual([]);
  await firstIcon.click();
  await expect(offers.first().locator('.gnosi-remote-image-actions')).toBeHidden();
  await once.click();
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(2);
  await open('Next edition');
  await expect(offers).toHaveCount(2);
  expect(images).toHaveLength(2);
  await always.click();
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(4);
  await expect(loaded.first()).toBeVisible();
  expect(await loaded.evaluateAll(nodes => nodes.every(node =>
    node instanceof HTMLImageElement && node.naturalWidth > 0 && node.src.startsWith('blob:')))).toBe(true);
  await page.screenshot({ path: testInfo.outputPath('loaded.png') });
  await visit();
  const subject = list.getByText('Newsletter', { exact: true });
  await subject.hover();
  await page.waitForTimeout(500);
  await expect(page.locator('[data-testid="mail-message-preview"]')).toHaveCount(0);
  expect(images).toHaveLength(4);
  await open('Newsletter');
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(6);
  const delayedThread = async (label: string) => {
    threadReplies.delete(label);
    const before = images.length;
    await open(label);
    await expect.poll(() => threadReplies.has(label)).toBe(true);
    await expect(offers).toHaveCount(2);
    await expect(once).toHaveCount(0);
    await expect(frame.locator('.gnosi-remote-image-recover')).toHaveCount(0);
    expect(images).toHaveLength(before);
    const original = await detail.locator('iframe').evaluateHandle((element: HTMLIFrameElement) =>
      element.contentDocument?.body);
    threadReplies.get(label)!();
    // An approved source loads in place. A warning must reveal manual controls
    // in the same document without authorizing any new traffic.
    await expect(frame.locator('img[data-gnosi-remote-image="loaded"], .gnosi-remote-image-recover').first()).toBeAttached();
    expect(await detail.locator('iframe').evaluate((element: HTMLIFrameElement, before) =>
      !!before && element.contentDocument?.body === before, original)).toBe(true);
    await original.dispose();
  };
  for (const label of ['Junk in list', 'Junk in thread']) {
    await delayedThread(label);
    await expect(once).toBeVisible();
    await expect(always).toHaveCount(0);
    expect(images).toHaveLength(6);
  }
  // A one-time junk exception cannot turn into auto-load on a later visit
  // merely because the same sender is normally trusted.
  await once.click();
  await expect(loaded).toHaveCount(2);
  await open('Other sender');
  await expect(offers).toHaveCount(2);
  await delayedThread('Junk in thread');
  await expect(once).toBeVisible();
  await expect(loaded).toHaveCount(0);
  await delayedThread('Gmail alias');
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(10);
  await open('Other sender');
  await expect(offers).toHaveCount(2);
  await expect(detail.getByRole('button', { name: 'Always load images from other@example.test' })).toBeVisible();
  await open('Junk message');
  await expect(offers).toHaveCount(2);
  await expect(always).toHaveCount(0);
  expect(images).toHaveLength(10);

  const settings = async () => {
    await page.locator('.mail-workspace__mailboxes').getByRole('button', { name: /mail@example.test/ }).first().click();
    await page.getByRole('button', { name: 'Mail settings', exact: true }).click();
    await page.getByRole('button', { name: 'External images', exact: true }).click({ timeout: 10_000 });
  };
  await settings();
  const automatic = page.getByRole('switch', { name: 'Load external images from all senders' });
  await expect(automatic).toHaveAttribute('aria-checked', 'false');
  await page.screenshot({ path: testInfo.outputPath('settings.png'), animations: 'disabled' });
  const remove = page.getByRole('button', { name: 'Remove permission for ada@example.test in mail@example.test' });
  await remove.click();
  await expect(remove).toHaveCount(0);
  await page.locator('.settings-close-btn').click();
  await open('Next edition');
  await expect(offers).toHaveCount(2);
  expect(images).toHaveLength(10);
  await delayedThread('Gmail alias');
  await expect(frame.locator('.gnosi-remote-image-recover')).toHaveCount(2);
  await once.click();
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(12);
  await open('Next edition');
  await expect(offers).toHaveCount(2);
  await settings();
  await automatic.click();
  await expect(automatic).toHaveAttribute('aria-checked', 'true');
  await page.locator('.settings-close-btn').click();
  await expect(loaded).toHaveCount(2);
  await open('Other sender');
  await expect(loaded).toHaveCount(2);
  expect(images).toHaveLength(16);
  await open('Junk message');
  await expect(offers).toHaveCount(2);
  await page.getByRole('button', { name: 'Spam', exact: true }).click();
  await open('Localized folder');
  await expect(offers).toHaveCount(2);
  await expect(always).toHaveCount(0);
  expect(images).toHaveLength(16);
  await page.keyboard.press('Delete');
  await expect.poll(() => typeof delayed.trash).toBe('function');
  await page.getByRole('button', { name: 'Inbox', exact: true }).click();
  await open('Newsletter');
  await expect(loaded).toHaveCount(2);
  delayed.trash!();
  await expect(page.getByText('Deleted', { exact: true })).toBeVisible();
  await expect(detail.getByRole('heading', { name: 'Newsletter', exact: true })).toBeVisible();
  expect(images).toHaveLength(18);

  // The list can learn that an already-open message is junk before either
  // reader gets the body. A subsequent sparse response must not undo this.
  holdDetails = true;
  await list.getByText('Next edition', { exact: true }).click();
  await expect.poll(() => pendingDetails.length).toBe(1);
  const next = context.waitForEvent('page');
  await page.keyboard.press('Meta+Enter');
  const detached = await next;
  await expect.poll(() => pendingDetails.length).toBe(2);
  await page.bringToFront();
  for (const snippet of ['New junk warning', 'Sparse refresh']) {
    refresh += 1;
    await page.locator('.mail-workspace__list').getByRole('button', { name: 'Refresh', exact: true }).click();
    await expect(list.getByText(snippet, { exact: true })).toBeVisible();
  }
  pendingDetails.forEach(release => { release(); });
  await expect(offers).toHaveCount(2);
  await expect(once).toBeVisible();
  await expect(detached.frameLocator('iframe').locator('[data-gnosi-remote-image="recovery-offered"]')).toHaveCount(2);
  await expect(detached.getByRole('button', { name: 'Load images', exact: true })).toBeVisible();
  expect(images).toHaveLength(18);
  await detached.close();
  expect(audit.externalRequests).toEqual([]);
});
