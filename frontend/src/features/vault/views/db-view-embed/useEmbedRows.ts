import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react';
import { getActiveVaultSlug } from '../../../../shared/api/vault-context';
import { currentRequestContext } from '../../../../shared/api/request-context';
import type { CandidateClauses } from '../../../../shared/api/vaults';
import type { FilterGroup } from '../../../../shared/filtering/vaultFilters';
import { apiErrorDetail, apiErrorStatus, fetchVaultPagesByTable, fetchViewCandidates } from './api';
import { candidatePlan, covers } from './candidatePlan';
import { reportEmbedError } from './diagnostics';
import type { EmbedInputs } from './inputs';
import { applyClientJoins } from './joins';
import { writeText } from './preferences';
import type { EmbedRow } from './types';

export function rowScope(pageId: string | null, viewId: string, tableId: string) {
    return JSON.stringify([currentRequestContext(), getActiveVaultSlug(), pageId, viewId, tableId]);
}

interface Batch {
    clauses: CandidateClauses;
    base: EmbedRow[];
    records: EmbedRow[];
    templates: EmbedRow[];
    total: number;
    time: number;
}

async function readBase(tableId: string, clauses: CandidateClauses, signal: AbortSignal) {
    if (clauses.length) {
        try {
            return await fetchViewCandidates(tableId, clauses, signal);
        } catch (error) {
            // Previous servers still support the complete, scoped table read.
            const status = apiErrorStatus(error);
            if (signal.aborted || (status !== 404 && status !== 405)) throw error;
        }
    }
    const pages = await fetchVaultPagesByTable(tableId, signal);
    return { pages, total: pages.filter(page => !page.metadata.is_template).length };
}

export function useEmbedRows(inputs: EmbedInputs, tree: FilterGroup, whole: boolean, hiddenIds?: ReadonlySet<string>) {
    const { pageId, viewId, view, rowRequest, reloadKey, setRawRecords, setTableRecords,
        setTemplates, setLoadDuration, setLoading, setError, t } = inputs;
    const tableId = view?.source_table_id || view?.table_id || '';
    const scope = rowScope(pageId, viewId, tableId);
    const joins = view?.joins;
    const joinKey = JSON.stringify(joins ?? []);
    const plan = whole || joins?.length ? [] : candidatePlan(tree, pageId);
    const planKey = JSON.stringify(plan);
    const nonce = inputs.ctx.viewSectionNonce;
    const ready = !!tableId && rowRequest?.scope === scope && rowRequest.reloadKey === reloadKey && rowRequest.nonce === nonce;
    // Private to this mounted block. Explicit reloads (writes, deletes, focus,
    // manual refresh) invalidate every subset, including cached empty results.
    const cacheKey = JSON.stringify([scope, reloadKey, joinKey, nonce]);
    const cacheRef = useRef<{ key: string; entries: Map<string, Batch> } | null>(null);
    const [published, setPublished] = useState<{ scope: string; batch: Batch; tree: FilterGroup; whole: boolean }>();
    const current = published?.scope === scope ? published : undefined;
    const enough = current && covers(current.batch.clauses, plan);
    const start = useEffectEvent(() => {
        if (!ready) return;
        if (cacheRef.current?.key !== cacheKey) cacheRef.current = { key: cacheKey, entries: new Map() };
        const cache = cacheRef.current.entries;
        const controller = new AbortController();
        const { signal } = controller;
        const obsolete = () => signal.aborted || scope !== rowScope(pageId, viewId, tableId);
        let timer: number | undefined;
        const publish = (batch: Batch) => {
            if (obsolete()) return;
            setPublished({ scope, batch, tree, whole });
            setRawRecords(batch.records);
            setTableRecords(batch.base);
            setTemplates(batch.templates);
            setLoading(false);
            setError('');
            const duration = performance.now() - startedAt;
            setLoadDuration(duration);
            try { writeText(`gnosi.view.lastLoad.${pageId ?? ''}.${viewId}`, String(Math.round(duration))); } catch { /* optional */ }
        };
        const startedAt = current ? performance.now() : rowRequest.startedAt;
        const load = async (attempt = 0): Promise<void> => {
            if (obsolete()) return;
            const cached = [...cache.values()].reverse().find(item =>
                performance.now() - item.time < 30000 && covers(item.clauses, plan));
            if (cached) { publish(cached); return; }
            try {
                const { pages, total } = await readBase(tableId, plan, signal);
                if (obsolete()) return;
                const base = pages.filter(p => !p.metadata.is_template);
                const templates = pages.filter(p => p.metadata.is_template === true);
                let records = base;
                if (joins?.length) {
                    try {
                        records = await applyClientJoins(base, joins, async id => {
                            if (obsolete()) return [];
                            return (await fetchVaultPagesByTable(id, signal)).filter(p => !p.metadata.is_template);
                        });
                    } catch (error) { if (!obsolete()) reportEmbedError('applyClientJoins failed', error); }
                }
                if (obsolete()) return;
                const batch = { base, records, templates, total, time: performance.now(),
                    clauses: base.length === total ? [] : plan };
                if (cache.size >= 4) cache.delete(cache.keys().next().value ?? '');
                cache.set(planKey, batch);
                publish(batch);
            } catch (error) {
                if (obsolete()) return;
                const disconnected = error instanceof Error && !apiErrorStatus(error)
                    && /^(Failed to fetch|Load failed|NetworkError when attempting to fetch resource\.?)$/i.test(error.message);
                if (disconnected && attempt < 2) {
                    timer = window.setTimeout(() => { void load(attempt + 1); }, attempt === 0 ? 300 : 1200);
                    return;
                }
                const message = t('errors.load_view', 'Error loading the view');
                setError(disconnected ? message : apiErrorDetail(error, message));
                setLoading(false);
            }
        };
        queueMicrotask(() => { void load(); });
        return () => { controller.abort(); window.clearTimeout(timer); };
    });
    useEffect(() => start(), [cacheKey, rowRequest, ready, planKey]);
    // Subtract each hidden row still in this snapshot once. A membership
    // notification and a pending request can refer to the same deletion.
    const batch = current?.batch;
    const totalCount = useMemo(() => {
        if (!batch || !hiddenIds?.size) return batch?.total ?? 0;
        const hidden = batch.base.reduce((n, row) => n + Number(hiddenIds.has(row.id)), 0);
        return Math.max(0, batch.total - hidden);
    }, [batch, hiddenIds]);
    return {
        totalCount,
        pending: !!current && !enough,
        displayTree: enough ? tree : current?.tree ?? tree,
        displayWhole: enough ? whole : current?.whole ?? whole,
        sameScope: !!current,
    };
}
