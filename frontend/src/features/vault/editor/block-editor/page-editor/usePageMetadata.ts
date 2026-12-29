import { isPagePropertyReadOnly, namedPropertyMetadata, pageTitleMetadata } from './propertyModel';
import type { ChangeEvent } from 'react';
import type { PageMetadata, PagePatch, SaveMetadataOptions } from './types';
import { relationInput } from './valueBoundaries';
import { subscribeAppEvent } from '../../../../../shared/platform/app-events';
import { RELATION_VALUE_APPLIED_EVENT } from '../../../properties/relationItemUtils';
import { announceRelationUnlinked } from '../../../properties/relationItemUtils';
import { normalizeRelationValues } from '../../../properties/relationItemUtils';
import { notifyError } from '../../../../../shared/notifications/notifyError';
import { useRequestContext } from '../../../../../shared/hooks/useRequestContext';
import { recordPersonalNoteEdit } from '../../../../../shared/records/personalNoteEdits';
import { patchEditedPage } from '../../patchEditedPage';
import { useCallback, useRef } from 'react';
import { useEffect } from 'react';
import { withoutRelationValue } from '../../../properties/relationItemUtils';
import type { usePageEditorState } from './usePageEditorState';
type Input = Pick<ReturnType<typeof usePageEditorState>, 'allTables' | 'isEditor' | 'noteFilename' | 'metaSaveInFlightRef' | 'pendingMetaRef' | 'pendingRemoveKeysRef' | 'setSaveStatus' | 't' | 'onUpdate' | 'metadataRef' | 'metaSaveTimerRef' | 'setMetadata' | 'onUpdatePageMetadata'>;
export function usePageMetadata(state: Input) {
  const scope = useRequestContext();
  const manualReading = useRef<unknown>(undefined);
  const { allTables, isEditor, noteFilename, metaSaveInFlightRef, pendingMetaRef, pendingRemoveKeysRef, setSaveStatus, t, onUpdate, metadataRef, metaSaveTimerRef, setMetadata, onUpdatePageMetadata } = state;

  useEffect(() => subscribeAppEvent('gnosi:apple-reading-updated', ({ id, source, reading }) => {
    if (noteFilename !== id || metadataRef.current.apple_books_source !== source) return;
    manualReading.current = undefined;
    const next = { ...metadataRef.current, apple_books_reading: reading };
    metadataRef.current = next;
    if (pendingMetaRef.current) pendingMetaRef.current = { ...pendingMetaRef.current, apple_books_reading: reading };
    setMetadata(next);
    onUpdate?.(id, undefined, { title: next.title || t('editor.untitled'), metadata: next });
  }), [metadataRef, noteFilename, onUpdate, pendingMetaRef, setMetadata, t]);

  const _doSaveMetadata = useCallback(async function saveMetadata(currentMetadata: PageMetadata, removeKeys: string[] | null = null): Promise<boolean> {
    if (!noteFilename) return false;
    // If a save is already in flight, coalesce: keep only the most recent
    // snapshot and let the running request finish first.
    if (metaSaveInFlightRef.current) {
      pendingMetaRef.current = currentMetadata;
      pendingRemoveKeysRef.current = removeKeys;
      return metaSaveInFlightRef.current;
    }
    const runSave = async (meta: PageMetadata, keys: string[] | null) => {
      setSaveStatus('saving');
      try {
        // Background reading updates can arrive while a different edit is debounced or queued.
        // Only a deliberate save from the reading panel owns this field.
        const metadata = { ...meta };
        const manual = manualReading.current;
        if (manual === undefined || metadata.apple_books_reading !== manual) delete metadata.apple_books_reading;
        const data: PagePatch & { remove_metadata_keys?: string[] } = {
          title: meta.title || t('editor.untitled'),
          metadata
        };
        // The PATCH merges on the backend; to REMOVE keys (properties
        // local/ad-hoc) they must be sent explicitly.
        if (keys && keys.length) data.remove_metadata_keys = keys;
        const editedAt = Date.now();
        const page = await patchEditedPage(scope, noteFilename, data);
        if (metadata.apple_books_reading === manual && manualReading.current === manual) manualReading.current = undefined;
        recordPersonalNoteEdit(scope, page, editedAt);
        setSaveStatus('saved');
        // Notifies the parent so that `tabs[i].title` and the breadcrumb
        // follow the rename. Without this, title changes via the
        // properties panel or header input would stay local to the
        // editor. The parent owns the optimistic page and table caches,
        // so a full page-list refresh is neither needed nor safe here.
        if (onUpdate) onUpdate(noteFilename, undefined, { title: data.title, metadata: data.metadata });
        setTimeout(() => { setSaveStatus(prev => prev === 'saved' ? 'idle' : prev); }, 3000);
        return true;
      } catch (err) {
        // Metadata-save failures used to be silent (console.error only).
        // They mean a property edit, title rename, or icon/cover change
        // didn't persist — important for the user to know. The UI error
        // badge still shows; we add a deduplicated toast so the user
        // doesn't think the change was saved.
        notifyError('save-metadata', err, t('editor.markdown_save_error'));
        setSaveStatus('error');
        return false;
      }
    };
    const promise = runSave(currentMetadata, removeKeys).then(async (saved) => {
      // Flush the latest coalesced snapshot, if any, then clear state.
      const pending = pendingMetaRef.current;
      const pendingKeys = pendingRemoveKeysRef.current;
      pendingMetaRef.current = null;
      pendingRemoveKeysRef.current = null;
      metaSaveInFlightRef.current = null;
      if (pending) {
        metaSaveInFlightRef.current = saveMetadata(pending, pendingKeys);
        return await metaSaveInFlightRef.current && saved;
      }
      return saved;
    });
    metaSaveInFlightRef.current = promise;
    return promise;
  }, [metaSaveInFlightRef, noteFilename, onUpdate, pendingMetaRef, pendingRemoveKeysRef, scope, setSaveStatus, t]);

  const handleSaveMetadata = useCallback((updatedMetadata?: PageMetadata, options: SaveMetadataOptions = {}) => {
    const currentMetadata = updatedMetadata || metadataRef.current;
    if (options.immediate) {
      if (metaSaveTimerRef.current) clearTimeout(metaSaveTimerRef.current);
      metaSaveTimerRef.current = null;
      void _doSaveMetadata(currentMetadata, options.removeKeys || null);
      return;
    }
    if (metaSaveTimerRef.current) clearTimeout(metaSaveTimerRef.current);
    metaSaveTimerRef.current = setTimeout(() => {
      metaSaveTimerRef.current = null;
      void _doSaveMetadata(currentMetadata, options.removeKeys || null);
    }, 600);
  }, [_doSaveMetadata, metaSaveTimerRef, metadataRef]);


  // Flush any pending debounced save when the note changes or the editor
  // unmounts — otherwise the user's last keystroke can be lost.
  useEffect(() => {
    return () => {
      if (metaSaveTimerRef.current) {
        clearTimeout(metaSaveTimerRef.current);
        metaSaveTimerRef.current = null;
        // Best-effort flush of the latest metadata snapshot.
        void _doSaveMetadata(metadataRef.current);
      }
    };
  }, [noteFilename, _doSaveMetadata, metaSaveTimerRef, metadataRef]);


  const handleTitleChange = (e: ChangeEvent<HTMLTextAreaElement>) => {
    const nextTitle = e.target.value;
    const currentMetadata = metadataRef.current;
    const tableId = currentMetadata.table_id || currentMetadata.database_table_id || currentMetadata.resolved_table_id;
    const properties = allTables.find(table => table.id === tableId)?.properties || [];
    const nextMeta = pageTitleMetadata(currentMetadata, properties, nextTitle);
    metadataRef.current = nextMeta;
    setMetadata(nextMeta);
    onUpdate?.(noteFilename, undefined, { title: nextTitle, metadata: nextMeta });
    handleSaveMetadata(nextMeta);
  };

  const handleMetaChange = (key: string, value: unknown) => {
    if (!isEditor) return;
    const currentMetadata = metadataRef.current;
    const tableId = currentMetadata.table_id || currentMetadata.database_table_id || currentMetadata.resolved_table_id;
    const properties = allTables.find(table => table.id === tableId)?.properties || [];
    const property = properties.find(prop => prop.name === key || prop.id === key);
    if (property && isPagePropertyReadOnly(property)) return;
    const primaryTitle = properties.find(prop => prop.type === 'title');
    const nextMeta = property && property === primaryTitle && typeof value === 'string'
      ? pageTitleMetadata(currentMetadata, properties, value)
      : { ...namedPropertyMetadata(currentMetadata, properties), [property?.name || key]: value };
    metadataRef.current = nextMeta;
    setMetadata(nextMeta);
    // Icon and cover are discrete actions (a single click): skip the
    // debounce and immediately updates the sidebar with an optimistic patch
    // so the new icon appears immediately in the sidebar.
    if (key === 'apple_books_reading') manualReading.current = value;
    const isDiscrete = key === 'icon' || key === 'cover';
    if (isDiscrete && onUpdatePageMetadata && noteFilename) {
      onUpdatePageMetadata(noteFilename, { [key]: value });
    }
    handleSaveMetadata(nextMeta, isDiscrete ? { immediate: true } : undefined);
  };

  const handleRelationRemove = useCallback(async (key: string, relationId: string, relatedMap?: Readonly<Record<string, string>>) => {
    if (!isEditor) return false;
    const rawMetadata = metadataRef.current;
    const tableId = rawMetadata.table_id || rawMetadata.database_table_id || rawMetadata.resolved_table_id;
    const properties = allTables.find(table => table.id === tableId)?.properties || [];
    const property = properties.find(prop => prop.name === key || prop.id === key);
    if (property && isPagePropertyReadOnly(property)) return false;
    const previousMetadata = namedPropertyMetadata(rawMetadata, properties);
    const previousValue = normalizeRelationValues(relationInput(previousMetadata[key]));
    const nextValue = withoutRelationValue(previousValue, relationId);
    if (nextValue.length === previousValue.length) return false;

    if (metaSaveTimerRef.current) {
      clearTimeout(metaSaveTimerRef.current);
      metaSaveTimerRef.current = null;
    }

    const nextMetadata = { ...previousMetadata, [key]: nextValue };
    metadataRef.current = nextMetadata;
    setMetadata(nextMetadata);
    const saved = await _doSaveMetadata(nextMetadata);
    if (!saved) {
      metadataRef.current = previousMetadata;
      setMetadata(previousMetadata);
      return false;
    }

    announceRelationUnlinked({
      pageId: noteFilename,
      field: key,
      metadataKey: key,
      relationId,
      relationTitle: relatedMap?.[relationId] || relationId,
      previousValue,
      nextValue,
    });
    return true;
  }, [_doSaveMetadata, allTables, isEditor, metaSaveTimerRef, metadataRef, noteFilename, setMetadata]);


  useEffect(() => {
    const applyRelationValue = (detail: import("../../../../../shared/platform/app-events").RelationValueAppliedEventDetail) => {
      if ((detail.pageId || '') !== (noteFilename || '') || !detail.metadataKey) return;
      const nextMetadata = {
        ...metadataRef.current,
        [detail.metadataKey]: normalizeRelationValues(relationInput(detail.value)),
      };
      metadataRef.current = nextMetadata;
      setMetadata(nextMetadata);
      setSaveStatus('saved');
    };
    return subscribeAppEvent(RELATION_VALUE_APPLIED_EVENT, applyRelationValue);
  }, [metadataRef, noteFilename, setMetadata, setSaveStatus]);


  // Removing a property is a structural change → save immediately so the
  // server-side state can never have a "stale" property removed only
  // locally if the user navigates away within 600ms.
  const handleRemoveProperty = async (key: string): Promise<boolean> => {
    if (!isEditor) return false;
    // Serialize removals so a queued metadata edit cannot drop their explicit keys.
    while (metaSaveInFlightRef.current) await metaSaveInFlightRef.current;
    const previous = metadataRef.current;
    if (!Object.hasOwn(previous, key)) return false;
    const tableId = previous.table_id || previous.database_table_id || previous.resolved_table_id;
    const schema = allTables.find(table => table.id === tableId)?.properties || [];
    if (schema.some(prop => prop.name === key || prop.id === key)) return false;
    if (metaSaveTimerRef.current) clearTimeout(metaSaveTimerRef.current);
    metaSaveTimerRef.current = null;
    const { [key]: removed, ...nextMeta } = previous;
    metadataRef.current = nextMeta;
    setMetadata(nextMeta);
    const saved = await _doSaveMetadata(nextMeta, [key]);
    if (!saved && !Object.hasOwn(metadataRef.current, key)) {
      const restored = { ...metadataRef.current, [key]: removed };
      metadataRef.current = restored;
      setMetadata(restored);
    }
    return saved;
  };
  return { _doSaveMetadata, handleSaveMetadata, handleTitleChange, handleMetaChange, handleRelationRemove, handleRemoveProperty };
}
