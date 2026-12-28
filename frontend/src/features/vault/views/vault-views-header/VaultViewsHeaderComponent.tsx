import { useCallback, useMemo } from 'react';

import { isMainView } from '../viewConstants';
import { HeaderSearchActions } from './HeaderSearchActions';
import { HeaderTitle } from './HeaderTitle';
import { NewRecordMenu } from './NewRecordMenu';
import type {
    HeaderView,
    VaultViewsHeaderProps,
    ViewAction,
} from './types';
import {
    activeViewRecords,
    visibleTabViews,
} from './viewModel';
import { ViewTabs } from './ViewTabs';

export function VaultViewsHeader({
    activeViewId,
    brainTableId,
    notes = [],
    onAddView,
    onClose,
    onCreateFromSource,
    onCreateRecord,
    onCreateTemplate,
    onDeleteTemplate,
    onDeleteView,
    onDuplicateTemplate,
    onDuplicateView,
    onEditSchema,
    onEditTemplate,
    onEditView,
    onReferencesImported,
    onRenameView,
    onReorderViews,
    onSetDefaultTemplate,
    onViewSelect,
    recordCount, filteredRecords,
    referenceTableId,
    searchTerm,
    searchScope = 'view',
    setSearchScope,
    setSearchTerm,
    tableName,
    titleActions,
    templates = [],
    views,
}: VaultViewsHeaderProps) {
    const results = useMemo(() => filteredRecords ?? activeViewRecords(
        notes,
        views,
        activeViewId,
        searchTerm,
        searchScope,
    ), [activeViewId, notes, filteredRecords, views, searchTerm, searchScope]);
    const viewRecordCount = !filteredRecords && results === notes ? recordCount : results.length;
    const noteIds = useMemo(() => brainTableId
        ? results.flatMap(note => typeof note.id === 'string' ? [note.id] : [])
        : [], [brainTableId, results]);
    const tabViews = useMemo(() => visibleTabViews(views), [views]);
    const handleViewAction = useCallback((
        view: HeaderView,
        action: ViewAction,
    ): void => {
        if (action === 'configure') {
            if (isMainView(view, views)) return;
            onEditView?.(view);
        }
        if (action === 'delete') {
            if (isMainView(view, views)) return;
            onDeleteView?.(view);
        }
        if (action === 'duplicate') onDuplicateView?.(view);
        if (action === 'rename') onRenameView?.(view);
    }, [
        onDeleteView,
        onDuplicateView,
        onEditView,
        onRenameView,
        views,
    ]);

    return (
        <div className="vault-views-header relative flex flex-col w-full bg-[var(--bg-primary)] shrink-0">
            <HeaderTitle
                brainTableId={brainTableId}
                noteIds={noteIds}
                isFilteredView={viewRecordCount !== recordCount}
                onClose={onClose}
                onReferencesImported={onReferencesImported}
                recordCount={recordCount}
                referenceTableId={referenceTableId}
                tableName={tableName}
                titleActions={titleActions}
                viewRecordCount={viewRecordCount}
            />
            <ViewTabs
                actions={(
                    <>
                        <HeaderSearchActions
                            onEditSchema={onEditSchema}
                            searchTerm={searchTerm}
                            searchScope={searchScope}
                            setSearchScope={setSearchScope}
                            setSearchTerm={setSearchTerm}
                        />
                        <NewRecordMenu
                            onCreateFromSource={onCreateFromSource}
                            onCreateRecord={onCreateRecord}
                            onCreateTemplate={onCreateTemplate}
                            onDeleteTemplate={onDeleteTemplate}
                            onDuplicateTemplate={onDuplicateTemplate}
                            onEditTemplate={onEditTemplate}
                            onSetDefaultTemplate={onSetDefaultTemplate}
                            referenceTableId={referenceTableId}
                            templates={templates}
                        />
                    </>
                )}
                activeViewId={activeViewId}
                onAction={handleViewAction}
                onAddView={onAddView}
                onReorderViews={onReorderViews}
                onViewSelect={onViewSelect}
                tabViews={tabViews}
                views={views}
            />
        </div>
    );
}
