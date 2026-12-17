import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { BrainInbox } from './BrainInbox';


const mocks = vi.hoisted(() => ({
    dismiss: vi.fn(),
    fetch: vi.fn(),
}));
const reactTestGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
};


vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        i18n: { resolvedLanguage: 'ca', language: 'ca' },
        t: (key: string, options?: { readonly defaultValue?: string }) => options?.defaultValue ?? key,
    }),
}));

vi.mock('../../../shared/api/brain', () => ({
    dismissBrainSuggestion: mocks.dismiss,
    fetchBrainSuggestions: mocks.fetch,
}));

vi.mock('../../../shared/editor/WikilinkInline', () => ({
    WikilinkInline: ({ title }: { readonly title: string }) => <span>{title}</span>,
}));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({ useModalKeyboard: vi.fn() }));


describe('BrainInbox', () => {
    let container: HTMLDivElement;
    let root: Root;

    beforeEach(() => {
        reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
        mocks.fetch.mockResolvedValue({
            suggestions: [{
                evidence: ['Shared topic'],
                id: 'suggestion-1',
                kind: 'connection',
                member_ids: ['page-1'],
                member_titles: ['Research note'],
                title: 'Possible connection',
                why: 'Related evidence',
            }],
        });
        mocks.dismiss.mockResolvedValue({ id: 'suggestion-1' });
        container = document.createElement('div');
        document.body.append(container);
        root = createRoot(container);
    });

    afterEach(() => {
        act(() => { root.unmount(); });
        container.remove();
        vi.clearAllMocks();
        delete reactTestGlobal.IS_REACT_ACT_ENVIRONMENT;
    });

    it('updates both counts and the open list when switching views, including an empty view', async () => {
        mocks.fetch.mockResolvedValue({ suggestions: [
            { id: 'a', member_ids: ['other', 'first'], title: 'Linked pair' },
            { id: 'b', member_ids: ['second'], title: 'Separate note' },
            { id: 'c', member_ids: null, title: 'No members' },
        ] });
        const show = async (noteIds: string[]) => {
            await act(async () => { root.render(<BrainInbox open noteIds={noteIds} />); await Promise.resolve(); });
        };
        await show(['first']);
        expect(container.textContent).toBe('Connections1');
        const dialog = () => document.querySelector('[role="dialog"]')?.textContent;
        expect(dialog()).toContain('(1)');
        expect(dialog()).toContain('Linked pair');
        expect(dialog()).not.toContain('Separate note');
        await show([]);
        expect(container.textContent).toBe('Connections');
        expect(dialog()).toContain('No pending connections');
        expect(dialog()).not.toContain('Linked pair');
        await show(['second']);
        expect(dialog()).toContain('Separate note');
        expect(dialog()).not.toContain('Linked pair');
        expect(mocks.dismiss).not.toHaveBeenCalled();
    });

    it('loads, inspects and dismisses a read-only suggestion', async () => {
        const onAccepted = vi.fn();
        await act(async () => {
            root.render(<BrainInbox noteIds={["page-1"]} onAccepted={onAccepted} />);
            await Promise.resolve();
        });
        const open = Array.from(container.querySelectorAll('button'))
            .find((button) => button.textContent.includes('Connections'));
        if (!open) throw new Error('Brain inbox action not rendered');
        await act(async () => {
            open.click();
            await Promise.resolve();
        });
        expect(document.body.textContent).toContain('Possible connection');
        expect(document.body.textContent).toContain('Research note');

        const dismiss = Array.from(document.querySelectorAll('button'))
            .find((button) => button.textContent.includes('Dismiss'));
        if (!dismiss) throw new Error('Dismiss action not rendered');
        await act(async () => {
            dismiss.click();
            await Promise.resolve();
        });
        expect(mocks.dismiss).toHaveBeenCalledWith('suggestion-1');
        expect(onAccepted).toHaveBeenCalledOnce();
    });
});
