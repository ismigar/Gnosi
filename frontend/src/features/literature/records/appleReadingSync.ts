import { valid } from '../../../shared/resources/appleReading';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { readAppleBook, type AppleReading } from '../../../shared/api/apple-books';
import { fetchVaultPage, fetchVaultPagesByTable, patchVaultPage } from '../../../shared/api/vaults';
import { defineStorageKey, readStorage, stringStorageCodec, writeStorage } from '../../../shared/platform/browser-storage';
import { emitAppEvent, subscribeAppEvent } from '../../../shared/platform/app-events';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';

export { valid };

export function identity({ userId, userEmail, workspaceId, vaultId }: RequestContext) {
    return JSON.stringify([userId, userEmail, workspaceId, vaultId]);
}

function setting(scope: RequestContext) {
    return defineStorageKey(`gnosi.apple-books.sync:${identity(scope)}`, stringStorageCodec);
}

export function syncTable(scope: RequestContext) {
    return readStorage(setting(scope));
}

export function setSyncTable(scope: RequestContext, table: string) {
    if (identity(scope) !== identity(currentRequestContext()) || !writeStorage(setting(scope), table)) return false;
    emitAppEvent('gnosi:apple-books-sync');
    return true;
}

function sameReading(a: AppleReading, b: AppleReading) {
    return a.asset === b.asset && a.progress === b.progress && a.finished === b.finished
        && (a.annotations === b.annotations || (a.annotations?.length === b.annotations?.length
            && a.annotations?.every((note, i) => {
                const other = b.annotations?.[i];
                return other && note.key === other.key && note.note === other.note
                    && note.quote === other.quote && note.location === other.location;
            })));
}

async function sync(scope: RequestContext, table: string, signal: AbortSignal) {
    const active = () => !signal.aborted && syncTable(scope) === table
        && identity(currentRequestContext()) === identity(scope);
    if (!active()) return;
    // Background checks must not bring a cloud-only record back onto disk.
    const local = { ...scope, localOnly: true };
    const pages = await fetchVaultPagesByTable(table, { include_templates: false }, signal, local);
    for (const { id, metadata } of pages) {
        if (!active()) return;
        const source = metadata.apple_books_source;
        if (typeof source !== 'string' || !source || metadata.is_template) continue;
        try {
            const page = await fetchVaultPage(id, signal, local);
            if (!active()) return;
            if (!page.etag || page.id !== id || page.metadata.apple_books_source !== source
                || page.metadata.is_template || page.resolved_table_id !== table) continue;
            const saved = page.metadata.apple_books_reading;
            if (saved != null && !valid(saved)) continue;
            const { status, snapshot } = await readAppleBook({ page_id: id, table_id: table, action: 'preview' }, local);
            if (!active()) return;
            if (status !== 'ready' || !valid(snapshot) || !snapshot.asset
                || (saved && snapshot.asset !== saved.asset)
                || (page.metadata.apple_books_asset && page.metadata.apple_books_asset !== snapshot.asset)) continue;
            const reading = {
                asset: snapshot.asset,
                progress: snapshot.progress ?? saved?.progress ?? null,
                finished: snapshot.finished ?? saved?.finished ?? null,
                annotations: snapshot.annotations ?? saved?.annotations ?? null,
            };
            if (saved && sameReading(saved, reading)) continue;
            await patchVaultPage(id, { expected_etag: page.etag, metadata: { apple_books_reading: reading } },
                { context: scope, allowLocalSession: true, signal });
            if (active()) emitAppEvent('gnosi:apple-reading-updated', { id, source, reading });
        } catch {
            // Missing books, conflicts and temporary permission failures retry on the next pass.
        }
    }
}

export function watchAppleReading(scope: RequestContext) {
    let running: AbortController | undefined;
    let last = 0;
    let pending = false;
    let stopped = false;
    function run() {
        const table = syncTable(scope);
        if (!table || stopped) return;
        if (running) { pending = true; return; }
        last = Date.now();
        running = new AbortController();
        void sync(scope, table, running.signal).catch(() => undefined).finally(() => {
            running = undefined;
            if (pending) { pending = false; run(); }
        });
    }
    const change = () => { running?.abort(); run(); };
    const stopChange = subscribeAppEvent('gnosi:apple-books-sync', change);
    const stopStorage = subscribeWindowEvent('storage', event => {
        if (!event.key || event.key === setting(scope).name) change();
    });
    const stopFocus = subscribeWindowEvent('focus', () => {
        if (Date.now() - last >= 60000) run();
    });
    const timer = setInterval(run, 300000);
    run();
    return () => {
        stopped = true;
        running?.abort();
        stopChange();
        stopStorage();
        stopFocus();
        clearInterval(timer);
    };
}
