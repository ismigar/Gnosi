import { useState } from 'react';
import { ShareModal } from '../../../sharing/dialogs/ShareModal';
import { pageReferenceTitle } from '../../../../shared/records/pageReferenceTitle';
import { Columns2, ExternalLink, Link as LinkIcon, Trash2 } from 'lucide-react';
import { PageActionsBar } from '../../editor/PageActionsBar';
import { buildRecordActions } from './recordActions';
import type { TableNote } from './types';
import type { TableController } from './useTableController';

export function RowActions({ model, note, isChild }: { model: TableController, note: TableNote; isChild: boolean; }) {
  const [shareOpen, setShareOpen] = useState(false);
  const {
    isListView,
    isSelected,
    onNoteSelect,
    selectedIds,
    toggleSelect,
    t,
    hasOpenableResource,
    handleOpenExternalResource,
    openingResourceId,
    onOpenParallel,
    tableFunctionalities,
    schema,
    actionRules,
    executingButtonKey,
    executeTableFunctionality,
    setPendingAction,
    isLlmWikiTable,
    llmWikiJobs,
    llmWikiTableId,
    llmWikiConfig,
    i18n,
    onDeletePage,
  } = model;
  return (<td className={`vault-table-row-gutter px-0.5 sticky left-0 z-20 hover:z-50 text-center align-top pt-2.5 ${isSelected(note.id) ? 'bg-indigo-50 dark:bg-indigo-950' : isChild ? 'bg-[var(--bg-secondary)]' : 'bg-[var(--bg-primary)]'}`}>
    {!isListView && <span className="block text-[10px] tabular-nums text-[var(--text-tertiary)]" data-row-number>{(model.navRowIndexById.get(note.id) ?? 0) + 1}</span>}
    <div className="flex items-center justify-center gap-0.5" onClick={event => { event.stopPropagation(); }}>
      {/* Selection checkbox */}
      <label
        className={`cursor-pointer inline-flex h-6 w-6 items-center justify-center shrink-0 ${isSelected(note.id) || selectedIds.size > 0 ? 'opacity-100' : 'opacity-0 group-hover/row:opacity-100 group-focus-within/row:opacity-100'}`}
        onClick={(e) => { e.stopPropagation(); }}
      >
        <input
          type="checkbox"
          aria-label={t('table.select_row', { title: pageReferenceTitle(note.id, {}, note.title) })}
          checked={isSelected(note.id)}
          onChange={(e) => { toggleSelect(note.id, { shiftKey: 'shiftKey' in e && Boolean(e.shiftKey) }); }}
          className="w-3.5 h-3.5 rounded border-[var(--border-primary)] text-[var(--gnosi-primary)] focus:ring-[var(--gnosi-primary)] cursor-pointer"
        />
      </label>
      <button
        onClick={(e) => { e.stopPropagation(); onNoteSelect(note.id, { returnFocusId: note.id }); }}
        className={`relative shrink-0 h-6 w-6 p-1 [&>svg]:mx-auto text-[var(--text-tertiary)] hover:text-[var(--gnosi-primary)] transition-colors ${selectedIds.size > 0 ? 'hidden' : 'block'}`}
        aria-label={t('common.open')}
      >
        <ExternalLink size={14} />
        <span className="row-action-tooltip">{t('common.open')}<kbd>⌥O</kbd></span>
      </button>
      <PageActionsBar compactHeader compactOverflowItems={[
        ...(hasOpenableResource(note) ? [{ key: 'open-resource', Icon: LinkIcon, label: t('table.open_resource_tooltip'), disabled: openingResourceId === note.id, onClick: () => { void handleOpenExternalResource(note); } }] : []),
        ...(onOpenParallel ? [{ key: 'open-parallel', Icon: Columns2, label: t('table.open_parallel'), onClick: () => { onOpenParallel(note.id); } }] : []),
        ...(model.isPluginEnabled('share-links') ? [{ key: 'share-link', Icon: LinkIcon, label: t('shell.share_page', 'Share by link…'), onClick: () => { setShareOpen(true); } }] : []),
        ...buildRecordActions({ note, schema, websiteDestinations: model.websiteDestinations, functionalities: tableFunctionalities, actionRules,
          tableId: llmWikiTableId, isPluginEnabled: model.isPluginEnabled,
          processingConfigured: isLlmWikiTable, job: llmWikiJobs[llmWikiTableId]?.[note.id],
          processed: llmWikiConfig?.processed_resources[llmWikiTableId]?.[note.id],
          executingButtonKey, t, language: i18n.language,
          execute: functionality => { void executeTableFunctionality(null, note, functionality); }, setPendingAction,
        }),
      ]} />
      {onDeletePage && (
        <button
          onClick={(e) => {
            e.stopPropagation();
            onDeletePage(note.id, note.title);
          }}
          className="relative shrink-0 h-6 w-6 p-1 [&>svg]:mx-auto text-[var(--text-tertiary)] hover:text-red-500 transition-colors opacity-0 group-hover/row:opacity-100 group-focus-within/row:opacity-100"
          aria-label={t('table.delete')}
        >
          <Trash2 size={14} />
          <span className="row-action-tooltip">{t('table.delete')}<kbd>⌘⌫</kbd></span>
        </button>
      )}
    </div>
    {shareOpen && <ShareModal open pageId={note.id} pageTitle={note.title} onClose={() => { setShareOpen(false); }} />}
  </td>);
}
