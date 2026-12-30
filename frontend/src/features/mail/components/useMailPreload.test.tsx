import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';

import { fetchMailMessage } from '../../../shared/api/mail';
import { createMailImageWarnings } from './mailImagePolicy';
import { MailPreload, useFirstMessages, useMailPreload } from './useMailPreload';

vi.mock('../../../shared/api/mail', async importOriginal => ({
  ...await importOriginal<typeof import('../../../shared/api/mail')>(), fetchMailMessage: vi.fn(),
}));

const rows = Array.from({ length: 14 }, (_, index) => ({
  id: String(index), type: 'Received', source: 'microsoft', account: 'mail@example.test',
}));

function List({ folder }: { readonly folder: string }) {
  useFirstMessages(rows, folder, true);
  return null;
}

const noWarnings = createMailImageWarnings();
function Page({ folder }: { readonly folder: string }) {
  const session = useMailPreload(folder, noWarnings);
  return <MailPreload.Provider value={session}><List folder={folder} /></MailPreload.Provider>;
}

it('warms only the first ten rows without a reader and cancels outstanding work across folders', async () => {
  vi.useFakeTimers();
  const root = createRoot(document.createElement('div'));
  const read = vi.mocked(fetchMailMessage);
  try {
    read.mockRejectedValue(new Error('offline'));
    act(() => { root.render(<Page folder="INBOX" />); });
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    expect(read.mock.calls.map(([id]) => id)).toEqual(rows.slice(0, 10).map(row => row.id));
    read.mockClear();
    read.mockImplementation(() => new Promise(() => undefined));
    act(() => { root.render(<Page folder="ARCHIVE" />); });
    await act(async () => { await vi.advanceTimersByTimeAsync(200); });
    expect(read).toHaveBeenCalledTimes(3);
    const pending = read.mock.calls.map(call => call[2]);
    expect(pending.every(signal => signal && !signal.aborted)).toBe(true);
    act(() => { root.render(<Page folder="STARRED" />); });
    expect(pending.every(signal => signal?.aborted)).toBe(true);
  } finally {
    act(() => { root.unmount(); });
    vi.useRealTimers();
    vi.resetAllMocks();
  }
});
