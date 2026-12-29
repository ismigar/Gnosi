import { act, type ReactElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { MetadataLookupModal } from './MetadataLookupModal';


const { lookupMetadata, recognizePdf, translateUrl } = vi.hoisted(() => ({
    lookupMetadata: vi.fn(),
    recognizePdf: vi.fn(),
    translateUrl: vi.fn(),
}));


vi.mock('../../../shared/api/resource-lookup', () => ({
    lookupMetadata,
    recognizePdf,
    translateUrl,
}));


vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));


const { toast } = vi.hoisted(() => ({
    toast: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }),
}));
vi.mock('../../../shared/notifications/toast', () => ({ toast }));


vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        i18n: { language: 'ca' },
        t: (key: string, options?: string | { defaultValue?: string }) => (
            typeof options === 'string'
                ? options
                : options?.defaultValue ?? key
        ),
    }),
}));


interface MountedRoot {
    readonly container: HTMLDivElement;
    readonly root: Root;
}


const mountedRoots: MountedRoot[] = [];


const render = async (element: ReactElement): Promise<HTMLDivElement> => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    const root = createRoot(container);
    mountedRoots.push({ container, root });
    await act(async () => {
        root.render(element);
        await Promise.resolve();
    });
    return document.body.querySelector<HTMLDivElement>('#metadata-lookup-root')
        ?? container;
};


const buttonByText = (container: HTMLElement, text: string): HTMLButtonElement => {
    const button = [...document.body.querySelectorAll('button')]
        .find((item) => item.textContent.includes(text));
    if (!button) throw new Error(`Button not rendered: ${text}`);
    return button;
};


beforeAll(() => {
    const reactTestEnvironment = globalThis as typeof globalThis & {
        IS_REACT_ACT_ENVIRONMENT: boolean;
    };
    reactTestEnvironment.IS_REACT_ACT_ENVIRONMENT = true;
});


afterEach(() => {
    vi.clearAllMocks();
    while (mountedRoots.length > 0) {
        const mounted = mountedRoots.pop();
        if (!mounted) continue;
        act(() => {
            mounted.root.unmount();
        });
        mounted.container.remove();
    }
    document.getElementById('metadata-lookup-root')?.remove();
});


describe('MetadataLookupModal', () => {
    it('looks up a DOI and applies only selected metadata', async () => {
        lookupMetadata.mockResolvedValue({
            error: null,
            identifier: '10.1234/example',
            source: 'crossref',
            suggested: {
                DOI: '10.1234/example',
                'Item Type': 'journalArticle',
                Title: 'Evidence',
            },
        });
        const onApply = vi.fn();
        const container = await render(
            <MetadataLookupModal
                currentMetadata={{ DOI: '10.1234/example', Title: '' }}
                isOpen
                onApply={onApply}
                onClose={vi.fn()}
            />,
        );

        await act(async () => {
            buttonByText(container, 'Search').dispatchEvent(
                new MouseEvent('click', { bubbles: true }),
            );
            await Promise.resolve();
        });

        expect(document.body.textContent).toContain('Evidence');
        expect(document.body.textContent).toContain('Article de revista acadèmica');
        act(() => {
            buttonByText(container, 'Apply selection').dispatchEvent(
                new MouseEvent('click', { bubbles: true }),
            );
        });
        expect(onApply).toHaveBeenCalledWith({
            'Item Type': 'journalArticle',
            Title: 'Evidence',
        });
    });

    it('shows and applies the projected fields from an ISBN lookup', async () => {
        const author = { nom: 'Encarnación', cognom1: 'López', cognom2: '' };
        const isbn = '9788408301073';
        lookupMetadata.mockResolvedValue({
            source: 'bne', identifier: isbn, error: null,
            suggested: { ISBN: isbn, Authors: 'López, Encarnación', 'Autoría': [author], Abstract: 'Description' },
        });
        const onApply = vi.fn();
        const container = await render(<MetadataLookupModal isOpen
            currentMetadata={{ ISBN: isbn }} onApply={onApply}
            projectSuggestion={suggested => ({ ISBN: suggested.ISBN, Autoria: [author], Abstract: suggested.Abstract })}
        />);
        await act(async () => {
            buttonByText(container, 'Search').click();
            await Promise.resolve();
        });
        expect(document.body.textContent).not.toContain('Authors');
        act(() => { buttonByText(container, 'Apply selection').click(); });
        expect(onApply).toHaveBeenCalledWith({ Autoria: [author], Abstract: 'Description' });
    });

    it.each(['enrich', 'create'] as const)('translates ISBN lookup errors in %s mode', async (mode) => {
        lookupMetadata.mockResolvedValue({
            source: null,
            identifier: '9788408301073',
            error: 'isbn_lookup_unavailable',
            suggested: {},
        });
        const onCreate = vi.fn();
        const container = await render(<MetadataLookupModal isOpen mode={mode}
            currentMetadata={{ ISBN: '9788408301073' }} onCreate={onCreate} />);
        await act(async () => {
            buttonByText(container, 'Search').click();
            await Promise.resolve();
        });
        expect(toast.error).toHaveBeenCalledWith('metadata_lookup.isbn_lookup_unavailable');
        expect(onCreate).not.toHaveBeenCalled();
        if (mode === 'enrich') {
            expect(document.body.textContent).toContain('metadata_lookup.isbn_lookup_unavailable');
        }
    });

    it('uses URL translation and creates directly in create mode', async () => {
        translateUrl.mockResolvedValue({
            count: 1,
            error: null,
            identifier: 'https://example.com/evidence',
            source: 'web',
            suggested: { Title: 'Web evidence' },
        });
        const onClose = vi.fn();
        const onCreate = vi.fn();
        const container = await render(
            <MetadataLookupModal
                currentMetadata={{ URL: 'https://example.com/evidence' }}
                isOpen
                mode="create"
                onClose={onClose}
                onCreate={onCreate}
            />,
        );

        await act(async () => {
            buttonByText(container, 'Search').dispatchEvent(
                new MouseEvent('click', { bubbles: true }),
            );
            await Promise.resolve();
        });

        expect(translateUrl).toHaveBeenCalledWith(
            { url: 'https://example.com/evidence' },
            expect.any(AbortSignal),
        );
        expect(onCreate).toHaveBeenCalledWith({ Title: 'Web evidence' });
        expect(onClose).toHaveBeenCalledOnce();
        expect(lookupMetadata).not.toHaveBeenCalled();
    });

    it.each(['pdf', 'epub'])('forwards the resolved ISBN metadata with the original %s', async extension => {
        const isbn = '9780306406157';
        recognizePdf.mockResolvedValue({
            error: null, identifiers: { isbn }, source: 'openlibrary',
            suggested: { Title: 'Uploaded book', 'Item Type': 'book', ISBN: isbn },
        });
        const onCreate = vi.fn();
        await render(<MetadataLookupModal isOpen mode="create" onCreate={onCreate} />);
        const input = document.body.querySelector<HTMLInputElement>('input[type="file"]');
        if (!input) throw new Error('Missing PDF input');
        expect(input.accept.split(',')).toContain(`.${extension}`);
        const file = new File([extension], `report.${extension}`, { type: extension === 'pdf' ? 'application/pdf' : 'application/epub+zip' });
        Object.defineProperty(input, 'files', { value: [file] });
        await act(async () => {
            input.dispatchEvent(new Event('change', { bubbles: true }));
            await Promise.resolve();
        });
        expect(onCreate).toHaveBeenCalledWith({ Title: 'Uploaded book', 'Item Type': 'book', ISBN: isbn }, file);
    });

    it('shows a cover preview and leaves an existing cover unselected', async () => {
        lookupMetadata.mockResolvedValue({
            error: null, identifier: '10.1234/cover', source: 'crossref',
            suggested: { Title: 'Paper', cover: 'https://example.org/proposed.jpg' },
        });
        const onApply = vi.fn();
        const container = await render(<MetadataLookupModal isOpen onApply={onApply}
            currentMetadata={{ DOI: '10.1234/cover', cover: 'https://example.org/chosen.jpg' }} />);
        await act(async () => {
            buttonByText(container, 'Search').click();
            await Promise.resolve();
        });
        expect(document.body.querySelector('img[src="https://example.org/proposed.jpg"]')).not.toBeNull();
        act(() => { buttonByText(container, 'Apply selection').click(); });
        expect(onApply).toHaveBeenCalledWith({ Title: 'Paper' });
    });

    it.each(['edition', 'pdf'])('waits for an edition choice and creates with %s metadata', async (choice) => {
        const fallback = { Title: 'Book from the PDF', 'Item Type': 'document' };
        const first = { Title: 'The blue garden', 'Item Type': 'book', Authors: 'Smith, Ada', Editorial: 'First Press', Any: 1999 };
        const second = { ...first, Editorial: 'Second Press', Any: 2025, ISBN: '9780306406157' };
        recognizePdf.mockResolvedValue({
            error: null,
            identifiers: {},
            source: 'pdf',
            suggested: fallback,
            candidates: [{ id: '/books/OL123M', suggested: first }, { id: '/books/OL456M', suggested: second }],
        });
        const onCreate = vi.fn();
        const onClose = vi.fn();
        const container = await render(<MetadataLookupModal isOpen mode="create" onCreate={onCreate} onClose={onClose} />);
        const input = document.body.querySelector<HTMLInputElement>('input[type="file"]');
        if (!input) throw new Error('Missing PDF input');
        const file = new File(['pdf'], 'book.pdf', { type: 'application/pdf' });
        Object.defineProperty(input, 'files', { value: [file] });

        await act(async () => {
            input.dispatchEvent(new Event('change', { bubbles: true }));
            await Promise.resolve();
        });

        expect(document.activeElement?.textContent).toBe('Choose the edition of your PDF');
        expect(document.body.textContent).toContain('First Press · 1999');
        expect(document.body.textContent).toContain('Second Press · 2025');
        expect(document.body.textContent).not.toContain('Apply selection');
        expect(onCreate).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();

        act(() => { buttonByText(container, choice === 'edition' ? 'Second Press' : 'Use the PDF details').click(); });

        expect(onCreate).toHaveBeenCalledExactlyOnceWith(choice === 'edition' ? second : fallback, file);
        expect(onClose).toHaveBeenCalledOnce();
    });
});
