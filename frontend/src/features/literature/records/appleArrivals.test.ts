import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { currentRequestContext } from '../../../shared/api/request-context';
import { appleBooks, type AppleBook } from '../../../shared/api/apple-books';
import { configure, enabled, watchArrivals } from './appleArrivals';

vi.mock('../../../shared/api/apple-books', () => ({ appleBooks: vi.fn() }));
const scope = currentRequestContext();
const api = vi.mocked(appleBooks);
function row(id: string, outcome: AppleBook['outcome'] = 'preview'): AppleBook {
    return { source: id, watch_id: id, title: '', author: '', kind: '', status: 'file', duplicate: false, outcome };
}
let stop: (() => void) | undefined;
beforeEach(() => { vi.useFakeTimers(); });
afterEach(async () => {
    stop?.();
    await configure(scope, 'refs', 'files', false);
    await configure(scope, 'refs', 'purchases', false);
    vi.useRealTimers();
    vi.resetAllMocks();
});
it('takes independent baselines, ignores token changes, remembers duplicates and retries failures', async () => {
    api.mockResolvedValueOnce([row('old')]).mockResolvedValueOnce([row('prior')]);
    expect(await configure(scope, 'refs', 'files', true)).toBe(true);
    expect(await configure(scope, 'refs', 'purchases', true)).toBe(true);
    expect(enabled({ ...scope, vaultId: 'other' }, 'refs', 'files')).toBe(false);
    const files = [{ ...row('old'), source: 'updated' }, row('new'), row('duplicate'), row('later')];
    api.mockResolvedValueOnce(files)
        .mockResolvedValueOnce([row('new', 'copied'), row('duplicate', 'duplicate'), row('later', 'failed')])
        .mockRejectedValueOnce(new Error('permission'));
    stop = watchArrivals(scope);
    await vi.advanceTimersByTimeAsync(0);
    expect(api.mock.calls[3]?.[0]).toMatchObject({ selected: ['new', 'duplicate', 'later'], mode: 'auto', download: false });
    api.mockResolvedValueOnce(files).mockResolvedValueOnce([row('later', 'reference')])
        .mockResolvedValueOnce([row('prior'), row('purchase')]).mockResolvedValueOnce([row('purchase', 'reference')]);
    await vi.advanceTimersByTimeAsync(300000);
    expect(api.mock.calls[6]?.[0].selected).toEqual(['later']);
    expect(api.mock.calls[8]?.[0]).toMatchObject({ selected: ['purchase'], catalog: true, mode: 'reference' });
    await configure(scope, 'refs', 'files', false);
    api.mockResolvedValueOnce([row('purchase')]);
    await vi.advanceTimersByTimeAsync(300000);
    expect(api).toHaveBeenCalledTimes(10);
});
it('fails closed without access and stops when disabled during inventory', async () => {
    api.mockRejectedValueOnce(new Error('permission'));
    await expect(configure(scope, 'refs', 'purchases', true)).rejects.toThrow();
    expect(enabled(scope, 'refs', 'purchases')).toBe(false);
    api.mockResolvedValueOnce([]).mockResolvedValueOnce([row('new')]);
    await configure(scope, 'refs', 'files', true);
    stop = watchArrivals(scope);
    await configure(scope, 'refs', 'files', false);
    await vi.advanceTimersByTimeAsync(0);
    expect(api).toHaveBeenCalledTimes(3);
});
