import { useEffect, useRef } from 'react';
import { currentRequestContext, type RequestContext } from '../../../../shared/api/request-context';
import { fetchVaultPage, patchVaultPage } from '../../../../shared/api/vaults';
import { notifyError } from '../../../../shared/notifications/notifyError';
import { subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { useLatestRef } from './useLatestRef';
import { usePaneVisibility } from '../../../../shared/ui/PaneVisibility';
import type { TableInputs } from './tableInputs';
import type { useTableIdentity } from './useTableIdentity';
import type { useTableNavigation } from './useTableNavigation';
import type { useTableOptimistic } from './useTableOptimistic';
import type { useTableState } from './useTableState';

type Inputs = Pick<TableInputs, 'activeView' | 'onCellSaved' | 'onUpdateView'>
  & Pick<ReturnType<typeof useTableIdentity>, 't'>
  & Pick<ReturnType<typeof useTableNavigation>, 'noteById'>
  & Pick<ReturnType<typeof useTableOptimistic>, 'setOptimisticTitles'>
  & Pick<ReturnType<typeof useTableState>, 'setEditInitial' | 'setEditingCell' | 'editingCellRef'>
  & { tableContainerRef: React.RefObject<HTMLDivElement | null> };

type TitleChange = { id: string; before: string; after: string };
type TitleHistory = { key: string; undo: TitleChange[]; redo: TitleChange[]; pending: number; queue: Promise<void>; pendingSave?: { committed: boolean } };
const newHistory = (key: string): TitleHistory => ({ key, undo: [], redo: [], pending: 0, queue: Promise.resolve() });
const scopeOf = ({ userId, userEmail, workspaceId, vaultId }: RequestContext, table: string) =>
  JSON.stringify([userId, userEmail, workspaceId, vaultId, table]);

export function useTableTitleHistory({ activeView, onCellSaved, onUpdateView, t, noteById, setOptimisticTitles, setEditingCell, setEditInitial, editingCellRef, tableContainerRef }: Inputs) {
  const visible = usePaneVisibility();
  const context = currentRequestContext();
  const table = activeView?.table_id ?? activeView?.id ?? '';
  const key = scopeOf(context, table);
  const scopeRef = useRef(key);
  const historyRef = useRef(newHistory(key));
  useEffect(() => { scopeRef.current = key; }, [key]);
  const history = () => {
    if (historyRef.current.key !== key) {
      historyRef.current = newHistory(key);
    }
    return historyRef.current;
  };
  const enqueue = (state: TitleHistory, action: () => Promise<void>, isHistory: boolean) => {
    state.pending++;
    const result = state.queue.then(async () => {
      if (scopeOf(currentRequestContext(), table) !== key || scopeRef.current !== key) return;
      await action();
    }).catch((error: unknown) => {
      notifyError(isHistory ? 'table-title-history' : 'table-save-title', error, isHistory
        ? t('table.title_history_error')
        : t('table.title_save_error', { defaultValue: "Couldn't save the title" }));
    }).finally(() => { state.pending--; });
    state.queue = result;
    return result;
  };
  const writeTitle = async (id: string, before: string, after: string) => {
    // Change only the title. A newer title (or edit between read and write)
    // must not be overwritten by an old undo entry.
    const current = await fetchVaultPage(id, undefined, context);
    if (current.title !== before || !current.etag) throw new Error(t('table.title_history_conflict'));
    await patchVaultPage(id, { title: after, expected_etag: current.etag }, { context, allowLocalSession: true });
    if (scopeRef.current !== key || scopeOf(currentRequestContext(), table) !== key) return;
    setOptimisticTitles(previous => new Map(previous).set(id, after));
  };
  const refresh = () => {
    if (scopeRef.current !== key || scopeOf(currentRequestContext(), table) !== key) return;
    if (onCellSaved) onCellSaved();
    else if (onUpdateView) onUpdateView(activeView);
  };
  const saveTitle = (id: string, draft: string) => {
    setEditingCell(null);
    setEditInitial(null);
    const before = noteById.get(id)?.title;
    const after = draft.trim();
    if (typeof before !== 'string' || !after || before === after) return Promise.resolve();
    const state = history();
    const attempt = { committed: false };
    state.pendingSave = attempt;
    return enqueue(state, async () => {
      await writeTitle(id, before, after);
      attempt.committed = true;
      state.undo.push({ id, before, after });
      if (state.undo.length > 50) state.undo.shift();
      state.redo.length = 0;
      refresh();
    }, false).finally(() => { if (state.pendingSave === attempt) delete state.pendingSave; });
  };
  const requestTitleHistory = (redo: boolean): boolean => {
    if (!visible) return false;
    const state = history();
    const source = redo ? state.redo : state.undo;
    const dest = redo ? state.undo : state.redo;
    if (!source.length && !state.pending) return false;
    // Queue even when Retorn's PATCH is still in flight. Failed or no-op saves
    // don't become history entries.
    const pendingSave = state.pendingSave;
    void enqueue(state, async () => {
      if (pendingSave && !pendingSave.committed) return;
      const entry = source.at(-1);
      if (!entry) return;
      await writeTitle(entry.id, redo ? entry.before : entry.after, redo ? entry.after : entry.before);
      source.pop();
      dest.push(entry);
      refresh();
    }, true);
    return true;
  };
  const request = useLatestRef(requestTitleHistory);
  useEffect(() => subscribeWindowEvent('keydown', event => {
    if (event.defaultPrevented || event.isComposing || event.altKey || !(event.metaKey || event.ctrlKey)
      || event.key.toLowerCase() !== 'z' || editingCellRef.current
      || document.body.classList.contains('gnosi-modal-open')) return;
    const target = event.target;
    const grid = tableContainerRef.current;
    if (!grid || !(target instanceof Element) || target.closest('[data-vault-table-scroll]') !== grid
      || target.closest('input, textarea, select, [role="dialog"], [inert]')
      || (target instanceof HTMLElement && target.isContentEditable)) return;
    // Embedded tables sit inside a rich-text editor. Claim this shortcut
    // before the editor's undo handler can consume it.
    if (request.current(event.shiftKey)) {
      event.preventDefault();
      event.stopImmediatePropagation();
    }
  }, true), [editingCellRef, request, tableContainerRef]);
  return { saveTitle };
}
