import type { Edition, ShelfBook } from '../../../shared/api/bookshop';
import { GnosiApiError } from '../../../shared/api/errors';
import type { RequestContext } from '../../../shared/api/request-context';
import { identity } from '../records/appleReadingSync';
import { assertLiteraturePdfScope, attachBookFile, validateBookFile } from '../workspace/literaturePdf';
import { matches, registerEdition, setWish, wishes } from './books';
import { addPending, listPending, removePending, updatePending, type PendingBook } from './pendingStore';

type Result = { book: ShelfBook; attached: boolean };
const listeners = new Set<(owner: string, result?: Result) => void>();
function notify(owner: string, result?: Result) {
    for (const listener of listeners) listener(owner, result);
}

export function observePending(scope: RequestContext, callback: (result?: Result) => void) {
    const listener = (owner: string, result?: Result) => {
        if (owner === identity(scope)) callback(result);
    };
    listeners.add(listener);
    return () => { listeners.delete(listener); };
}

export async function enqueue(scope: RequestContext, table: string, edition: Edition, file: File) {
    await validateBookFile(file);
    const bytes = await file.arrayBuffer();
    const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))).map(byte => byte.toString(16).padStart(2, '0')).join('');
    const owner = identity(scope);
    assertLiteraturePdfScope(scope);
    const added = await addPending({
        // Manual entries lack a store code. Give the API a stable exact match
        // even when a title-only acquisition was committed but its reply was lost.
        owner, table, edition: edition.code ? edition : { ...edition, code: 'gnosi_' + digest }, key: JSON.stringify([owner, table, digest]), created: Date.now(),
        file: new File([bytes], file.name, { type: file.type, lastModified: file.lastModified }),
    });
    notify(owner);
    return added;
}

async function verify(scope: RequestContext, row: PendingBook, allowUpload: boolean) {
    const { owner, table, edition, file } = row;
    assertLiteraturePdfScope(scope);
    if (!row.book) {
        row.book = await registerEdition(scope, table, edition);
        row.failures = 0;
        await updatePending(row);
        notify(owner);
    }
    const book = row.book;
    assertLiteraturePdfScope(scope);
    const attached = await attachBookFile(scope, table, book.id, file, {
        uploaded: row.uploaded,
        beforeUpload: async () => {
            if (row.uploading && !allowUpload) throw new Error('Unconfirmed upload');
            row.uploading = true;
            await updatePending(row);
        },
        save: async path => {
            row.uploaded = path;
            row.uploading = false;
            await updatePending(row);
        },
    });
    await removePending(row.key);
    try {
        const found = wishes(scope).filter(o => matches([o], book));
        if (found.length) setWish(scope, found, false);
    } catch { /* A wishlist failure must never replay a completed upload. */ }
    notify(owner, { book, attached });
}

// A cold vault can be briefly unavailable. Retry registration and read-only attachment checks:
// never expedite an uncertain upload, a conflict or a rate-limited request.
function retryDelay(row: PendingBook, error: unknown) {
    if (row.conflict || row.uploading || row.uploaded) return 60_000;
    const delay = [1000, 3000, 10_000, 30_000][row.failures ?? 0] ?? 60_000;
    if (!(error instanceof GnosiApiError)) return error instanceof TypeError || row.book ? delay : 60_000;
    const headers = error.response.headers;
    const retry = headers.get('Retry-After');
    const minimum = retry === null ? 0 : /^\d+$/u.test(retry) ? Number(retry) * 1000 : Date.parse(retry) - Date.now();
    const availability = headers.get('X-Gnosi-File-Availability');
    const transient = ([408, 500, 502, 503, 504].includes(error.status) || (error.status === 409 && !row.book))
        && (!availability || availability === 'pending' || availability === 'failed');
    if (!Number.isFinite(minimum)) return 60_000;
    return Math.max(minimum, transient ? delay : 60_000);
}

// Serialize across windows. Reopen the store after taking the lock, including
// after a crash. A missed response is reconciled by the normal acquisition API.
export async function drain(scope: RequestContext, active: () => boolean, retryKey?: string, allowUpload = false) {
    const owner = identity(scope);
    return navigator.locks.request('gnosi.bookshop.' + owner, { ifAvailable: !retryKey }, async lock => {
        if (!lock || !active()) return;
        let next = Infinity;
        const rows = await listPending(owner);
        for (const row of rows.reverse()) {
            if (!active()) return;
            if (retryKey ? row.key !== retryKey : row.conflict) continue;
            if (!retryKey && row.retryAt && row.retryAt > Date.now()) {
                next = Math.min(next, row.retryAt);
                continue;
            }
            assertLiteraturePdfScope(scope);
            try {
                await verify(scope, row, Boolean(retryKey && allowUpload));
            } catch (error) {
                row.conflict = error instanceof GnosiApiError && (error.status === 422 ||
                    (error.status === 409 && !/moved during duplicate check/iu.test(error.message) && !row.book));
                row.retryAt = Date.now() + retryDelay(row, error);
                row.failures = (row.failures ?? 0) + 1;
                if (!row.conflict) next = Math.min(next, row.retryAt);
                await updatePending(row);
                notify(owner);
            }
        }
        return next;
    });
}

export function monitorPending(scope: RequestContext) {
    let active = true;
    let wake: ReturnType<typeof setTimeout> | undefined;
    let deadline = Infinity;
    function run() {
        void drain(scope, () => active).then(next => {
            if (!active || next === undefined || next >= deadline || next - Date.now() > 15_000) return;
            clearTimeout(wake);
            deadline = next;
            wake = setTimeout(() => {
                deadline = Infinity;
                run();
            }, Math.max(0, next - Date.now()));
        }).catch(() => undefined);
    }
    const stop = observePending(scope, run);
    const timer = setInterval(run, 15_000);
    run();
    return () => { active = false; stop(); clearInterval(timer); clearTimeout(wake); };
}

export async function discardConflict(scope: RequestContext, key: string) {
    const owner = identity(scope);
    await navigator.locks.request('gnosi.bookshop.' + owner, async () => {
        assertLiteraturePdfScope(scope);
        const row = (await listPending(owner)).find(item => item.key === key);
        if (!row?.conflict || row.book) return;
        await removePending(row.key);
        notify(owner);
    });
}
