import { currentRequestContext } from '../../../../shared/api/request-context';
import { reportEmbedError } from './diagnostics';
import { useRef, useState } from 'react';
import { toast } from '../../../../shared/notifications/toast';
import { apiErrorStatus, deleteVaultPage, refreshAfterPageDeletes } from './api';
import { emitAppEvent } from './events';
import type { EmbedIdentity } from './identity';
import { rowScope } from './useEmbedRows';

const BATCH_SIZE = 4;

export function useEmbedDeletion(rows: readonly { id: string }[], t: EmbedIdentity['t'], reload: () => void) {
    const busy = useRef(false);
    const [pending, setPending] = useState<{ scope: string; ids: ReadonlySet<string> }>();
    const [progress, setProgress] = useState<{ done: number; total: number }>();
    const context = currentRequestContext();
    const scope = rowScope(null, '', '');
    const current = () => scope === rowScope(null, '', '');

    const onDeleteSelectedAdapter = async (ids: Set<string>) => {
        if (busy.current || !current()) return;
        const visible = new Set(rows.map(row => row.id));
        const selected = [...ids].filter(id => id && visible.has(id));
        if (!selected.length) return;
        busy.current = true;
        const total = selected.length;
        const moved: string[] = [];
        const missing: string[] = [];
        const failed: string[] = [];
        const loadingToastId = toast.loading(`${t('vault.trashing_records')} (${String(total)})`);
        setPending({ scope, ids: new Set(selected) });
        setProgress({ done: 0, total });
        try {
            for (let start = 0; start < total; start += BATCH_SIZE) {
                if (!current()) return;
                const batch = selected.slice(start, start + BATCH_SIZE);
                const results = await Promise.allSettled(batch.map(async id => deleteVaultPage(id, context)));
                if (!current()) return;
                results.forEach((result, index) => {
                    const id = batch[index];
                    if (!id) return;
                    if (result.status === 'fulfilled') moved.push(id);
                    else {
                        const status = apiErrorStatus(result.reason);
                        if (status === 404) missing.push(id);
                        else failed.push(typeof status === 'number' || typeof status === 'string' ? String(status) : '?');
                    }
                });
                setProgress({ done: start + batch.length, total });
            }
            // Only confirmed moves belong to the single global undo entry.
            for (const pageId of missing) emitAppEvent('gnosi:page-deleted', { pageId });
            if (moved.length) {
                emitAppEvent('gnosi:records-deleted', { ids: moved });
                void refreshAfterPageDeletes().catch((error: unknown) => { reportEmbedError('refresh after delete failed', error); });
                toast.success(t('vault.records_trashed', { count: moved.length }));
            }
            if (failed.length) toast.error(t('vault.records_delete_failed', {
                count: failed.length, reasons: [...new Set(failed)].join(', '),
            }));
            if (!moved.length && !missing.length) reload();
        } finally {
            toast.dismiss(loadingToastId);
            busy.current = false;
            setPending(undefined);
            setProgress(undefined);
        }
    };
    return {
        onDeleteSelectedAdapter,
        pendingIds: pending?.scope === scope ? pending.ids : undefined,
        deletionProgress: pending?.scope === scope ? progress : undefined,
    };
}
