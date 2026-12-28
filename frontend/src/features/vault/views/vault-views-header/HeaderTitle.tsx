import type { ReactNode } from 'react';
import { X } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { BrainTools } from '../../../agent/inbox/BrainTools';
import { ReferenceImportExport } from '../../../literature/records/ReferenceImportExport';

interface HeaderTitleProps {
    readonly noteIds: readonly string[];
    readonly brainTableId?: string | null;
    readonly isFilteredView: boolean;
    readonly onClose?: (() => unknown) | null;
    readonly onReferencesImported?: (() => unknown) | null;
    readonly recordCount: number;
    readonly referenceTableId?: string | null;
    readonly tableName: string;
    readonly titleActions?: ReactNode;
    readonly viewRecordCount: number;
}

export function HeaderTitle({
    brainTableId,
    noteIds,
    isFilteredView,
    onClose,
    onReferencesImported,
    recordCount,
    referenceTableId,
    tableName,
    titleActions,
    viewRecordCount,
}: HeaderTitleProps) {
    const { t } = useTranslation();

    return (
        <div className="flex flex-wrap items-center justify-between gap-2 px-2 pt-vault-header-top pb-1.5 md:px-4 md:pb-2">
            <div className="flex min-w-0 flex-auto flex-wrap items-center gap-x-3 gap-y-1">
                <h1 className="min-w-0 text-xl md:text-2xl font-bold text-[var(--text-primary)] mt-0 leading-tight [overflow-wrap:anywhere]">
                    {tableName}
                </h1>
                <span
                    className="text-xs text-[var(--text-secondary)]"
                    title={isFilteredView
                        ? t('views_header.records_count_in_view_hint', {
                            count: viewRecordCount,
                            total: recordCount,
                        })
                        : undefined}
                >
                    {isFilteredView
                        ? t('views_header.records_count_in_view', {
                            count: viewRecordCount,
                            total: recordCount,
                        })
                        : t('views_header.records_count', { count: recordCount })}
                </span>
            </div>
            <div className="ml-auto flex min-w-0 flex-wrap items-center justify-end gap-2 empty:hidden">
                {brainTableId && (
                    <BrainTools noteIds={noteIds} key={brainTableId} tableId={brainTableId} onChanged={onReferencesImported ? () => {
                        onReferencesImported();
                    } : undefined} />
                )}
                {referenceTableId && (
                    <ReferenceImportExport
                        tableId={referenceTableId}
                        onImported={onReferencesImported ? () => {
                            onReferencesImported();
                        } : undefined}
                    />
                )}
                {titleActions}
                {onClose && (
                    <button
                        onClick={() => {
                            onClose();
                        }}
                        className="text-[var(--text-tertiary)] hover:text-[var(--text-secondary)] transition-colors p-1"
                        title={t('views_header.close_panel')}
                    >
                        <X size={20} />
                    </button>
                )}
            </div>
        </div>
    );
}
