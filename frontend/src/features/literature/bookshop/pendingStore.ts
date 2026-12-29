import type { Edition, ShelfBook } from '../../../shared/api/bookshop';

export interface PendingBook {
    key: string;
    owner: string;
    table: string;
    edition: Edition;
    created: number;
    file: File;
    book?: ShelfBook;
    uploading?: boolean;
    uploaded?: string;
    retryAt?: number;
    failures?: number;
    conflict?: boolean;
}

// One atomic commit includes a byte-backed File, not a handle to the original path.
async function database(): Promise<IDBDatabase> {
    return new Promise((resolve, reject) => {
        const open = indexedDB.open('gnosi.bookshop.pending', 1);
        open.onupgradeneeded = () => {
            open.result.createObjectStore('books', { keyPath: 'key' }).createIndex('owner', 'owner');
        };
        open.onsuccess = () => { resolve(open.result); };
        open.onerror = () => { reject(open.error ?? new Error("Cannot open pending books")); };
    });
}

async function transaction<T>(mode: IDBTransactionMode, action: (store: IDBObjectStore) => IDBRequest<T>) {
    const db = await database();
    try {
        return await new Promise<T>((resolve, reject) => {
            const tx = db.transaction('books', mode, { durability: 'strict' });
            const request = action(tx.objectStore('books'));
            tx.oncomplete = () => { resolve(request.result); };
            tx.onabort = () => { reject(tx.error ?? new Error('Pending book not stored')); };
        });
    } finally { db.close(); }
}

export async function listPending(owner: string): Promise<PendingBook[]> {
    const rows: unknown[] = await transaction('readonly', store => store.index('owner').getAll(owner));
    return rows.filter((value): value is PendingBook => {
        if (!value || typeof value !== 'object') return false;
        const row: Partial<PendingBook> = value;
        return row.owner === owner && typeof row.key === 'string' && typeof row.table === 'string'
            && typeof row.edition?.title === 'string' && typeof row.created === 'number' && row.file instanceof File;
    }).sort((a, b) => b.created - a.created);
}

export async function addPending(row: PendingBook) {
    try {
        await transaction('readwrite', store => store.add(row));
        return true;
    } catch (error) {
        if (error instanceof DOMException && error.name === 'ConstraintError') return false;
        throw error;
    }
}

export async function updatePending(row: PendingBook) {
    await transaction('readwrite', store => store.put(row));
}

export async function removePending(key: string) {
    await transaction('readwrite', store => store.delete(key));
}
