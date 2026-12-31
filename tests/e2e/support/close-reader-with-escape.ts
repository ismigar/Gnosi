import { expect, type Page } from '@playwright/test';

/** A successful window.close() may destroy the CDP target before keydown is acknowledged. */
export async function closeReaderWithEscape(reader: Page, opener: Page): Promise<void> {
  expect(reader.isClosed()).toBe(false);
  expect(opener.isClosed()).toBe(false);
  // Subscribe before dispatching the real shortcut. Do not ignore a failure
  // unless it is the target-close race AND this very reader actually closes.
  const closed = reader.waitForEvent('close', { timeout: 5000 });
  await Promise.all([
    closed,
    reader.keyboard.down('Escape').catch((error: unknown) => {
      if (!(error instanceof Error) || !error.message.includes('Target page, context or browser has been closed')) throw error;
    }),
  ]);
  expect(reader.isClosed()).toBe(true);
  expect(opener.isClosed()).toBe(false);
}
