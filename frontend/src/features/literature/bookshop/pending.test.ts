import { afterEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { GnosiApiError } from '../../../shared/api/errors';
import { identity } from '../records/appleReadingSync';
import { attachBookFile } from '../workspace/literaturePdf';
import { registerEdition } from './books';
import { drain, monitorPending } from './pending';
import { listPending, removePending, updatePending, type PendingBook } from './pendingStore';

vi.mock('./pendingStore', () => ({ listPending: vi.fn(), updatePending: vi.fn(), removePending: vi.fn() }));
vi.mock('./books', () => ({ registerEdition: vi.fn(), wishes: () => [] }));
vi.mock('../workspace/literaturePdf', async importOriginal => ({
    ...await importOriginal<typeof import('../workspace/literaturePdf')>(), attachBookFile: vi.fn(),
}));

const scope = currentRequestContext();
const edition = { title: 'Port', author: 'M', vendor: 'Other', format: 'PDF', year: '', isbn: '', code: '' } as const;
const book = { id: 'existing', title: 'Port', author: 'M', editions: [edition], apple: '', isbn: '' };
function setup() {
    let busy = false;
    vi.stubGlobal('navigator', { locks: {
        async request(_: string, opts: { ifAvailable: boolean }, run: (lock: object | null) => Promise<unknown>) {
            if (busy && opts.ifAvailable) return run(null);
            busy = true;
            try { return await run({}); } finally { busy = false; }
        },
    } });
    const row: PendingBook = { key: 'first', created: 1, table: 'resources', owner: identity(scope),
        edition, file: new File(['%PDF-1.7'], 'Port.pdf') };
    vi.mocked(listPending).mockResolvedValue([row]);
    vi.mocked(removePending).mockImplementation(() => { vi.mocked(listPending).mockResolvedValue([]); return Promise.resolve(); });
    return row;
}
afterEach(() => { vi.useRealTimers(); vi.unstubAllGlobals(); vi.resetAllMocks(); });

it('resumes the confirmed id when the attachment was interrupted and clears only after success', async () => {
    const row = setup();
    vi.mocked(registerEdition).mockResolvedValue(book);
    vi.mocked(attachBookFile).mockRejectedValueOnce(new Error('offline')).mockResolvedValueOnce(true);
    await drain(scope, () => true);
    expect(listPending).toHaveBeenCalledWith(identity(scope));
    expect(updatePending).toHaveBeenCalledWith(expect.objectContaining({ book }));
    expect(removePending).not.toHaveBeenCalled();
    await drain(scope, () => true);
    expect(attachBookFile).toHaveBeenCalledOnce();
    await drain(scope, () => true, row.key);
    expect(registerEdition).toHaveBeenCalledOnce();
    expect(removePending).toHaveBeenCalledWith(row.key);
});

it('stops automatic retries for an ambiguous acquisition, and never drains a different vault', async () => {
    setup();
    vi.mocked(registerEdition).mockRejectedValue(new GnosiApiError(new Response(null, { status: 409 }), {}));
    await expect(drain({ ...scope, vaultId: 'other' }, () => true)).rejects.toThrow();
    await drain(scope, () => true);
    await drain(scope, () => true);
    expect(registerEdition).toHaveBeenCalledOnce();
    expect(updatePending).toHaveBeenCalledWith(expect.objectContaining({ conflict: true }));
    expect(attachBookFile).not.toHaveBeenCalled();
    expect(removePending).not.toHaveBeenCalled();
});

it('retries transient directory changes and does not blindly repeat an unconfirmed copy', async () => {
    const row = setup();
    vi.mocked(registerEdition).mockRejectedValueOnce(new GnosiApiError(new Response(null, { status: 409 }),
        { detail: 'Reference directory moved during duplicate check' })).mockResolvedValue(book);
    const copy = vi.fn();
    vi.mocked(attachBookFile).mockImplementation(async (_scope, _table, _id, _file, checkpoint) => {
        await checkpoint?.beforeUpload?.();
        copy();
        throw new Error('lost response');
    });
    await drain(scope, () => true);
    expect(row.conflict).toBe(false);
    row.retryAt = 0;
    await drain(scope, () => true);
    expect(row.uploading).toBe(true);
    row.retryAt = 0;
    await drain(scope, () => true);
    expect(copy).toHaveBeenCalledOnce();
    expect(removePending).not.toHaveBeenCalled();
});

it('resumes a temporary acquisition failure on its deadline, even across a restart', async () => {
    vi.useFakeTimers();
    const row = setup();
    vi.mocked(registerEdition)
        .mockRejectedValueOnce(new GnosiApiError(new Response(null, { status: 503 }), {}))
        .mockResolvedValue(book);
    vi.mocked(attachBookFile).mockResolvedValue(true);
    await drain(scope, () => true);
    expect(row.retryAt).toBe(Date.now() + 1000);
    const stop = monitorPending(scope);
    await vi.advanceTimersByTimeAsync(999);
    expect(registerEdition).toHaveBeenCalledOnce();
    await vi.advanceTimersByTimeAsync(1);
    expect(registerEdition).toHaveBeenCalledTimes(2);
    expect(attachBookFile).toHaveBeenCalledOnce();
    expect(removePending).toHaveBeenCalledWith(row.key);
    stop();
});

it('backs off persistent failures and cancels the wakeup on unmount', async () => {
    vi.useFakeTimers();
    const row = setup();
    vi.mocked(registerEdition).mockRejectedValue(new TypeError('fetch failed'));
    const stop = monitorPending(scope);
    await vi.advanceTimersByTimeAsync(1000);
    expect(registerEdition).toHaveBeenCalledTimes(2);
    expect(row.retryAt).toBe(Date.now() + 3000);
    stop();
    await vi.advanceTimersByTimeAsync(75000);
    expect(registerEdition).toHaveBeenCalledTimes(2);
    expect(removePending).not.toHaveBeenCalled();
});

it.each([['pending', 2], ['failed', 30]] as const)('honours the cloud %s retry minimum', async (availability, seconds) => {
    vi.useFakeTimers();
    const row = setup();
    const headers = { 'Retry-After': String(seconds), 'X-Gnosi-File-Availability': availability };
    vi.mocked(registerEdition).mockRejectedValueOnce(new GnosiApiError(new Response(null, { status: 503, headers }), {}))
        .mockResolvedValue(book);
    const stop = monitorPending(scope);
    try {
        await vi.advanceTimersByTimeAsync(seconds * 1000 - 1);
        expect(registerEdition).toHaveBeenCalledOnce();
        expect(row.retryAt).toBe(Date.now() + 1);
        await vi.advanceTimersByTimeAsync(1);
        expect(registerEdition).toHaveBeenCalledTimes(2);
        expect(removePending).toHaveBeenCalledWith(row.key);
    } finally { stop(); }
});

it('resumes an interrupted pre-upload check on restart without registering twice', async () => {
    vi.useFakeTimers();
    const row = setup();
    vi.mocked(registerEdition).mockResolvedValue(book);
    vi.mocked(attachBookFile).mockRejectedValueOnce(new TypeError('Failed to fetch')).mockResolvedValueOnce(true);
    await drain(scope, () => true);
    expect(row.retryAt).toBe(Date.now() + 1000);
    const stop = monitorPending(scope);
    try {
        await vi.advanceTimersByTimeAsync(999);
        expect(attachBookFile).toHaveBeenCalledOnce();
        await vi.advanceTimersByTimeAsync(1);
        expect(attachBookFile).toHaveBeenCalledTimes(2);
        expect(registerEdition).toHaveBeenCalledOnce();
        expect(removePending).toHaveBeenCalledWith(row.key);
    } finally { stop(); }
});

it('keeps the conservative delay for a conflict after registration', async () => {
    vi.useFakeTimers();
    const row = setup();
    vi.mocked(registerEdition).mockResolvedValue(book);
    vi.mocked(attachBookFile).mockRejectedValue(new GnosiApiError(new Response(null, { status: 409 }), {}));
    await drain(scope, () => true);
    expect(row.retryAt).toBe(Date.now() + 60_000);
    await vi.advanceTimersByTimeAsync(59_999);
    await drain(scope, () => true);
    expect(attachBookFile).toHaveBeenCalledOnce();
    expect(removePending).not.toHaveBeenCalled();
});
