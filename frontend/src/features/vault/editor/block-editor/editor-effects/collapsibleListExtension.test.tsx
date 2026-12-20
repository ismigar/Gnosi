import { act, useRef } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { BlockNoteEditor } from '@blocknote/core';
import { mountTestComponent } from '../../../../../../tests/mount-react';
import {
    createCollapsibleListExtension,
    getExpandedListIds,
    hydrateCollapsibleListState,
    readExpandedListIds,
    saveExpandedListIds,
    toggleCollapsibleListItem,
} from './collapsibleListExtension';
import { useCollapsibleListItems } from './useCollapsibleListItems';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string) => fallback ?? key,
    }),
}));

const cleanups: (() => void)[] = [];
afterEach(() => {
    cleanups.splice(0).forEach((cleanup) => { cleanup(); });
});

function createEditorWithLists() {
    const extension = createCollapsibleListExtension({
        expand: 'Expand sub-items',
        collapse: 'Collapse sub-items',
    });
    const editor = BlockNoteEditor.create({
        initialContent: [
            {
                id: 'parent-num',
                type: 'numberedListItem',
                content: 'Parent numbered item',
                children: [
                    {
                        id: 'child-bullet',
                        type: 'bulletListItem',
                        content: 'Child bullet item',
                        children: [
                            {
                                id: 'grandchild-bullet',
                                type: 'bulletListItem',
                                content: 'Grandchild bullet item',
                            },
                        ],
                    },
                ],
            },
            {
                id: 'flat-num',
                type: 'numberedListItem',
                content: 'Flat numbered item',
            },
            {
                id: 'parent-check',
                type: 'checkListItem',
                content: 'Parent checklist item',
                children: [
                    {
                        id: 'child-check',
                        type: 'checkListItem',
                        content: 'Child checklist item',
                    },
                ],
            },
            {
                id: 'plain-paragraph',
                type: 'paragraph',
                content: 'Paragraph with child',
                children: [
                    {
                        id: 'paragraph-child',
                        type: 'paragraph',
                        content: 'Nested paragraph',
                    },
                ],
            },
        ],
        _tiptapOptions: {
            extensions: [extension],
        },
    });
    const host = document.createElement('div');
    document.body.appendChild(host);
    editor.mount(host);
    cleanups.push(() => {
        editor._tiptapEditor.destroy();
        host.remove();
    });
    return { editor, host };
}

describe('collapsibleListExtension', () => {
    it('starts list items with nested children collapsed by default and toggles without mutating the document', () => {
        const { editor, host } = createEditorWithLists();
        const docBefore = JSON.stringify(editor.document);

        const parentNum = host.querySelector<HTMLElement>('.bn-block-outer[data-id="parent-num"]');
        const childBullet = host.querySelector<HTMLElement>('.bn-block-outer[data-id="child-bullet"]');
        const flatNum = host.querySelector<HTMLElement>('.bn-block-outer[data-id="flat-num"]');
        const parentCheck = host.querySelector<HTMLElement>('.bn-block-outer[data-id="parent-check"]');
        const plainParagraph = host.querySelector<HTMLElement>('.bn-block-outer[data-id="plain-paragraph"]');

        expect(parentNum?.getAttribute('data-gnosi-list-collapsible')).toBe('true');
        expect(parentNum?.getAttribute('data-gnosi-list-collapsed')).toBe('true');
        expect(childBullet?.getAttribute('data-gnosi-list-collapsible')).toBe('true');
        expect(childBullet?.getAttribute('data-gnosi-list-collapsed')).toBe('true');
        expect(parentCheck?.getAttribute('data-gnosi-list-collapsible')).toBe('true');
        expect(parentCheck?.getAttribute('data-gnosi-list-collapsed')).toBe('true');
        expect(flatNum?.getAttribute('data-gnosi-list-collapsible')).toBeNull();
        expect(plainParagraph?.getAttribute('data-gnosi-list-collapsible')).toBeNull();

        const button = host.querySelector<HTMLButtonElement>('button[data-gnosi-list-toggle-id="parent-num"]');
        expect(button).not.toBeNull();
        expect(button?.getAttribute('aria-expanded')).toBe('false');
        expect(button?.getAttribute('aria-label')).toBe('Expand sub-items');

        act(() => { button?.click(); });

        expect(parentNum?.getAttribute('data-gnosi-list-collapsed')).toBe('false');
        const expandedButton = host.querySelector<HTMLButtonElement>('button[data-gnosi-list-toggle-id="parent-num"]');
        expect(expandedButton?.getAttribute('aria-expanded')).toBe('true');
        expect(expandedButton?.getAttribute('aria-label')).toBe('Collapse sub-items');
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(true);
        expect(JSON.stringify(editor.document)).toBe(docBefore);

        act(() => { expandedButton?.click(); });
        expect(parentNum?.getAttribute('data-gnosi-list-collapsed')).toBe('true');
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(false);
    });

    it('moves the caret out of collapsing children, prunes removed children, and auto-expands when editing inside children', () => {
        const { editor } = createEditorWithLists();
        act(() => {
            toggleCollapsibleListItem(editor.prosemirrorView, 'parent-num');
        });
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(true);

        editor.setTextCursorPosition('child-bullet', 'end');
        expect(editor.getTextCursorPosition().block.id).toBe('child-bullet');

        act(() => {
            toggleCollapsibleListItem(editor.prosemirrorView, 'parent-num');
        });
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(false);
        expect(editor.getTextCursorPosition().block.id).toBe('parent-num');

        // Indenting flat-num under parent-num while cursor is in flat-num keeps parent-num expanded.
        editor.setTextCursorPosition('flat-num', 'end');
        act(() => {
            editor.nestBlock();
        });
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(true);

        act(() => {
            editor.removeBlocks(['child-bullet', 'flat-num']);
        });
        expect(getExpandedListIds(editor.prosemirrorView).has('parent-num')).toBe(false);
    });

    it('persists and restores expanded list items by path and text signature across fresh block IDs', () => {
        const store = new Map<string, string>();
        const storage = {
            getItem: (key: string) => store.get(key) ?? null,
            setItem: (key: string, value: string) => { store.set(key, value); },
        };

        const originalBlocks = [
            {
                id: 'old-id-1',
                type: 'numberedListItem',
                content: [{ type: 'text', text: 'First idea' }],
                children: [{ id: 'old-child', type: 'bulletListItem', content: 'Sub', children: [] }],
            },
            {
                id: 'old-id-2',
                type: 'bulletListItem',
                content: [{ type: 'text', text: 'Second idea' }],
                children: [{ id: 'old-child-2', type: 'bulletListItem', content: 'Sub 2', children: [] }],
            },
        ];

        saveExpandedListIds('note-1.md', originalBlocks, new Set(['old-id-1']), storage);

        const reloadedBlocks = [
            {
                id: 'new-id-1',
                type: 'numberedListItem',
                content: [{ type: 'text', text: 'First idea' }],
                children: [{ id: 'new-child', type: 'bulletListItem', content: 'Sub', children: [] }],
            },
            {
                id: 'new-id-2',
                type: 'bulletListItem',
                content: [{ type: 'text', text: 'Second idea' }],
                children: [{ id: 'new-child-2', type: 'bulletListItem', content: 'Sub 2', children: [] }],
            },
        ];

        const restored = readExpandedListIds('note-1.md', reloadedBlocks, storage);
        expect(Array.from(restored)).toEqual(['new-id-1']);
    });

    it('toggles the active collapsible list item via Alt+Enter in useCollapsibleListItems', () => {
        const { editor, host } = createEditorWithLists();
        const view = editor.prosemirrorView;
        hydrateCollapsibleListState(view, new Set());

        function Probe() {
            const ref = useRef<HTMLDivElement>(null);
            useCollapsibleListItems({
                editor,
                editorWrapperRef: ref,
                editorReady: true,
                noteFilename: 'test-note.md',
            });
            return (
                <div ref={ref}>
                    <div className="bn-editor" contentEditable suppressContentEditableWarning>
                        <div className="bn-block-outer" data-id="parent-num" data-gnosi-list-collapsible="true">
                            Parent
                        </div>
                    </div>
                </div>
            );
        }

        const mounted = mountTestComponent(<Probe />);
        cleanups.push(mounted.unmount);
        editor.setTextCursorPosition('parent-num', 'start');
        const body = mounted.container.querySelector<HTMLElement>('.bn-editor');
        if (!body) throw new Error('Missing editor host');

        const event = new KeyboardEvent('keydown', {
            key: 'Enter',
            altKey: true,
            bubbles: true,
            cancelable: true,
        });
        act(() => { body.dispatchEvent(event); });

        expect(event.defaultPrevented).toBe(true);
        expect(getExpandedListIds(view).has('parent-num')).toBe(true);
        expect(host.querySelector('.bn-block-outer[data-id="parent-num"]')?.getAttribute('data-gnosi-list-collapsed')).toBe('false');
    });
});
