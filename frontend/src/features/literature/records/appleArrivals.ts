import { appleBooks } from '../../../shared/api/apple-books';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { defineStorageKey, readStorage, stringStorageCodec, writeStorage } from '../../../shared/platform/browser-storage';
import { emitAppEvent } from '../../../shared/platform/app-events';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { identity } from './appleReadingSync';

export const channels = ['files', 'purchases'] as const;
type Channel = typeof channels[number];

function key(scope: RequestContext, option: Channel | 'pending') {
    return defineStorageKey(`gnosi.apple-books.${option}:${identity(scope)}`, stringStorageCodec);
}

export function onlyPending(scope: RequestContext) {
    return readStorage(key(scope, 'pending')) === '1';
}

export function setOnlyPending(scope: RequestContext, active: boolean) {
    return identity(scope) === identity(currentRequestContext())
        && writeStorage(key(scope, 'pending'), active ? '1' : '');
}

function state(scope: RequestContext, channel: Channel) {
    const raw = readStorage(key(scope, channel));
    if (!raw) return;
    try {
        const data: unknown = JSON.parse(raw);
        if (typeof data === 'object' && data && 'table' in data && typeof data.table === 'string'
            && 'seen' in data && Array.isArray(data.seen) && data.seen.every(id => typeof id === 'string')) {
            return { table: data.table, seen: new Set<string>(data.seen), raw };
        }
    } catch { /* A missing baseline must never trigger a bulk import. */ }
}

export function enabled(scope: RequestContext, table: string, channel: Channel) {
    return state(scope, channel)?.table === table;
}

async function inventory(scope: RequestContext, table: string, channel: Channel, signal?: AbortSignal) {
    const rows = await appleBooks({ table_id: table, mode: 'auto', inventory: channel,
        covers: false, download: false }, scope, signal);
    return rows.map(({ source, watch_id: id }) => {
        if (!id || !source) throw new Error('Missing Apple Books identity');
        return { source, id };
    });
}

export async function configure(scope: RequestContext, table: string, channel: Channel, active: boolean) {
    if (identity(scope) !== identity(currentRequestContext())) return false;
    const setting = key(scope, channel);
    const previous = readStorage(setting);
    const seen = active ? (await inventory(scope, table, channel)).map(row => row.id) : [];
    return identity(scope) === identity(currentRequestContext()) && readStorage(setting) === previous
        && writeStorage(setting, active ? JSON.stringify({ table, seen }) : '');
}

async function check(scope: RequestContext, channel: Channel, signal: AbortSignal) {
    const saved = state(scope, channel);
    if (!saved) return;
    const { table, seen, raw } = saved;
    const setting = key(scope, channel);
    const current = () => !signal.aborted && identity(scope) === identity(currentRequestContext())
        && readStorage(setting) === raw;
    if (!current()) return;
    const arrivals = (await inventory(scope, table, channel, signal)).filter(row => !seen.has(row.id));
    if (!arrivals.length || !current()) return;
    const purchase = channel === 'purchases';
    for (let offset = 0; offset < arrivals.length && current(); offset += 500) {
        const batch = arrivals.slice(offset, offset + 500);
        const results = await appleBooks({ table_id: table, selected: batch.map(row => row.source),
            catalog: purchase, mode: purchase ? 'reference' : 'auto', download: false, covers: true }, scope, signal);
        if (!current()) return;
        const done = new Set(results.filter(row => ['duplicate', 'reference', 'copied'].includes(row.outcome))
            .map(row => row.source));
        for (const row of batch) if (done.has(row.source)) seen.add(row.id);
        if (results.some(row => row.outcome === 'reference' || row.outcome === 'copied')) {
            emitAppEvent('gnosi:apple-books-sync');
            emitAppEvent('gnosi:invalidatePreview', {});
        }
    }
    if (current()) writeStorage(setting, JSON.stringify({ table, seen: [...seen] }));
}

export function watchArrivals(scope: RequestContext) {
    const controller = new AbortController();
    let running = false;
    let last = 0;
    async function run() {
        if (running || controller.signal.aborted) return;
        running = true;
        last = Date.now();
        try {
            for (const channel of channels) {
                try { await check(scope, channel, controller.signal); }
                catch { /* Retry independently on the next poll, including permission failures. */ }
            }
        } finally { running = false; }
    }
    const stop = subscribeWindowEvent('focus', () => {
        if (Date.now() - last >= 60000) void run();
    });
    const timer = setInterval(() => { void run(); }, 300000);
    void run();
    return () => { controller.abort(); clearInterval(timer); stop(); };
}
