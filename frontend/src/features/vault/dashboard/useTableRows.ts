import { useEffect, useEffectEvent, useMemo, useRef, useState } from 'react';
import { currentRequestContext } from '../../../shared/api/request-context';
import { getActiveVaultSlug } from '../../../shared/api/vault-context';
import { fetchTableCandidates, fetchVaultPagesByTable, fetchVaultTablePagesSnapshot, type CandidateClauses } from '../../../shared/api/vaults';
import type { FilterGroup } from '../../../shared/filtering/vaultFilters';
import { candidatePlan, covers } from '../views/db-view-embed/candidatePlan';
import { errorStatus, readPages } from './readers';
import type { Page, View } from './types';
import type { DashboardController } from './useDashboardController';

interface Batch {
    scope: string;
    clauses: CandidateClauses;
    rows: Page[];
    templates: Page[];
    joined: Page[];
    total: number;
    time: number;
}

// The displayed snapshot is independent of the dashboard page catalog.
function withoutDeleted(batch: Batch, ids?: ReadonlySet<string>): Batch {
    if (!ids?.size) return batch;
    const rows = batch.rows.filter(row => !ids.has(row.id));
    if (rows.length === batch.rows.length) return batch;
    return { ...batch, rows, total: Math.max(0, batch.total - (batch.rows.length - rows.length)) };
}

async function snapshot(tableId: string, clauses: CandidateClauses, signal: AbortSignal) {
    try {
        return await fetchTableCandidates(tableId, clauses, signal);
    } catch (error) {
        if (signal.aborted || ![404, 405].includes(Number(errorStatus(error)))) throw error;
        // Older servers only expose the complete canonical snapshot and raw templates.
        const [full, raw] = await Promise.all([
            fetchVaultTablePagesSnapshot(tableId, signal),
            fetchVaultPagesByTable(tableId, {}, signal, currentRequestContext()),
        ]);
        return { ...full, templates: raw.filter(row => row.metadata.is_template) };
    }
}

function identity() {
    return JSON.stringify([currentRequestContext(), getActiveVaultSlug()]);
}

// A result belongs to this pane. Even two panes of the same table can have
// different temporary filters. Never publish a subset into the page catalog.
export function useTableRows(d: DashboardController, tableId: string, view: View | undefined,
    tree: FilterGroup, whole: boolean, visible: boolean) {
    const joins = whole ? [] : [...new Set(view?.joins?.map(join => join.tableId).filter((id): id is string => !!id))];
    const plan = whole || joins.length ? [] : candidatePlan(tree, null);
    const key = JSON.stringify(plan);
    const owner = identity();
    const scope = JSON.stringify([owner, tableId, joins]);
    const enabled = visible && !!view && !d.isRegistryLoading;
    const cache = useRef<Batch[]>([]);
    const flight = useRef<AbortController | null>(null);
    const [last, setLast] = useState<{ batch: Batch; tree: FilterGroup; whole: boolean }>();
    const [failed, setFailed] = useState('');
    const snapshotForPane = last?.batch.scope === scope ? last.batch : undefined;
    const current = useMemo(() => snapshotForPane && withoutDeleted(snapshotForPane, d.pendingDeleteIds),
        [snapshotForPane, d.pendingDeleteIds]);
    const request = JSON.stringify([scope, key]);
    const load = useEffectEvent(async (refresh: boolean, removed?: ReadonlySet<string>) => {
        // Commit confirmed removals before dropping the pending mask, even
        // if reloading the table subsequently fails or returns stale data.
        if (removed?.size) setLast(previous => previous?.batch.scope === scope
            ? { ...previous, batch: withoutDeleted(previous.batch, removed) } : previous);
        flight.current?.abort();
        if (refresh) cache.current = [];
        if (!enabled) return;
        const controller = new AbortController();
        flight.current = controller;
        const { signal } = controller;
        const obsolete = () => signal.aborted || owner !== identity();
        setFailed('');
        const hit = cache.current.find(batch => batch.scope === scope
            && performance.now() - batch.time < 30000 && covers(batch.clauses, plan));
        if (hit) { setLast({ batch: hit, tree, whole }); return; }
        try {
            const [data, ...related] = await Promise.all([
                snapshot(tableId, plan, signal),
                ...joins.map(id => fetchVaultPagesByTable(id, {}, signal, currentRequestContext())),
            ]);
            if (obsolete()) return;
            const rows = data.pages;
            const batch = withoutDeleted({ scope, rows, templates: readPages(data.templates), joined: readPages(related.flat()),
                time: performance.now(), total: data.visible_count, clauses: rows.length === data.visible_count ? [] : plan }, removed);
            cache.current = [batch, ...cache.current.slice(0, 3)];
            setLast({ batch, tree, whole });
        } catch {
            if (!obsolete()) setFailed(request);
        }
    });
    const register = d.registerTableRefresh;
    const dependencies = JSON.stringify([tableId, ...joins]);
    useEffect(() => {
        const refresh = (removed?: ReadonlySet<string>) => load(true, removed);
        const ids: string[] = JSON.parse(dependencies) as string[];
        const stops = ids.map(id => register(id, refresh));
        return () => { stops.forEach(stop => { stop(); }); flight.current?.abort(); cache.current = []; };
    }, [register, dependencies, owner]);
    useEffect(() => {
        if (!enabled) {
            if (!visible) cache.current = [];
            return;
        }
        let cancelled = false;
        queueMicrotask(() => { if (!cancelled) void load(false); });
        return () => { cancelled = true; flight.current?.abort(); };
    }, [enabled, request, visible]);
    const pending = !current || !covers(current.clauses, plan);
    return { current, pending, failed: failed === request,
        displayTree: current && pending && last ? last.tree : tree,
        displayWhole: current && pending && last ? last.whole : whole };

}
