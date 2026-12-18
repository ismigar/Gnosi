import { useEffect } from 'react';
import { currentRequestContext } from '../../../shared/api/request-context';
import { openEventStream, supportsEventStreams } from '../../../shared/api/specialized-transports';
import { getActiveVaultSlug } from '../../../shared/api/vault-context';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { emitAppEvent, type PageMembershipEventDetail } from '../../../shared/platform/app-events';

export function decodePageMembership(data: unknown): PageMembershipEventDetail | undefined {
    if (typeof data !== 'string') return undefined;
    try {
        const payload: unknown = JSON.parse(data);
        if (!payload || typeof payload !== 'object' || !('action' in payload)) return undefined;
        if (payload.action === 'reset') return { action: 'reset' };
        if ((payload.action === 'deleted' || payload.action === 'restored') && 'pageId' in payload
            && typeof payload.pageId === 'string' && payload.pageId) {
            return { action: payload.action, pageId: payload.pageId };
        }
    } catch { /* malformed event: ignore */ }
    return undefined;
}

/** One stream per mounted dashboard, never per table. */
export function usePageMembershipEvents(): void {
    const context = useRequestContext();
    const slug = getActiveVaultSlug();
    useEffect(() => {
        if (!slug || !supportsEventStreams()) return undefined;
        const key = JSON.stringify(context);
        let source: EventSource;
        try {
            source = openEventStream(`/api/v1/vaults/${encodeURIComponent(slug)}/knowledge/synced-events`);
        } catch { return undefined; }
        let disposed = false;
        let alreadyConnected = false;
        const current = () => !disposed && slug === getActiveVaultSlug() && key === JSON.stringify(currentRequestContext());
        const onMembership = (event: Event) => {
            if (!(event instanceof MessageEvent) || !current()) return;
            const update = decodePageMembership(event.data);
            if (update) emitAppEvent('gnosi:page-membership', update);
        };
        const onReady = () => {
            if (!current()) return;
            // Events missed during sleep or disconnect are covered by one
            // reconciliation, not by an interval that reloads every view.
            if (alreadyConnected) emitAppEvent('gnosi:page-membership', { action: 'reset' });
            alreadyConnected = true;
        };
        source.addEventListener('page-membership', onMembership);
        source.addEventListener('ready', onReady);
        return () => {
            disposed = true;
            source.removeEventListener('page-membership', onMembership);
            source.removeEventListener('ready', onReady);
            source.close();
        };
    }, [context, slug]);
}
