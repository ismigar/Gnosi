import { Extension } from '@tiptap/core';
import { Plugin, PluginKey, TextSelection, type Transaction } from '@tiptap/pm/state';
import { Decoration, DecorationSet, type EditorView } from '@tiptap/pm/view';
import type { Node as ProseMirrorNode } from '@tiptap/pm/model';
import {
    defineStorageKey,
    jsonStorageCodec,
    readStorage,
    writeStorage,
} from '../../../../../shared/platform/browser-storage';

export const COLLAPSIBLE_LIST_TYPES = new Set([
    'bulletListItem',
    'numberedListItem',
    'checkListItem',
]);

export const COLLAPSIBLE_LIST_PLUGIN_KEY = new PluginKey<CollapsibleListPluginState>(
    'gnosi-collapsible-list-items',
);

const LIST_EXPAND_STORAGE_PREFIX = 'gnosi.vault.list-expand.';

export interface CollapsibleListLabels {
    readonly expand: string;
    readonly collapse: string;
}

export interface CollapsibleListPluginState {
    readonly expandedIds: ReadonlySet<string>;
    readonly labels: CollapsibleListLabels;
}

type CollapsibleListMeta =
    | { readonly type: 'toggle'; readonly id: string }
    | { readonly type: 'hydrate'; readonly expandedIds: ReadonlySet<string> }
    | { readonly type: 'labels'; readonly labels: CollapsibleListLabels };

interface StorageLike {
    getItem(key: string): string | null;
    setItem(key: string, value: string): void;
}

interface CollapsibleListEntry {
    readonly id: string;
    readonly key: string;
}

const DEFAULT_LABELS: CollapsibleListLabels = {
    expand: 'Expand sub-items',
    collapse: 'Collapse sub-items',
};

function isUnknownArray(value: unknown): value is readonly unknown[] {
    return Array.isArray(value);
}

function isUnknownRecord(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null;
}

function contentSignature(content: unknown): string {
    if (typeof content === 'string') return content.trim();
    if (!isUnknownArray(content)) return '';
    return content
        .map((item) => {
            if (typeof item === 'string') return item;
            if (!isUnknownRecord(item)) return '';
            if (item.type === 'text' && typeof item.text === 'string') return item.text;
            const props = item.props;
            if (!isUnknownRecord(props)) return '';
            if (typeof props.title === 'string') return props.title;
            if (typeof props.content === 'string') return props.content;
            return '';
        })
        .join('')
        .trim();
}

export function collectCollapsibleListEntries(
    blocks: unknown,
    parentPath = '',
): CollapsibleListEntry[] {
    if (!isUnknownArray(blocks)) return [];
    return blocks.flatMap((block, index) => {
        if (!isUnknownRecord(block)) return [];
        const path = parentPath ? `${parentPath}.${String(index)}` : String(index);
        const children = isUnknownArray(block.children) ? block.children : [];
        const id = typeof block.id === 'string' ? block.id : '';
        const type = typeof block.type === 'string' ? block.type : '';
        const entry: CollapsibleListEntry[] =
            id && COLLAPSIBLE_LIST_TYPES.has(type) && children.length > 0
                ? [{ id, key: `${path}:${contentSignature(block.content)}` }]
                : [];
        return [...entry, ...collectCollapsibleListEntries(children, path)];
    });
}

function isStringArray(value: unknown): value is string[] {
    return Array.isArray(value) && value.every((item) => typeof item === 'string');
}

function listExpandStorageKey(pageId: string) {
    return defineStorageKey(
        `${LIST_EXPAND_STORAGE_PREFIX}${pageId}`,
        jsonStorageCodec(isStringArray),
    );
}

export function readExpandedListIds(
    pageId: string | null | undefined,
    blocks: unknown,
    storage?: StorageLike | null,
): Set<string> {
    if (!pageId || storage === null) return new Set();
    const savedKeys = readStorage(listExpandStorageKey(pageId), storage);
    if (!savedKeys || savedKeys.length === 0) return new Set();
    const keySet = new Set(savedKeys);
    const ids = new Set<string>();
    for (const entry of collectCollapsibleListEntries(blocks)) {
        if (keySet.has(entry.key)) ids.add(entry.id);
    }
    return ids;
}

export function saveExpandedListIds(
    pageId: string | null | undefined,
    blocks: unknown,
    expandedIds: ReadonlySet<string>,
    storage?: StorageLike | null,
): void {
    if (!pageId || storage === null) return;
    const keys: string[] = [];
    for (const entry of collectCollapsibleListEntries(blocks)) {
        if (expandedIds.has(entry.id)) keys.push(entry.key);
    }
    writeStorage(listExpandStorageKey(pageId), keys, storage);
}

export function isCollapsibleListContainer(node: ProseMirrorNode): boolean {
    if (node.type.name !== 'blockContainer' || node.childCount < 2) return false;
    const content = node.firstChild;
    const group = node.child(1);
    if (!content) return false;
    return (
        COLLAPSIBLE_LIST_TYPES.has(content.type.name) &&
        group.type.name === 'blockGroup' &&
        group.childCount > 0
    );
}

function collectActiveCollapsibleIds(doc: ProseMirrorNode): Set<string> {
    const active = new Set<string>();
    doc.descendants((node) => {
        if (isCollapsibleListContainer(node) && typeof node.attrs.id === 'string' && node.attrs.id) {
            active.add(node.attrs.id);
        }
        return true;
    });
    return active;
}

function collectSelectionAncestorListIds(doc: ProseMirrorNode, pos: number): string[] {
    const ids: string[] = [];
    doc.descendants((node, nodePos) => {
        if (!isCollapsibleListContainer(node)) return true;
        const firstChild = node.firstChild;
        if (!firstChild) return true;
        const groupStart = nodePos + 1 + firstChild.nodeSize;
        const groupEnd = nodePos + node.nodeSize - 1;
        if (pos >= groupStart && pos <= groupEnd && typeof node.attrs.id === 'string' && node.attrs.id) {
            ids.push(node.attrs.id);
        }
        return true;
    });
    return ids;
}

function findBlockContainerRange(
    doc: ProseMirrorNode,
    blockId: string,
): { pos: number; node: ProseMirrorNode } | null {
    let found: { pos: number; node: ProseMirrorNode } | null = null;
    doc.descendants((node, pos) => {
        if (found) return false;
        if (node.type.name === 'blockContainer' && node.attrs.id === blockId) {
            found = { pos, node };
            return false;
        }
        return true;
    });
    return found;
}

function createChevronSvg(): SVGSVGElement {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2.25');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    svg.setAttribute('aria-hidden', 'true');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', 'm6 9 6 6 6-6');
    svg.appendChild(path);
    return svg;
}

function createToggleButton(
    blockId: string,
    collapsed: boolean,
    labels: CollapsibleListLabels,
    view: EditorView,
): HTMLButtonElement {
    const button = document.createElement('button');
    const label = collapsed ? labels.expand : labels.collapse;
    button.type = 'button';
    button.className = 'gnosi-list-toggle-button';
    button.tabIndex = 0;
    button.contentEditable = 'false';
    button.setAttribute('data-gnosi-list-toggle-id', blockId);
    button.setAttribute('aria-expanded', String(!collapsed));
    button.setAttribute('aria-label', label);
    button.setAttribute('aria-keyshortcuts', 'Alt+Enter');
    button.title = `${label} (Alt/⌥+Enter)`;
    button.appendChild(createChevronSvg());

    button.addEventListener('mousedown', (event) => {
        // Prevent ProseMirror from relocating the text caret into the list item.
        event.preventDefault();
        event.stopPropagation();
    });
    button.addEventListener('click', (event) => {
        event.preventDefault();
        event.stopPropagation();
        toggleCollapsibleListItem(view, blockId);
    });
    button.addEventListener('keydown', (event) => {
        if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
        if (event.key !== 'Enter' && event.key !== ' ') return;
        event.preventDefault();
        event.stopPropagation();
        toggleCollapsibleListItem(view, blockId);
    });
    return button;
}

function buildDecorations(
    doc: ProseMirrorNode,
    state: CollapsibleListPluginState,
): DecorationSet {
    const decorations: Decoration[] = [];
    doc.descendants((node, pos) => {
        if (!isCollapsibleListContainer(node)) return true;
        const blockId = typeof node.attrs.id === 'string' ? node.attrs.id : '';
        if (!blockId) return true;
        const collapsed = !state.expandedIds.has(blockId);
        decorations.push(
            Decoration.node(pos, pos + node.nodeSize, {
                'data-gnosi-list-collapsible': 'true',
                'data-gnosi-list-collapsed': collapsed ? 'true' : 'false',
            }),
        );
        decorations.push(
            Decoration.widget(
                pos + 1,
                (view) => createToggleButton(blockId, collapsed, state.labels, view),
                {
                    side: -1,
                    ignoreSelection: true,
                    key: `${blockId}:${collapsed ? '1' : '0'}:${state.labels.expand}:${state.labels.collapse}`,
                    stopEvent: () => true,
                },
            ),
        );
        return true;
    });
    return DecorationSet.create(doc, decorations);
}

function nextPluginState(
    tr: Transaction,
    prev: CollapsibleListPluginState,
): CollapsibleListPluginState {
    const meta = tr.getMeta(COLLAPSIBLE_LIST_PLUGIN_KEY) as CollapsibleListMeta | undefined;
    let expandedIds = prev.expandedIds;
    let labels = prev.labels;

    if (meta?.type === 'toggle') {
        const next = new Set(expandedIds);
        if (next.has(meta.id)) next.delete(meta.id);
        else next.add(meta.id);
        expandedIds = next;
    } else if (meta?.type === 'hydrate') {
        expandedIds = new Set(meta.expandedIds);
    } else if (meta?.type === 'labels') {
        if (meta.labels.expand !== labels.expand || meta.labels.collapse !== labels.collapse) {
            labels = meta.labels;
        }
    }

    if (tr.docChanged) {
        let nextSet: Set<string> | null = null;
        if (expandedIds.size > 0) {
            const active = collectActiveCollapsibleIds(tr.doc);
            for (const id of expandedIds) {
                if (!active.has(id)) {
                    nextSet ??= new Set(expandedIds);
                    nextSet.delete(id);
                }
            }
        }
        // Keep ancestors expanded when the user actively edits or indents inside sub-items.
        const activeAncestors = collectSelectionAncestorListIds(tr.doc, tr.selection.from);
        for (const ancestorId of activeAncestors) {
            const current = nextSet ?? expandedIds;
            if (!current.has(ancestorId)) {
                nextSet ??= new Set(expandedIds);
                nextSet.add(ancestorId);
            }
        }
        if (nextSet) expandedIds = nextSet;
    }

    if (expandedIds === prev.expandedIds && labels === prev.labels) return prev;
    return { expandedIds, labels };
}

export function getExpandedListIds(view: EditorView | undefined): ReadonlySet<string> {
    if (!view) return new Set();
    return COLLAPSIBLE_LIST_PLUGIN_KEY.getState(view.state)?.expandedIds ?? new Set();
}

export function toggleCollapsibleListItem(view: EditorView | undefined, blockId: string): boolean {
    if (!view || !blockId) return false;
    const state = COLLAPSIBLE_LIST_PLUGIN_KEY.getState(view.state);
    if (!state) return false;
    const willCollapse = state.expandedIds.has(blockId);
    const tr = view.state.tr
        .setMeta(COLLAPSIBLE_LIST_PLUGIN_KEY, { type: 'toggle', id: blockId } satisfies CollapsibleListMeta)
        .setMeta('addToHistory', false);

    // If the selection is inside the collapsing children, move it back to the parent item
    // so the user cannot accidentally type into hidden sub-items.
    if (willCollapse) {
        const range = findBlockContainerRange(view.state.doc, blockId);
        if (range && range.node.firstChild) {
            const groupStart = range.pos + 1 + range.node.firstChild.nodeSize;
            const groupEnd = range.pos + range.node.nodeSize - 1;
            const { from, to } = view.state.selection;
            if ((from >= groupStart && from <= groupEnd) || (to >= groupStart && to <= groupEnd)) {
                const parentEnd = Math.max(range.pos + 2, groupStart - 1);
                tr.setSelection(TextSelection.near(tr.doc.resolve(parentEnd), -1));
            }
        }
    }

    view.dispatch(tr);
    return true;
}

export function hydrateCollapsibleListState(
    view: EditorView | undefined,
    expandedIds: ReadonlySet<string>,
): void {
    if (!view) return;
    if (!COLLAPSIBLE_LIST_PLUGIN_KEY.getState(view.state)) return;
    const tr = view.state.tr
        .setMeta(COLLAPSIBLE_LIST_PLUGIN_KEY, { type: 'hydrate', expandedIds } satisfies CollapsibleListMeta)
        .setMeta('addToHistory', false);
    view.dispatch(tr);
}

export function updateCollapsibleListLabels(
    view: EditorView | undefined,
    labels: CollapsibleListLabels,
): void {
    if (!view) return;
    const current = COLLAPSIBLE_LIST_PLUGIN_KEY.getState(view.state);
    if (!current) return;
    if (current.labels.expand === labels.expand && current.labels.collapse === labels.collapse) return;
    const tr = view.state.tr
        .setMeta(COLLAPSIBLE_LIST_PLUGIN_KEY, { type: 'labels', labels } satisfies CollapsibleListMeta)
        .setMeta('addToHistory', false);
    view.dispatch(tr);
}

export function createCollapsibleListExtension(initialLabels: CollapsibleListLabels = DEFAULT_LABELS) {
    return Extension.create({
        name: 'gnosiCollapsibleListItems',
        addProseMirrorPlugins() {
            return [
                new Plugin<CollapsibleListPluginState>({
                    key: COLLAPSIBLE_LIST_PLUGIN_KEY,
                    state: {
                        init: () => ({
                            expandedIds: new Set<string>(),
                            labels: initialLabels,
                        }),
                        apply: (tr, prev) => nextPluginState(tr, prev),
                    },
                    props: {
                        decorations(editorState) {
                            const pluginState = COLLAPSIBLE_LIST_PLUGIN_KEY.getState(editorState);
                            if (!pluginState) return null;
                            return buildDecorations(editorState.doc, pluginState);
                        },
                    },
                }),
            ];
        },
    });
}
