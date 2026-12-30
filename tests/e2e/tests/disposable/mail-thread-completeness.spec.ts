import { expect, test } from '@playwright/test';

import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

test('complete conversation opens the newest sent body and refreshes after a reply', async ({ context, page }, testInfo) => {
  test.setTimeout(150_000);
  const audit = await installDisposableNetwork(context);
  await seedDisposableBrowser(context);
  await context.addInitScript(() => { localStorage.setItem('i18nextLng', 'en'); });
  const account = 'conversation@example.test';
  const folder = '[Gmail]/Tot el correu';
  const errors: string[] = [];
  page.on('pageerror', error => errors.push(error.message));
  const reactions: string[] = [];
  let confirmReaction!: () => void;
  const reactionReceipt = new Promise<void>((resolve) => { confirmReaction = resolve; });
  const remoteImages: string[] = [];
  let replySent = false;
  let replyPayload = '';
  let listReads = 0;
  let confirmInlineStar!: () => void;
  const inlineStar = new Promise<void>((resolve) => { confirmInlineStar = resolve; });
  const starRequests: boolean[] = [];
  const selected = {
    id: 'imap_42', imap_uid: '42', source: 'imap', account, imap_folder: 'INBOX',
    thread_id: 'imap_42', subject: 'Synthetic complete conversation with a long subject that fills the split inbox row',
    sender: 'Ada <ada@example.test>', recipient: account, type: 'Received',
    is_read: true, is_starred: false, timestamp: 1789034400, snippet: 'Latest received message',
  };
  const thread = Array.from({ length: 5 }, (_, index) => ({
    ...selected, id: `imap_${101 + index}`, imap_uid: String(101 + index),
    imap_folder: folder, thread_id: '123', timestamp: selected.timestamp + index * 60,
    sender: index % 2 === 0 ? account : `Participant ${index} <ada@example.test>`,
    recipient: index % 2 === 0 ? 'ada@example.test' : account,
    type: index % 2 === 0 ? 'Sent' : 'Received',
  }));
  await page.route(integrationsDocumentRoute, route => route.fulfill({ json: {
    mail_accounts: [{ email: account, provider: 'imap', display_name: 'Synthetic account', enabled: true }],
    default_mail: account,
  } }));
  await page.route(url => mailApiPath(url) !== null, async route => {
    const url = new URL(route.request().url());
    const path = mailApiPath(url)!;
    if (path === '/api/mail/messages/imap_42/star') {
      expect(route.request().method()).toBe('POST');
      expect(url.searchParams.get('email')).toBe(account);
      const starred = Boolean(route.request().postDataJSON().starred);
      starRequests.push(starred);
      if (starRequests.length === 1) await inlineStar;
      selected.is_starred = starred;
      return route.fulfill({ json: { status: 'success' } });
    }
    if (path === '/api/mail/messages') {
      listReads += 1;
      return route.fulfill({ json: { messages: [selected], total: 1 } });
    }
    if (path === '/api/mail/threads/123') {
      return route.fulfill({ json: { messages: replySent ? [...thread, {
        ...thread[4], id: 'imap_106', imap_uid: '106', timestamp: selected.timestamp + 300,
      }] : thread } });
    }
    if (path.endsWith('/remote-images/fetch')) {
      remoteImages.push(path);
      return route.fulfill({ status: 415 });
    }
    if (path === '/api/mail/messages/imap_102/reply') {
      expect(url.searchParams.get('email')).toBe(account);
      expect(url.searchParams.get('folder')).toBe(folder);
      reactions.push(route.request().postDataBuffer()?.toString('utf8') ?? '');
      await reactionReceipt;
      return route.fulfill({ json: { status: 'success' } });
    }
    if (path.endsWith('/reply')) {
      expect(route.request().method()).toBe('POST');
      replyPayload = route.request().postDataBuffer()?.toString('utf8') ?? '';
      replySent = true;
      return route.fulfill({ json: { status: 'success' } });
    }
    if (/\/messages\/imap_\d+$/.test(path)) {
      const id = path.split('/').at(-1);
      const summary = id === selected.id ? { ...selected, thread_id: '123' }
        : id === 'imap_106' ? { ...thread[4], id, imap_uid: '106' }
          : thread.find(message => message.id === id);
      expect(summary).toBeDefined();
      expect(url.searchParams.get('folder')).toBe(id === selected.id ? 'INBOX' : folder);
      return route.fulfill({ json: {
        ...summary, attachments: [],
        body_html: id === 'imap_104'
          ? '<img alt="celebrate" src="https://outlook-1.cdn.office.net/assets/reaction/celebrate.png">'
            + '<div style="min-height:100vh">Hello</div><p>footer</p>'
            + '<p>One conversation with multiple messages and a lengthy reply that reflows when the reader narrows.</p>'.repeat(36)
          : undefined,
        body_text: id === 'imap_106' ? 'Reply just sent from the composer'
          : id === 'imap_105' ? 'My latest sent reply is visible' : `Body for ${id}`,
      } });
    }
    if (path === '/api/mail/events') return route.fulfill({
      contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n',
    });
    if (path === '/api/mail/tags') return route.fulfill({ json: [
      { id: 'one', name: 'Research', color: '#0369A1' },
      { id: 'two', name: 'Other', color: '#A21CAF' },
    ] });
    if (path === '/api/mail/views' || path.endsWith('/tags')) {
      return route.fulfill({ json: [] });
    }
    if (path === '/api/mail/folders') return route.fulfill({ json: { folders: [
      { name: 'Research', type: 'CUSTOM' }, { name: 'Personal', type: 'CUSTOM' },
    ] } });
    if (path === '/api/mail/recipients/suggest') return route.fulfill({ json: { suggestions: [] } });
    if (path === '/api/mail/drafts') return route.fulfill({ json: { draft_id: 'synthetic-draft' } });
    return route.fulfill({ json: {} });
  });

  await page.goto('/@synthetic/mail', { waitUntil: 'domcontentloaded', timeout: 60_000 });
  const closeNotes = page.getByRole('button', { name: 'Close release notes' });
  await closeNotes.waitFor({ state: 'visible', timeout: 2_000 }).then(() => closeNotes.click()).catch(() => {});
  await expect(page.locator('.mail-message-row').first()).toBeVisible({ timeout: 30_000 });
  const listHeader = page.locator('.mail-list-header');
  const compose = page.getByRole('button', { name: 'Compose', exact: true });
  await expect(compose).toHaveCount(1);
  await expect(compose).toHaveCSS('width', '36px');
  await expect(compose).toHaveCSS('height', '36px');
  await page.screenshot({ path: testInfo.outputPath('compose-sidebar.png') });
  await listHeader.getByRole('button', { name: 'Hide mailbox' }).click();
  await expect(listHeader.getByRole('button', { name: 'Compose', exact: true })).toBeVisible();
  await expect(compose).toHaveCSS('background-color', 'rgb(0, 102, 255)');
  await expect(compose).toHaveCSS('width', '36px');
  await expect(compose).toHaveCSS('height', '36px');
  await page.screenshot({ path: testInfo.outputPath('compose-header.png') });
  await listHeader.getByRole('button', { name: 'Show mailbox' }).click();
  // Open the reader before the inline star request finishes. Its detail still has the old flag.
  const row = page.locator('.mail-message-row').first();
  await row.hover();
  await row.locator('button:has(.lucide-star)').click();
  await expect.poll(() => starRequests).toEqual([true]);
  await page.getByText(selected.subject, { exact: true }).first().click({ timeout: 30_000 });
  const original = page.viewportSize()!;
  const viewer = page.locator('[data-role="mail-viewer-scroll"]');
  await expect(viewer.getByText('My latest sent reply is visible', { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(viewer.getByText('5 messages', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 1224, height: 838 });
  const readerStar = page.locator('.mail-reader__bar button:has(.lucide-star)');
  const rowStar = page.locator('.mail-message-row__star');
  await expect(readerStar).toHaveAttribute('aria-pressed', 'false');
  confirmInlineStar();
  await page.mouse.move(1, 1);
  await expect(rowStar).toBeVisible();
  await expect(readerStar).toHaveAttribute('aria-pressed', 'true');
  await readerStar.click();
  await expect(readerStar).toHaveAttribute('aria-pressed', 'false');
  await expect(rowStar).toHaveCount(0);
  expect(starRequests).toEqual([true, false]);
  await page.keyboard.press('Escape');
  await expect(viewer).toBeHidden();
  await expect(rowStar).toHaveCount(0);
  await page.getByText(selected.subject, { exact: true }).first().click();
  await expect(readerStar).toHaveAttribute('aria-pressed', 'false');
  await readerStar.click();
  await expect(readerStar).toHaveAttribute('aria-pressed', 'true');
  await expect(rowStar).toBeVisible();
  await expect(page.locator('.mail-list-header')).toHaveCSS('height', '56px');
  await expect(page.locator('.mail-reader__bar')).toHaveCSS('height', '56px');
  const subject = page.locator('.mail-message-row__subject').filter({ hasText: selected.subject }).first();
  await expect.poll(() => subject.evaluate(node => node.clientWidth / node.parentElement!.clientWidth)).toBeGreaterThan(0.95);
  const more = page.locator('.mail-reader__more');
  const direct = page.locator('.mail-reader__direct button');
  const bar = page.locator('.mail-reader__bar');
  await expect(direct).toHaveCount(7);
  await expect(more).toBeHidden();
  expect(await bar.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  // The split layout gives the reader a fractional width just below 560px.
  await page.setViewportSize({ width: 1182, height: 838 });
  await expect.poll(() => page.locator('.mail-reader__bar').evaluate(el => el.getBoundingClientRect().width))
    .toBeCloseTo(559.4, 0);
  await expect(direct).toHaveCount(5);
  await expect(more).toBeVisible();
  expect(await bar.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await more.click();
  const secondary = page.locator('.mail-reader__menu button');
  await expect(secondary).toHaveCount(2);
  await expect(secondary.first()).toBeVisible();
  await expect(secondary.first()).toBeFocused();
  await page.keyboard.press('ArrowUp');
  await expect(secondary.last()).toBeFocused();
  await page.keyboard.press('Tab');
  await expect(secondary.first()).toBeFocused();
  for (const action of await secondary.all()) await action.click({ trial: true });
  await page.keyboard.press('Escape');
  await expect(secondary.first()).toBeHidden();
  await expect(more).toBeFocused();
  await expect(viewer).toBeVisible();
  await page.setViewportSize({ width: 390, height: 838 });
  await expect(more).toBeVisible();
  await expect.poll(() => direct.count()).toBeLessThan(3);
  expect(await bar.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  for (const name of ['Labels', 'Move to folder', 'Snooze']) {
    await more.click();
    const anchor = (await more.boundingBox())!;
    const action = page.locator('.mail-reader__actions').getByRole('button', { name, exact: true });
    await action.click();
    await expect(more).toHaveAttribute('aria-expanded', 'false');
    const panel = name === 'Labels' ? page.locator('.mail-tag-picker') : page.locator('.mail-reader__popup');
    await expect(panel).toBeVisible();
    const bounds = (await panel.boundingBox())!;
    expect(bounds.x).toBeLessThanOrEqual(anchor.x + 1);
    expect(bounds.x + bounds.width).toBeGreaterThan(anchor.x);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(390);
    expect((await panel.boundingBox())!.y).toBeGreaterThan(anchor.y);
    await page.mouse.click(24, 720);
    await expect(panel).toBeHidden();

    await more.click();
    await action.focus();
    await page.keyboard.press('Enter');
    await expect(panel).toBeVisible();
    const options = panel.getByRole('button');
    await expect(options.first()).toBeFocused();
    if (name === 'Move to folder') {
      await expect(panel).toContainText('Personal');
      await expect(panel).not.toContainText('CUSTOM');
    }
    await page.keyboard.press('ArrowDown');
    await expect(options.nth(1)).toBeFocused();
    await page.keyboard.press('Home');
    await expect(options.first()).toBeFocused();
    await page.keyboard.press('Shift+Tab');
    await expect(options.last()).toBeFocused();
    await page.keyboard.press('Tab');
    await expect(options.first()).toBeFocused();
    await page.keyboard.down('Escape');
    await expect(panel).toBeHidden();
    await expect(more).toBeFocused();
    // Holding the same key must not also dismiss the conversation.
    await page.keyboard.down('Escape');
    await page.keyboard.up('Escape');
    await expect(viewer.getByText('My latest sent reply is visible', { exact: true })).toBeVisible();
  }
  await page.setViewportSize({ width: 1224, height: 838 });
  await expect(more).toBeHidden();
  await viewer.getByRole('button', { name: /Participant 1/ }).click();
  await expect(viewer.getByText('Body for imap_102', { exact: true })).toBeVisible();
  const react = viewer.getByRole('button', { name: 'React to message', exact: true });
  await react.click();
  const picker = page.getByRole('dialog', { name: 'React to message' });
  await expect(picker).toContainText('ada@example.test');
  await expect(picker.getByRole('button')).toHaveCount(6);
  await page.keyboard.press('Escape');
  await expect(picker).toBeHidden();
  await expect(react).toBeFocused();
  expect(reactions).toHaveLength(0);
  await react.click();
  await picker.getByRole('button', { name: 'Celebrate' }).click();
  await expect(picker).toBeHidden();
  await expect.poll(() => reactions.length).toBe(1);
  await expect(react).toBeDisabled();
  const participant = viewer.getByRole('button', { name: /Participant 1/ });
  await participant.click();
  await participant.click();
  await expect(react).toBeDisabled();
  confirmReaction();
  const sent = viewer.getByRole('button', { name: 'Reaction sent 🎉' });
  await expect(sent).toBeVisible();
  await expect(sent).toBeDisabled();
  expect(reactions).toHaveLength(1);
  expect(reactions[0]).toContain('<span data-gnosi-reaction="1">🎉</span>');
  expect(reactions[0]).toContain('ada@example.test');
  expect(reactions[0]).not.toMatch(/name="(cc|bcc|attachments)"/);
  await viewer.getByRole('button', { name: /Participant 3/ }).click();
  const frame = viewer.locator('iframe').first();
  await expect(frame.contentFrame().getByText(/One conversation/).first()).toBeVisible();
  await expect(frame.contentFrame().getByRole('img', { name: '🎉' })).toBeVisible();
  expect(remoteImages).toEqual([]);
  const geometry = () => frame.evaluate((node: HTMLIFrameElement) => {
    const doc = node.contentDocument!;
    const panel = node.closest('[data-role="mail-viewer-scroll"]')!;
    return {
      excess: doc.documentElement.scrollHeight - node.clientHeight,
      margin: doc.body.getBoundingClientRect().left + node.getBoundingClientRect().left - panel.getBoundingClientRect().left,
      height: node.clientHeight,
    };
  });
  await page.setViewportSize({ width: 1440, height: 838 });
  await expect.poll(async () => (await geometry()).height).toBeGreaterThan(800);
  // At this width Snooze is a direct toolbar action, outside More.
  await page.locator('.mail-reader__actions').getByRole('button', { name: 'Snooze', exact: true }).click();
  const snooze = page.locator('.mail-reader__popup');
  await expect(snooze).toBeVisible();
  await expect(snooze.getByRole('button').first()).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(snooze).toBeHidden();
  await expect(page.locator('.mail-reader__actions').getByRole('button', { name: 'Snooze', exact: true })).toBeFocused();
  await expect(frame).toBeVisible();
  const wide = await geometry();
  expect(wide.excess).toBeLessThanOrEqual(1);
  await expect(frame.contentFrame().getByText('footer', { exact: true })).toBeVisible();
  await page.setViewportSize({ width: 1100, height: 838 });
  await expect.poll(async () => (await geometry()).height).toBeGreaterThan(wide.height);
  await expect.poll(async () => (await geometry()).excess).toBeLessThanOrEqual(1);
  expect((await geometry()).margin).toBeLessThanOrEqual(40);
  await frame.evaluate(node => node.scrollIntoView({ block: 'start' }));
  const before = await viewer.evaluate(node => node.scrollTop);
  await frame.hover({ position: { x: 45, y: 125 } });
  await page.mouse.wheel(0, 360);
  await expect.poll(() => viewer.evaluate(node => node.scrollTop)).toBeGreaterThan(before);
  // The floating chat control must not intercept the last disclosure.
  await page.setViewportSize({ width: 390, height: 844 });
  await viewer.evaluate(node => { node.scrollTop = node.scrollHeight; });
  const lastArrow = viewer.locator('.mail-thread > div:last-child > div:first-child > button .ms-auto svg');
  await expect.poll(() => lastArrow.evaluate(icon => {
    const rect = icon.getBoundingClientRect();
    const hit = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
    return hit?.closest('button') === icon.closest('button');
  })).toBe(true);
  await page.setViewportSize(original);
  await viewer.getByRole('button', { name: /Participant 3/ }).click();
  const readsBeforeReply = listReads;
  await page.getByRole('button', { name: 'Reply', exact: true }).first().click();
  const editor = page.locator('.mail-block-editor [contenteditable="true"]').first();
  await expect(editor).toBeVisible({ timeout: 60_000 });
  await editor.press('ControlOrMeta+Home');
  await page.keyboard.type('Synthetic reply ');
  await page.keyboard.type('contact+test@example.com');
  await page.keyboard.press('Space');
  await page.keyboard.type('example.cat/info');
  await page.keyboard.press('Enter');
  await page.keyboard.type('www.example.com');
  await page.keyboard.press('Enter');
  await page.keyboard.type('info@example.org');
  await page.keyboard.press('Enter');
  await page.keyboard.type('End');
  const links = editor.locator('a');
  await expect(links).toHaveCount(4);
  expect(await links.evaluateAll(nodes => nodes.map(node => node.getAttribute('href')))).toEqual([
    'mailto:contact+test@example.com', 'https://example.cat/info', 'https://www.example.com', 'mailto:info@example.org',
  ]);
  await expect(editor.locator('.bn-block-content').filter({ hasText: /^End$/ })).toHaveCount(1);
  const send = page.getByRole('button', { name: 'Send email', exact: true });
  const undoSend = page.getByRole('button', { name: 'Undo send', exact: true });
  await send.click();
  await expect(undoSend).toBeFocused();
  await expect(page.getByRole('timer')).toContainText('Sending in');
  await page.screenshot({ path: testInfo.outputPath('undo-send.png') });
  expect(replySent).toBe(false);
  await undoSend.click();
  await expect(undoSend).toHaveCount(0);
  await expect(editor).toContainText('example.cat/info');
  expect(replySent).toBe(false);
  await editor.press('Control+Enter');
  await expect(undoSend).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(undoSend).toHaveCount(0);
  await expect(editor).toBeVisible();
  expect(replySent).toBe(false);
  await send.click();
  await expect(undoSend).toBeFocused();
  await page.keyboard.press('Meta+z');
  await expect(undoSend).toHaveCount(0);
  await expect(editor).toContainText('example.cat/info');
  expect(replySent).toBe(false);
  await send.click();
  await page.getByRole('button', { name: 'Send now', exact: true }).click();
  await expect(viewer.getByText('Reply just sent from the composer', { exact: true })).toBeVisible({ timeout: 20_000 });
  await expect(viewer.getByText('6 messages', { exact: true })).toBeVisible();
  expect(replySent).toBe(true);
  expect(replyPayload).toContain('href="mailto:contact+test@example.com"');
  expect(replyPayload).toContain('href="https://example.cat/info"');
  expect(replyPayload).toContain('<blockquote type="cite"');
  expect(replyPayload).toMatch(/<strong>From:<\/strong>.*?<br><strong>Date:<\/strong>.*?<br><strong>Subject:<\/strong>/);
  expect(listReads).toBeGreaterThan(readsBeforeReply);
  await page.keyboard.press('Escape');
  await expect(viewer).toBeHidden();
  expect(errors).toEqual([]);
  expect(audit.externalRequests).toEqual([]);
  expect(audit.unknownApiRequests).toEqual([]);
});
