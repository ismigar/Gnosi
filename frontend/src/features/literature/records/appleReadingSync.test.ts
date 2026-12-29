import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { setSyncTable, watchAppleReading } from './appleReadingSync';

const api = vi.hoisted(() => ({ fetchVaultPagesByTable: vi.fn(), fetchVaultPage: vi.fn(), patchVaultPage: vi.fn(),
    readAppleBook: vi.fn() }));
vi.mock('../../../shared/api/vaults', () => api);
vi.mock('../../../shared/api/apple-books', () => api);
const context = currentRequestContext();
const linked = { id: 'book', metadata: { apple_books_source: 'book.epub' }, etag: 'r1', resolved_table_id: 'refs' };
const reading = { asset: 'a', progress: 0.3, finished: false,
    annotations: [{ key: 'id', note: 'note', quote: 'highlight', location: 'ch1' }] };
let stop: () => void;
beforeEach(() => {
    vi.useFakeTimers();
    api.fetchVaultPagesByTable.mockResolvedValue([{ id: 'other', metadata: {} }, linked]);
    api.fetchVaultPage.mockResolvedValue(linked);
    api.readAppleBook.mockResolvedValue({ status: 'ready', snapshot: reading });
    setSyncTable(context, 'refs');
});
afterEach(() => {
    stop();
    setSyncTable(context, '');
    vi.useRealTimers();
    vi.resetAllMocks();
});

it('syncs existing imports on startup, after import and periodically, skipping unchanged readings', async () => {
    stop = watchAppleReading({ vaultId: context.vaultId, userId: context.userId,
        workspaceId: context.workspaceId, userEmail: context.userEmail });
    await vi.advanceTimersByTimeAsync(0);
    expect(api.fetchVaultPage).toHaveBeenCalledTimes(1);
    for (const call of [api.fetchVaultPagesByTable, api.fetchVaultPage, api.readAppleBook]) {
        expect(call.mock.calls[0]?.at(-1)).toMatchObject({ localOnly: true, vaultId: context.vaultId });
    }
    expect(api.patchVaultPage).toHaveBeenCalledWith('book', { expected_etag: 'r1', metadata: { apple_books_reading: reading } },
        expect.objectContaining({ context }));
    api.fetchVaultPage.mockResolvedValue({ ...linked, metadata: { ...linked.metadata, apple_books_reading: reading } });
    emitAppEvent('gnosi:apple-books-sync');
    await vi.advanceTimersByTimeAsync(300000);
    expect(api.readAppleBook).toHaveBeenCalledTimes(3);
    expect(api.patchVaultPage).toHaveBeenCalledTimes(1);
    setSyncTable(context, '');
    await vi.advanceTimersByTimeAsync(300000);
    expect(api.readAppleBook).toHaveBeenCalledTimes(3);
});

it('retains existing notes when only progress is available and rejects changed identity', async () => {
    api.fetchVaultPage.mockResolvedValue({ ...linked, metadata: { ...linked.metadata, apple_books_reading: reading } });
    api.readAppleBook.mockResolvedValueOnce({ status: 'ready', snapshot: { ...reading, progress: 0.4, annotations: null } })
        .mockResolvedValueOnce({ status: 'ready', snapshot: { ...reading, asset: 'unrelated' } })
        .mockResolvedValueOnce({ status: 'unavailable', snapshot: null });
    stop = watchAppleReading(context);
    await vi.advanceTimersByTimeAsync(600000);
    expect(api.patchVaultPage).toHaveBeenCalledTimes(1);
    expect(api.patchVaultPage.mock.calls[0]?.[1]).toEqual({
        expected_etag: 'r1', metadata: { apple_books_reading: { ...reading, progress: 0.4 } },
    });
});

it('cancels a preview when leaving the vault without patching or overlapping', async () => {
    let resolve!: (value: unknown) => void; const promise = new Promise(r => { resolve = r; });
    api.readAppleBook.mockReturnValue(promise);
    stop = watchAppleReading(context);
    await vi.advanceTimersByTimeAsync(300000);
    expect(api.readAppleBook).toHaveBeenCalledTimes(1);
    stop();
    resolve({ status: 'ready', snapshot: reading });
    await vi.advanceTimersByTimeAsync(0);
    expect(api.patchVaultPage).not.toHaveBeenCalled();
});
