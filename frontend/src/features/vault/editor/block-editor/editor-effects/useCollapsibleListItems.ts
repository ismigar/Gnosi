import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { eventTargetClosest, subscribeElementEvent } from '../../../../../shared/platform/browser-events';
import {
    getExpandedListIds,
    hydrateCollapsibleListState,
    readExpandedListIds,
    saveExpandedListIds,
    toggleCollapsibleListItem,
    updateCollapsibleListLabels,
} from './collapsibleListExtension';
import { editorView, type EditorEffectBase } from './types';

export function useCollapsibleListItems({
    editor,
    editorWrapperRef,
    editorReady,
    noteFilename,
}: EditorEffectBase & { noteFilename?: string | null }) {
    const { t } = useTranslation();
    const hydratedKeyRef = useRef<string | null>(null);

    const expandLabel = t('editor.expand_list_item', 'Expand sub-items');
    const collapseLabel = t('editor.collapse_list_item', 'Collapse sub-items');

    useEffect(() => {
        if (!editorReady) return;
        updateCollapsibleListLabels(editorView(editor), {
            expand: expandLabel,
            collapse: collapseLabel,
        });
    }, [editor, editorReady, expandLabel, collapseLabel]);

    useEffect(() => {
        if (!editorReady || !noteFilename) return;
        const view = editorView(editor);
        if (!view) return;
        const hydrationKey = `${noteFilename}:${String(editor.document.length)}`;
        if (hydratedKeyRef.current !== noteFilename) {
            hydratedKeyRef.current = noteFilename;
            const restored = readExpandedListIds(noteFilename, editor.document);
            if (restored.size > 0) hydrateCollapsibleListState(view, restored);
        }
        return () => {
            if (hydrationKey && noteFilename) {
                saveExpandedListIds(noteFilename, editor.document, getExpandedListIds(editorView(editor)));
            }
        };
    }, [editor, editorReady, noteFilename]);

    useEffect(() => {
        const wrapper = editorWrapperRef.current;
        if (!wrapper || !editorReady) return;
        let saveTimer: number | null = null;
        const scheduleSave = () => {
            if (!noteFilename) return;
            if (saveTimer !== null) window.clearTimeout(saveTimer);
            saveTimer = window.setTimeout(() => {
                saveExpandedListIds(noteFilename, editor.document, getExpandedListIds(editorView(editor)));
            }, 0);
        };

        const unsubscribeClick = subscribeElementEvent(wrapper, 'click', (event) => {
            if (!eventTargetClosest(event.target, '.gnosi-list-toggle-button')) return;
            scheduleSave();
        }, true);

        const unsubscribeKeydown = subscribeElementEvent(wrapper, 'keydown', (event) => {
            if (event.defaultPrevented || event.isComposing || event.repeat || event.ctrlKey || event.metaKey) return;
            if (!(event.target instanceof Element)) return;
            const target = event.target;
            if (target.closest('input, textarea, select, [role="dialog"], .gnosi-view-embed-container')) return;

            const toggleButton = target.closest<HTMLButtonElement>('.gnosi-list-toggle-button');
            if (toggleButton) {
                if (event.altKey || event.shiftKey || !['Enter', ' '].includes(event.key)) return;
                scheduleSave();
                return;
            }

            if (event.key !== 'Enter' || !event.altKey || event.shiftKey || target.closest('button, a')) return;
            if (!target.closest('[contenteditable="true"]')) return;
            const blockId = editor.getTextCursorPosition().block.id;
            const block = Array.from(wrapper.querySelectorAll<HTMLElement>('.bn-block-outer[data-id]'))
                .find((element) => element.dataset.id === blockId);
            const hasListToggle = block?.getAttribute('data-gnosi-list-collapsible') === 'true';
            if (!hasListToggle) return;
            if (block.closest('.bn-editor') !== target.closest('.bn-editor')) return;

            const view = editorView(editor);
            if (!toggleCollapsibleListItem(view, blockId)) return;
            event.preventDefault();
            event.stopPropagation();
            scheduleSave();
        }, true);

        return () => {
            unsubscribeClick();
            unsubscribeKeydown();
            if (saveTimer !== null) window.clearTimeout(saveTimer);
        };
    }, [editor, editorReady, editorWrapperRef, noteFilename]);
}
