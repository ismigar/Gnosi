import { fileURLToPath } from 'node:url';
import { expect, test } from '@playwright/test';
import { integrationsDocumentRoute, mailApiPath } from '../../support/api-routes.ts';
import { installDisposableNetwork, seedDisposableBrowser } from '../../support/disposable-web.ts';

for (const scenario of ['trusted sender', 'Home', 'junk before completion', 'junk after completion',
  'manual before completion', 'manual after completion']) {
  test(`mail image handoff preserves permission and avoids duplicate requests: ${scenario}`, async ({ context, page }) => {
    const automatic = scenario === 'Home';
    const denied = scenario.startsWith('junk');
    const manual = scenario.startsWith('manual');
    const early = scenario.endsWith('after completion');
    let spam = false;
    const audit = await installDisposableNetwork(context);
    await seedDisposableBrowser(context);
    const account = 'mail@example.test';
    const sender = 'newsletter@example.test';
    await context.addInitScript(({ automatic, account, sender, manual }) => {
      localStorage.setItem('i18nextLng', 'en');
      const scope = ['synthetic-user', 'web-acceptance@example.invalid', 'synthetic-workspace', 'synthetic-vault'];
      localStorage.setItem('mail.images.v1.' + JSON.stringify(scope),
        JSON.stringify({ automatic, senders: automatic || manual ? [] : [{ account, sender }] }));
    }, { automatic, account, sender, manual });

    const row = {
      account, sender, id: 'imap_1', imap_uid: '1', imap_folder: 'INBOX', source: 'imap', type: 'Received',
      thread_id: manual ? 'imap_1' : 'conversation', internet_message_id: 'daily@example.test', subject: 'Daily edition',
      recipient: account, timestamp: 1_792_224_000, is_read: true, is_starred: false, has_attachments: false,
    };
    const urls = ['https://images.example.test/photo.png', 'https://images.example.test/logo.png'];
    const other = { ...row, subject: 'Other message', id: 'imap_2', imap_uid: '2', thread_id: 'imap_2',
      timestamp: row.timestamp - 1, internet_message_id: 'other@example.test' };
    const requests: string[] = [];
    let finished = 0;
    let cancelled = 0;
    let threads = 0;
    page.on('requestfinished', r => { if (r.url().endsWith('/remote-images/fetch')) finished++; });
    page.on('requestfailed', r => { if (r.url().endsWith('/remote-images/fetch')) cancelled++; });
    let decide!: () => void;
    const warning = new Promise<void>(resolve => { decide = resolve; });
    let resume!: () => void;
    const revisit = new Promise<void>(resolve => { resume = resolve; });
    let release!: () => void;
    const pending = new Promise<void>(resolve => { release = resolve; });
    await context.route(integrationsDocumentRoute, route => route.fulfill({ json: {
      mail_accounts: [{ email: account, enabled: true, provider: 'imap' }], default_mail: account,
    } }));
    await context.route(url => mailApiPath(url) !== null, async route => {
      const path = mailApiPath(new URL(route.request().url()));
      if (path === '/api/mail/messages') {
        const first = spam ? { ...row, is_spam: true, snippet: 'New junk warning' } : row;
        return route.fulfill({ json: { messages: [first, other], total: 2 } });
      }
      if (path === '/api/mail/messages/imap_1') return route.fulfill({ json: {
        ...row, body_html: '<p>Already readable</p>' + urls.map(url => '<img src="' + url + '">').join(''),
      } });
      if (path === '/api/mail/messages/imap_2') {
        return route.fulfill({ json: { ...other, body_html: '<p>Other text</p>' } });
      }
      if (path === '/api/mail/threads/conversation') {
        const attempt = ++threads;
        if (attempt === 2 && early) await warning;
        if (attempt >= 3 && denied) await revisit;
        return route.fulfill({ json: { messages: [{ ...row, is_spam: denied && attempt === 2 }] } });
      }
      if (path === '/api/mail/remote-images/fetch') {
        requests.push((route.request().postDataJSON() as { url: string }).url);
        await pending;
        return route.fulfill({ path: fileURLToPath(new URL('../../../../frontend/public/app-icon-mail.png', import.meta.url)) });
      }
      if (path === '/api/mail/events') return route.fulfill({ contentType: 'text/event-stream', body: 'event: ready\ndata: {}\n\n' });
      return route.fulfill({ json: [] });
    });
    try {
      await page.goto(automatic ? '/' : '/@synthetic/mail', { waitUntil: 'domcontentloaded' });
      const close = page.getByRole('button', { name: 'Close release notes' });
      if (manual) await expect(page.getByText(row.subject, { exact: true }).first()).toBeVisible();
      else await expect.poll(() => requests.length, { timeout: 20_000 }).toBe(2);
      if (await close.isVisible()) await close.click();
      if (automatic) await page.locator('a[href$="/mail"]').first().click();
      const open = (subject: string) => page.locator('[data-role="mail-list-scroll"]').getByText(subject, { exact: true }).click();
      await open(row.subject);
      const frame = page.frameLocator('.mail-workspace__detail iframe');
      await expect(frame.getByText('Already readable')).toBeVisible();
      const loaded = frame.locator('img[data-gnosi-remote-image="loaded"]');
      const ask = page.getByRole('button', { name: 'Load images', exact: true });
      if (manual) {
        expect(requests).toEqual([]);
        await ask.click();
        await expect.poll(() => requests.length).toBe(2);
        if (early) {
          release();
          await expect(loaded).toHaveCount(2);
        }
        // Only the list verdict changes. Keep the same body, sender and account.
        spam = true;
        await page.locator('.mail-workspace__list').getByRole('button', { name: 'Refresh', exact: true }).click();
        await expect(page.getByText('New junk warning', { exact: true })).toBeVisible();
        await expect(ask).toBeVisible();
        release();
        if (!early) await expect.poll(() => cancelled).toBe(2);
        await expect(loaded).toHaveCount(0);
        await expect(frame.locator('[data-gnosi-remote-image="recovery-offered"]')).toHaveCount(2);
      } else if (!denied) {
        release();
        await expect(loaded).toHaveCount(2);
      } else {
        if (early) {
          release();
          await expect.poll(() => finished).toBe(2);
          await expect(loaded).toHaveCount(0);
          decide();
        }
        await expect(ask).toBeVisible();
        release();
        if (!early) await expect.poll(() => cancelled).toBe(2);
        await open(other.subject);
        await expect(frame.getByText('Other text')).toBeVisible();
        await open(row.subject);
        await expect(frame.getByText('Already readable')).toBeVisible();
        await expect.poll(() => threads).toBe(3);
        await expect(loaded).toHaveCount(0);
        // A sparse refresh must not erase the preceding positive warning.
        resume();
        await expect(ask).toBeVisible();
        await expect(loaded).toHaveCount(0);
      }
      expect(requests.slice().sort()).toEqual(urls.slice().sort());
      expect(audit.externalRequests).toEqual([]);
    } finally {
      release();
      decide();
      resume();
    }
  });
}
