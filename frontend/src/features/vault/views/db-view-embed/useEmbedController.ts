import { orderedPinnedViews } from '../../../../shared/record-views/pinnedViewOrder';
import { useCallback, useContext, useEffect, useMemo, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { VaultEditorContext } from '../../../../shared/editor/VaultEditorContext';
import { decodeContext } from './decode';
import { subscribeAppEvent } from '../../../../shared/platform/app-events';
import { subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { usePaneVisibility } from '../../../../shared/ui/PaneVisibility';
import { useEmbedState } from './useEmbedState';
import { useEmbedPreferences } from './useEmbedPreferences';
import { useEmbedLoad } from './useEmbedLoad';
import { useEmbedDerived } from './useEmbedDerived';
import { useEmbedRecordActions } from './useEmbedRecordActions';
import { useEmbedTabActions } from './useEmbedTabActions';
import { createBodyAdapters } from './body-adapters';
import type { DbViewEmbedProps } from './types';
export function useEmbedController({ block }: DbViewEmbedProps) {
    const visible = usePaneVisibility();
    const { t } = useTranslation();
    const sourceContext = useContext(VaultEditorContext);
    const ctx = useMemo(() => decodeContext(sourceContext), [sourceContext]);
    const identity = { block, ctx, t, pageId: ctx.pageId, viewId: (block?.props?.view_id || '').trim(), headingProp: block?.props?.heading || '', headingLevelProp: Number(block?.props?.heading_level) || 0 };
    const state = useEmbedState(identity);
    const preferences = useEmbedPreferences({ ...identity, ...state });
    const inputs = { ...identity, ...state, ...preferences };
    const { publishRegistry, beginRegistryRead, isRegistryScopeCurrent } = useEmbedLoad(inputs);
    const derived = useEmbedDerived(inputs);
    const { setReloadKey, setRawRecords, setTableRecords } = state;
    const reload = useCallback(() => {
        setReloadKey(k => k + 1);
    }, [setReloadKey]);
    const removeDeletedRows = useCallback((ids: readonly string[]) => {
        const deleted = new Set(ids.filter(Boolean));
        if (deleted.size === 0) return;
        setRawRecords(prev => prev.some(row => deleted.has(row.id)) ? prev.filter(row => !deleted.has(row.id)) : prev);
        setTableRecords(prev => prev.some(row => deleted.has(row.id)) ? prev.filter(row => !deleted.has(row.id)) : prev);
    }, [setRawRecords, setTableRecords]);
    const wasVisibleRef = useRef(visible);
    useEffect(() => {
        const becameVisible = visible && !wasVisibleRef.current;
        wasVisibleRef.current = visible;
        if (becameVisible) reload();
    }, [visible, reload]);
    useEffect(() => {
        const stopSaved = subscribeAppEvent('gnosi:invalidatePreview', ({ pageId }) => {
            if (pageId !== identity.pageId) reload();
        });
        const stopPageDeleted = subscribeAppEvent('gnosi:page-deleted', ({ pageId }) => {
            if (!pageId || pageId === identity.pageId) return;
            removeDeletedRows([pageId]);
            reload();
        });
        const stopRecordsDeleted = subscribeAppEvent('gnosi:records-deleted', ({ ids }) => {
            if (!ids.length) return;
            removeDeletedRows(ids);
            reload();
        });
        const stopPublished = visible ? subscribeAppEvent('resource-annotations-updated', reload) : undefined;
        const stopFocus = visible ? subscribeWindowEvent('focus', reload) : undefined;
        return () => { stopSaved(); stopPageDeleted(); stopRecordsDeleted(); stopPublished?.(); stopFocus?.(); };
    }, [identity.pageId, reload, removeDeletedRows, visible]);
    const actions = useEmbedRecordActions({ ...inputs, ...derived, reload });
    const tabs = useEmbedTabActions({ ...inputs, ...derived, publishRegistry, beginRegistryRead, isRegistryScopeCurrent });
    const model = { ...inputs, ...derived, ...actions, ...tabs, reload };
    const adapters = createBodyAdapters(model);
    const visibleTabs = orderedPinnedViews(state.tableViews, identity.viewId, state.pinnedViewIds);
    return { ...model, ...adapters, visibleTabs };
}
export type EmbedModel = ReturnType<typeof useEmbedController>;
