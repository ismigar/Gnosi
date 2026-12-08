import { expect, it, vi } from 'vitest';
import type { SetStateAction } from 'react';
import { applyExternalCatalog } from './externalCatalogState';
import type { Page } from './types';

const book: Page = {
    id: 'book', title: 'Book', last_modified: '2026-12-06T22:00:00Z',
    metadata: { tag: 'reading', nested: { sections: ['first', 'second'], active: true } },
};
const current = { pages: [book], globalIndex: { book: 'Book', other: 'Other' } };

it('skips both state updates for equal fetched data even if object keys and duplicate rows differ', () => {
    const sync = vi.fn();
    const setIndex = vi.fn();
    applyExternalCatalog(current, {
        pages: [
            { ...book, title: 'Old duplicate', last_modified: '2026-12-05T22:00:00Z' },
            { ...book, metadata: { nested: { active: true, sections: ['first', 'second'] }, tag: 'reading' } },
        ],
        globalIndex: { other: 'Other', book: 'Book' },
    }, sync, setIndex);
    expect(sync).not.toHaveBeenCalled();
    expect(setIndex).not.toHaveBeenCalled();
});

it('applies real nested and removal changes, preserving the existing title-index identity when equal', () => {
    const sync = vi.fn();
    const setIndex = vi.fn<(action: SetStateAction<Record<string, string>>) => void>();
    const changed = { ...book, metadata: { tag: 'different', nested: book.metadata?.nested } };
    applyExternalCatalog(current, { ...current, pages: [changed] }, sync, setIndex);
    expect(sync).toHaveBeenLastCalledWith([changed]);
    const update = setIndex.mock.calls[0]?.[0];
    expect(typeof update === 'function' && update(current.globalIndex)).toBe(current.globalIndex);
    applyExternalCatalog(current, { ...current, pages: [] }, sync, setIndex);
    expect(sync).toHaveBeenLastCalledWith([]);
});

it('updates the title index without rebuilding the pages when only a title lookup changes', () => {
    const sync = vi.fn();
    const setIndex = vi.fn<(action: SetStateAction<Record<string, string>>) => void>();
    const lookup = { book: 'Book', other: 'Renamed' };
    applyExternalCatalog(current, { pages: [{ ...book }], globalIndex: lookup }, sync, setIndex);
    expect(sync).not.toHaveBeenCalled();
    expect(setIndex).toHaveBeenCalledOnce();
    const update = setIndex.mock.calls[0]?.[0];
    expect(typeof update === 'function' && update(current.globalIndex)).toBe(lookup);
});
