import { currentRequestContext } from '../../../shared/api/request-context';
import { getActiveVaultSlug } from '../../../shared/api/vault-context';
import { deleteVaultPageInBatch, restoreVaultPageInBatch } from '../../../shared/api/vaults';
import { errorStatus } from './readers';

export function recordScope() {
    return JSON.stringify([currentRequestContext(), getActiveVaultSlug()]);
}

// Keep at most four writes active. A slow record does not hold up the next
// three slots. Preserve selection order in the single history entry.
export async function runRecordBatch(ids: readonly string[], action: 'delete' | 'restore', scope: string) {
    if (scope !== recordScope()) return;
    const context = currentRequestContext();
    const write = action === 'delete' ? deleteVaultPageInBatch : restoreVaultPageInBatch;
    const errors = new Map<string, number | undefined>();
    let cursor = 0;
    const batch = { interrupted: false };
    async function worker() {
        while (cursor < ids.length && !batch.interrupted) {
            if (scope !== recordScope()) {
                batch.interrupted = true;
                return;
            }
            const id = ids[cursor++];
            if (!id) continue;
            try {
                await write(id, context);
            } catch (error) {
                const status = errorStatus(error);
                // A missing record already has the requested state on delete.
                if (action !== 'delete' || status !== 404) errors.set(id, status);
            }
        }
    }
    await Promise.all(Array.from({ length: Math.min(ids.length, 4) }, worker));
    if (batch.interrupted || scope !== recordScope()) return;
    const succeeded = ids.filter(id => id && !errors.has(id));
    const failed = ids.filter(id => errors.has(id)).map(id => ({ id, status: errors.get(id) }));
    return { succeeded, failed };
}
