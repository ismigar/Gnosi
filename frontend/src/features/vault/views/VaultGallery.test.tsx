import { resetBrowserTestStorage } from '../../../../tests/browser-storage';
import { act, type ComponentProps } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { VaultGallery } from './VaultGallery';
import type { GalleryContentPreview } from './GalleryCardPreview';
import type { VaultBulkActionsBarProps } from '../../../shared/record-views/VaultBulkActionsBar';
import type { VaultViewBodyProps } from './VaultViewBody';
import type { GalleryNote } from './vault-gallery/vaultGalleryModel';


const mocks = vi.hoisted(() => ({
    onNoteSelect: vi.fn(),
    openKeyboardPreview: vi.fn(),
    contentPreview: vi.fn<(props: ComponentProps<typeof GalleryContentPreview>) => void>(),
    bulkActions: vi.fn<(props: VaultBulkActionsBarProps) => void>(),
}));
const reactTestGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
};


vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string | { readonly defaultValue?: string }) => (
            typeof fallback === 'string' ? fallback : fallback?.defaultValue ?? key
        ),
    }),
}));


vi.mock('../../../shared/i18n/useLocaleSettings', () => ({
    useLocaleSettings: () => ({
        currencyCode: 'EUR',
        dateFormat: 'locale',
        dateLocale: 'en-US',
        decimalSymbol: '.',
        numberLocale: 'en-US',
    }),
}));


vi.mock('../../../shared/editor/useTitlePreview', () => ({
    useTitlePreview: () => ({
        getTitleProps: () => ({}),
        openForKeyboard: mocks.openKeyboardPreview,
        preview: null,
    }),
}));


vi.mock('../../../shared/record-views/VaultBulkActionsBar', () => ({ VaultBulkActionsBar: (props: VaultBulkActionsBarProps) => {
    mocks.bulkActions(props);
    return <button onClick={() => props.onDeleteSelected?.()}>Delete selection</button>;
} }));

vi.mock('./GalleryCardPreview', () => ({
    GalleryContentPreview: (props: ComponentProps<typeof GalleryContentPreview>) => {
        mocks.contentPreview(props);
        return <div data-content-preview={props.note?.id} />;
    },
    GalleryOpenButton: ({ pageId, onOpen }: { pageId: string; onOpen?: (id: string) => void }) => <button aria-label="Open record" onClick={(event) => { event.stopPropagation(); onOpen?.(pageId); }}>↗</button>,
}));


describe('VaultGallery', () => {
    let container: HTMLDivElement;
    let root: Root;
    const originalScrollIntoView = Object.getOwnPropertyDescriptor(HTMLElement.prototype, 'scrollIntoView');

    beforeEach(() => {
        reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
        container = document.createElement('div');
        document.body.append(container);
        root = createRoot(container);
        resetBrowserTestStorage('session');
    });

    afterEach(() => {
        act(() => {
            root.unmount();
        });
        container.remove();
        delete reactTestGlobal.IS_REACT_ACT_ENVIRONMENT;
        vi.clearAllMocks();
        vi.useRealTimers();
        vi.restoreAllMocks();
        if (originalScrollIntoView) Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', originalScrollIntoView);
        else Reflect.deleteProperty(HTMLElement.prototype, 'scrollIntoView');
    });

    it('opens only through the arrow, not the card or title', () => {
        act(() => {
            root.render(<VaultGallery
                activeView={{ galleryPreview: 'none' }}
                notes={[{ id: 'page-1', metadata: {}, title: 'Research note' }]}
                onNoteSelect={mocks.onNoteSelect}
                searchTerm=""
            />);
        });

        expect(container.textContent).toContain('Research note');
        const card = container.querySelector<HTMLDivElement>('div[tabindex="-1"]');
        if (!card) throw new Error('Gallery card not rendered');
        act(() => {
            card.click();
        });
        act(() => { container.querySelector('h3')?.click(); });
        expect(mocks.onNoteSelect).not.toHaveBeenCalled();
        act(() => { container.querySelector<HTMLButtonElement>('[aria-label="Open record"]')?.click(); });
        expect(mocks.onNoteSelect).toHaveBeenCalledExactlyOnceWith('page-1');
    });

    it('keeps the complete title and separate selection and open actions on cards without artwork', () => {
        const title = 'Presentation of the neighbourhood project';
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'cover' }}
                notes={[{ id: 'page-1', title, metadata: {} }]} onNoteSelect={mocks.onNoteSelect} />);
        });
        const heading = container.querySelector('h3');
        expect(heading?.title).toBe(title);
        expect(heading?.textContent).toBe(title);
        const row = heading?.parentElement;
        const selection = row?.querySelector<HTMLInputElement>('input[type="checkbox"][aria-label]');
        const open = row?.querySelector<HTMLButtonElement>('[aria-label="Open record"]');
        if (!selection || !open) throw new Error('Gallery action missing');
        act(() => { selection.click(); });
        expect(selection.checked).toBe(true);
        expect(mocks.onNoteSelect).not.toHaveBeenCalled();
        act(() => { open.click(); });
        expect(mocks.onNoteSelect).toHaveBeenCalledExactlyOnceWith('page-1');
        expect(selection.checked).toBe(true);
    });

    it('keeps record creation separate from view settings', () => {
        const onCreateRecord = vi.fn();
        act(() => {
            root.render(<VaultGallery
                activeView={{ galleryPreview: 'none' }}
                notes={[]}
                onCreateRecord={onCreateRecord}
                onNoteSelect={mocks.onNoteSelect}
            />);
        });

        const addButton = Array.from(container.querySelectorAll('button'))
            .find((button) => button.textContent.includes('Add record'));
        if (!addButton) throw new Error('Add record button not rendered');
        act(() => {
            addButton.click();
        });
        expect(onCreateRecord).toHaveBeenCalledOnce();
    });

    it('accepts the Body contract and passes open notes unchanged to content previews', () => {
        const metadata: Record<string, unknown> = { extension: new Map([['key', 4n]]) };
        metadata.self = metadata;
        const notes = [
            { id: 'open', metadata, title: 42, body_md: { toString: () => 'Content' } },
            { id: 'null', metadata: null },
        ];
        const props: Omit<VaultViewBodyProps, 'templates'> = {
            activeView: { galleryPreview: 'content', cardSize: { imported: true }, sorts: [] },
            notes,
            allNotes: notes,
            searchTerm: '',
            onUpdateNote: () => new Map(),
        };
        act(() => { root.render(<VaultGallery {...props} />); });
        expect(mocks.contentPreview.mock.calls[0]?.[0].note).toBe(notes[0]);
        expect(mocks.contentPreview.mock.calls[1]?.[0].note).toBe(notes[1]);
        expect(notes[0]?.metadata).toBe(metadata);
        expect(container.querySelector('h3')?.title).toBe('42');
        expect(container.textContent).toContain('Untitled');
        const card = container.querySelector<HTMLDivElement>('div[tabindex="-1"]');
        if (!card) throw new Error('Gallery card not rendered');
        act(() => {
            card.click();
            card.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }));
            mocks.contentPreview.mock.calls[0]?.[0].onNoteSelect?.('open');
        });
    });

    it.each([
        { title: undefined, text: 'Untitled', attribute: null },
        { title: null, text: 'Untitled', attribute: null },
        { title: '', text: 'Untitled', attribute: '' },
        { title: false, text: 'Untitled', attribute: null },
        { title: true, text: '', attribute: null },
        { title: 0, text: 'Untitled', attribute: '0' },
        { title: 42n, text: '42', attribute: '42' },
    ])('keeps scalar title rendering for $title', ({ title, text, attribute }) => {
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'none' }}
                notes={[{ id: 'n1', title, metadata: null }]} searchTerm="" />);
        });
        expect(container.querySelector('h3')?.textContent).toBe(text);
        expect(container.querySelector('h3')?.getAttribute('title')).toBe(attribute);
    });

    it('keeps real search, filters and sorting with open metadata', () => {
        const metadata = { Status: 'Doing', Rank: { valueOf: () => 2 }, opaque: new Set([4n]) };
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'none',
                filters: [{ field: 'Status', operator: 'equals', value: 'Doing' }],
                sorts: [{ field: 'title', direction: 'asc' }],
            }} notes={[
                { id: 'b', title: 'Research B', metadata },
                { id: 'a', title: 'Research A', metadata },
                { id: 'filtered', title: 'Research C', metadata: { Status: 'Done' } },
                { id: 'search', title: 'Other', metadata },
                { id: 'null', metadata: null },
            ]} searchTerm="research" />);
        });
        expect(Array.from(container.querySelectorAll('h3'), node => node.textContent))
            .toEqual(['Research A', 'Research B']);
    });

    it('resolves an imported cover key and display settings at their use sites', () => {
        const coverField = { toString() { return this.field; }, field: 'Cover' };
        act(() => {
            root.render(<VaultGallery activeView={{ coverField, imageFit: 'cover', cardSize: 'small' }}
                notes={[{ id: 'n1', metadata: { Cover: { src: 'https://example.test/cover.png' } } }]}
                searchTerm="" />);
        });
        const cover = container.querySelector<HTMLDivElement>('[style*="background-image"]');
        expect(cover?.style.backgroundImage).toContain('https://example.test/cover.png');
        expect(cover?.classList.contains('bg-cover')).toBe(true);
        expect(container.querySelector('.h-16')).not.toBeNull();
    });

    it('omits empty covers without suppressing the metadata or real covers of other cards', () => {
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'cover', visibleProperties: ['Status'] }}
                notes={[
                    { id: 'plain', title: 'No picture', metadata: { Status: 'In progress' } },
                    { id: 'photo', title: 'Landscape', metadata: { cover: 'https://example.test/cover.png' } },
                ]}
                schema={{ Status: 'status' }}
                searchTerm="" />);
        });
        const plain = container.querySelector<HTMLElement>('[data-pane-focus-return="plain"]');
        expect(plain?.textContent).toContain('In progress');
        expect(plain?.style.minHeight).toBe('');
        expect(plain?.querySelector('[style*="background-image"]')).toBeNull();
        expect(container.querySelector('[data-pane-focus-return="photo"] [style*="background-image"]')).not.toBeNull();
    });

    it('starts groups collapsed and mounts cards on expansion without layout measurements', () => {
        act(() => {
            root.render(<VaultGallery activeView={{ groupBy: 'Status', galleryPreview: 'none' }}
                notes={[{ id: 'n1', title: 42, metadata: { Status: 'Doing' } }]}
                searchTerm="" />);
        });
        expect(container.textContent).toBe('Doing1');
        expect(container.querySelector('input[type="checkbox"]')).toBeNull();
        const header = container.querySelector<HTMLButtonElement>('button[title="Expand"]');
        if (!header) throw new Error('Group header not rendered');
        act(() => { header.click(); });
        expect(container.textContent).toContain('42');
        expect(container.querySelector('input[type="checkbox"]')).not.toBeNull();
    });

    it('restores expanded and deliberately folded groups after visiting a PDF tab', () => {
        const gallery = <VaultGallery viewStateScope="resource-1:block-1"
            activeView={{ id: 'notes', groupBy: 'Status', galleryPreview: 'none' }}
            notes={[
                { id: 'n1', title: 'Reading note', metadata: { Status: 'Reading' } },
                { id: 'n2', title: 'Index note', metadata: { Status: 'Index' } },
            ]} searchTerm="" />;
        act(() => { root.render(gallery); });
        const headers = () => Array.from(container.querySelectorAll<HTMLButtonElement>('button[aria-expanded]'));
        act(() => { headers().forEach(header => { header.click(); }); });
        act(() => { headers()[0]?.click(); });
        const expected = headers().map(header => header.getAttribute('aria-expanded'));
        expect(expected).toEqual(['false', 'true']);
        act(() => { root.render(<div>PDF tab</div>); });
        act(() => { root.render(gallery); });
        expect(headers().map(header => header.getAttribute('aria-expanded'))).toEqual(expected);
        expect(container.querySelectorAll('input[type="checkbox"]')).toHaveLength(1);
    });

    it('keeps expansion separate for resources, embedded blocks, views and grouping fields', () => {
        const render = (scope: string, id = 'notes', groupBy = 'Status') => {
            act(() => { root.render(<VaultGallery viewStateScope={scope}
                activeView={{ id, groupBy, galleryPreview: 'none' }}
                notes={[{ id: 'n1', title: 'Note', metadata: { Status: 'Reading', Kind: 'Reading' } }]}
                searchTerm="" />); });
        };
        const header = () => container.querySelector<HTMLButtonElement>('button[aria-expanded]');
        render('resource-1:block-1');
        act(() => { header()?.click(); });
        expect(header()?.getAttribute('aria-expanded')).toBe('true');
        for (const [scope, id, groupBy] of [
            ['resource-2:block-1', 'notes', 'Status'],
            ['resource-1:block-2', 'notes', 'Status'],
            ['resource-1:block-1', 'other-view', 'Status'],
            ['resource-1:block-1', 'notes', 'Kind'],
        ] as const) {
            render(scope, id, groupBy);
            expect(header()?.getAttribute('aria-expanded')).toBe('false');
        }
        render('resource-1:block-1');
        expect(header()?.getAttribute('aria-expanded')).toBe('true');
    });

    it('passes valid templates unchanged and clears selection after applying one', () => {
        const template = { id: 'template', title: null, extension: new Map() };
        const templates = [template];
        const onApplyTemplate = vi.fn();
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'none' }}
                notes={[{ id: 'n1', metadata: null }]} templates={templates}
                onApplyTemplate={onApplyTemplate} searchTerm="" />);
        });
        const checkbox = container.querySelector<HTMLInputElement>('input[type="checkbox"]');
        if (!checkbox) throw new Error('Checkbox not rendered');
        act(() => { checkbox.click(); });
        const bulk = mocks.bulkActions.mock.calls.at(-1)?.[0];
        expect(bulk?.templates).toBe(templates);
        expect(bulk?.templates?.[0]).toBe(template);
        act(() => { bulk?.onApplyTemplate?.('template'); });
        expect(onApplyTemplate).toHaveBeenCalledWith(new Set(['n1']), 'template');
        expect(checkbox.checked).toBe(false);
    });

    it.each([false, true])('enters a group with Space and exits with Escape (already expanded: %s)', (expanded) => {
        vi.useFakeTimers({ toFake: ['requestAnimationFrame', 'cancelAnimationFrame'] });
        const onFocusShell = vi.fn();
        act(() => {
            root.render(<VaultGallery activeView={{ groupBy: 'Status', galleryPreview: 'none' }}
                notes={[
                    { id: 'index', title: 'Index', metadata: { Status: 'Index notes' } },
                    { id: 'reading-1', title: 'First reading', metadata: { Status: 'Reading notes' } },
                    { id: 'reading-2', title: 'Second reading', metadata: { Status: 'Reading notes' } },
                ]} onFocusShell={onFocusShell} searchTerm="" />);
        });
        const headers = container.querySelectorAll<HTMLButtonElement>('button[aria-expanded]');
        const indexHeader = headers[0];
        const readingHeader = headers[1];
        if (!indexHeader || !readingHeader) throw new Error('Group headers missing');
        const scrollIntoView = vi.fn();
        Object.defineProperty(HTMLElement.prototype, 'scrollIntoView', { configurable: true, value: scrollIntoView });
        act(() => {
            indexHeader.click();
            readingHeader.click();
            if (!expanded) readingHeader.click();
        });
        expect(document.activeElement).toBe(readingHeader);
        const press = (element: Element, key: string) => {
            const event = new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true });
            act(() => { element.dispatchEvent(event); });
            act(() => { vi.advanceTimersToNextFrame(); });
            expect(event.defaultPrevented).toBe(true);
        };
        press(readingHeader, ' ');
        expect(readingHeader.getAttribute('aria-expanded')).toBe('true');
        expect(document.activeElement?.textContent).toContain('First reading');
        const firstCard = document.activeElement;
        if (!firstCard) throw new Error('First card not focused');
        press(firstCard, ' ');
        expect(mocks.openKeyboardPreview).toHaveBeenCalledWith('reading-1', firstCard.getBoundingClientRect());
        press(firstCard, 'ArrowRight');
        expect(document.activeElement?.textContent).toContain('Second reading');
        const secondCard = document.activeElement;
        if (!secondCard) throw new Error('Second card not focused');
        press(secondCard, 'Escape');
        expect(onFocusShell).toHaveBeenCalledOnce();
        expect(readingHeader.getAttribute('aria-expanded')).toBe('true');
        expect(indexHeader.getAttribute('aria-expanded')).toBe('true');
        press(readingHeader, 'ArrowLeft');
        expect(readingHeader.getAttribute('aria-expanded')).toBe('false');
    });

    it('renders full-width cards in a single column with page scrolling for their content', () => {
        act(() => {
            root.render(<VaultGallery activeView={{ cardSize: 'full', galleryPreview: 'content' }}
                notes={[{ id: 'one', title: 'First note' }, { id: 'two', title: 'Second note' }]}
                searchTerm="" />);
        });
        const cards = [...container.querySelectorAll<HTMLDivElement>('div[tabindex="-1"]')];
        expect(cards).toHaveLength(2);
        expect(cards[0]?.parentElement?.classList.contains('grid-cols-1')).toBe(true);
        expect(cards[0]?.parentElement?.className).not.toMatch(/(?:sm|lg|xl|2xl):grid-cols/);
        expect(cards.every(card => card.classList.contains('h-auto') && !card.className.includes('min-h-'))).toBe(true);
        expect(mocks.contentPreview.mock.calls.map(([props]) => props.scrollMode)).toEqual(['page', 'page']);
    });

    it('forwards optional callbacks and deletes scalar or absent titles without changing the notes', () => {
        const onDeletePage = vi.fn<(id: string, title?: GalleryNote['title']) => void>();
        const onFocusShell = vi.fn();
        const onOpenParallel = vi.fn();
        const notes = [{ id: 'n1', title: 4n, metadata: null }, { id: 'n2' }];
        act(() => {
            root.render(<VaultGallery activeView={{ galleryPreview: 'content', sorts: [] }} notes={notes}
                onDeletePage={onDeletePage} onFocusShell={onFocusShell}
                onOpenParallel={onOpenParallel} searchTerm="" />);
        });
        act(() => {
            mocks.contentPreview.mock.calls[0]?.[0].onOpenParallel?.('parallel');
            container.querySelector('div[tabindex="-1"]')?.dispatchEvent(
                new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }),
            );
            container.querySelectorAll<HTMLInputElement>('input[type="checkbox"]').forEach(input => { input.click(); });
        });
        const deleteButton = container.querySelector<HTMLButtonElement>('button');
        if (!deleteButton) throw new Error('Bulk delete not rendered');
        act(() => { deleteButton.click(); });
        expect(onDeletePage.mock.calls).toEqual([['n1', 4n], ['n2', undefined]]);
        expect(onFocusShell).toHaveBeenCalledOnce();
        expect(onOpenParallel).toHaveBeenCalledWith('parallel');
        expect(notes[0]?.title).toBe(4n);
        expect([...container.querySelectorAll('button')].some(button => button.textContent === 'Delete selection')).toBe(false);
    });
});
