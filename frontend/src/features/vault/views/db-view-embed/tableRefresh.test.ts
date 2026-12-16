import { expect, it, vi } from 'vitest';
import { fetchVaultPagesByTable } from './api';

const get = vi.hoisted(() => vi.fn());
vi.mock('../../../../shared/api/client', () => ({ apiClient: { GET: get } }));

it('does not attach a refresh to an outstanding pre-deletion table request', async () => {
    let finish = () => {};
    const response = (ids: string[]) => ({
        data: ids.map(id => ({ id, title: id, metadata: {} })), response: new Response(),
    });
    get.mockImplementationOnce(() => new Promise(resolve => {
        finish = () => { resolve(response(['a', 'deleted'])); };
    })).mockResolvedValueOnce(response(['a']));
    const old = fetchVaultPagesByTable('books');
    const fresh = fetchVaultPagesByTable('books');
    finish();
    expect((await fresh).map(row => row.id)).toEqual(['a']);
    expect((await old).map(row => row.id)).toEqual(['a', 'deleted']);
});
