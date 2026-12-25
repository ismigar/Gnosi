import { useRef } from 'react';
import { RecordSubitemProvider } from '../RecordSubitemProvider';
import { RecordViewFrame } from '../RecordViewFrame';
import type { TableNavApi } from '../vault-table/types';
import { VaultViewBody, type VaultViewBodyProps } from '../VaultViewBody';
import { GraphRender } from './GraphRender';
import { EmbeddedViewBox } from './ViewContainers';
import { viewHeightMode, viewHeightPercent } from '../../../../shared/records/model/viewHeight';
import type { EmbedModel } from './useEmbedController';
import type { EmbedNavigation } from './useEmbedNavigation';
import { ViewSearchEmptyState } from '../ViewSearchScope';
export function EmbedBody({ model, registerNavApi, focusShell }: { model: EmbedModel ;} & Pick<EmbedNavigation, 'registerNavApi' | 'focusShell'>) {
    const { rows, columnsAsKeys, embeddedSchema, ctx, allRows, embeddedView, searchTerm, setSearchTerm, feedGroupMode, block, feedDensity, viewType, templates, reload, table, onEditSchemaAdapter, onCreateRecordAdapter, onDeletePageAdapter, onDeleteSelectedAdapter, onApplyTemplateAdapter, onUpdateViewAdapter, onUpdateNoteAdapter } = model;
    const graphNavigation = useRef<TableNavApi | null>(null);
    const heightMode = viewHeightMode(embeddedView.heightMode, viewType);
    const heightPercent = viewHeightPercent(embeddedView.heightPercent);
    if (searchTerm.trim() && rows.length === 0 && viewType !== 'genogram') {
        return <ViewSearchEmptyState scope={model.searchScope} onScopeChange={model.setSearchScope} />;
    }

    const sharedViewProps: VaultViewBodyProps = {
        creationMetadata: model.creationMetadata,
        notes: rows,
        schema: embeddedSchema,
        idToTitle: ctx.idToTitle,
        allNotes: allRows,
        activeView: embeddedView,
        // Markdown hydration regenerates editor block IDs on every tab return.
        // Use the saved anchor view, as the embed's other preferences do.
        viewStateScope: ctx.pageId && model.viewId ? JSON.stringify(['embed', ctx.pageId, model.viewId]) : undefined,
        // Maximum cap on the embedded table/list height: below that, it grows with
        // the content (without empty space); above that it scrolls internally.
        maxHeight: heightMode === 'content' ? 'none' : `${String(heightPercent)}vh`,
        searchTerm,
        onSearchChange: setSearchTerm,
        feedGroupMode,
        onNoteSelect: (id) => { ctx.onOpenPage?.(id); },
        onOpenParallel: ctx.onOpenParallel ?? undefined,
        onCreateRecord: onCreateRecordAdapter,
        onDeletePage: onDeletePageAdapter,
        onDeleteSelected: ids => { void onDeleteSelectedAdapter(ids); },
        onApplyTemplate: (ids, templateId) => { void onApplyTemplateAdapter(ids, templateId); },
        onEditSchema: onEditSchemaAdapter,
        onUpdateView: onUpdateViewAdapter,
        // Editor↔view keyboard navigation bridge. The table/list register the
        // cell navigation; the gallery, the card one (handleShellKeyDown uses it to
        // descend into it with Space/Enter). `onFocusShell` returns focus to the shell
        // (Esc from the gallery records).
        registerNavApi,
        onExitTop: () => ctx.exitEmbedToEditor?.(block?.id, 'up'),
        onExitBottom: () => ctx.exitEmbedToEditor?.(block?.id, 'down'),
        onEscape: focusShell,
        onFocusShell: focusShell,
        feedDensity,
    };
    const renderBody = () => {
        // The `graph` has no equivalent editable component → bespoke render.
        if (viewType === 'graph') return <RecordSubitemProvider key={`subitems:${embeddedView.id}`}
            enabled={embeddedView.enableSubitems} records={rows} tableId={embeddedView.table_id}
            schema={embeddedSchema} creationMetadata={model.creationMetadata} onSaved={reload}>
            <RecordViewFrame records={rows} navigation={graphNavigation} onOpen={id => ctx.onOpenPage?.(id)}
                registerNavApi={registerNavApi} onExit={focusShell} adaptive>
                <GraphRender rows={rows} columns={columnsAsKeys} onOpenPage={ctx.onOpenPage} />
            </RecordViewFrame>
        </RecordSubitemProvider>;
        return (
                <VaultViewBody
                    type={viewType}
                    {...sharedViewProps}
                    templates={templates}
                    isEmbedded={true}
                    onOpenParallel={ctx.onOpenParallel ? id => { ctx.onOpenParallel?.(id); } : undefined}
                    onCellSaved={() => { reload(); }}
                    onTranslated={() => { reload(); }}
                    onUpdateFieldOptions={ctx.onAddSchemaOption}
                    onUpdateNote={onUpdateNoteAdapter}
                    actionRules={table?.action_rules}
                    functionalities={table?.functionalities}
                />
        );
    };
    const progress = model.deletionProgress;
    return <>
        {progress && <div role="progressbar" aria-valuemin={0} aria-valuemax={progress.total}
            aria-valuenow={progress.done} aria-label={model.t('vault.trashing_records')}
            className="px-3 py-2 text-sm text-[var(--gnosi-primary)]">
            {model.t('vault.trashing_records')} {progress.done} / {progress.total}
        </div>}
        <EmbeddedViewBox viewType={viewType} heightMode={heightMode} heightPercent={heightPercent}>{renderBody()}</EmbeddedViewBox>
    </>;
}
