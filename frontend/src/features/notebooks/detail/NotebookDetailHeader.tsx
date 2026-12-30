import { VisitButtons } from '../../../shared/routing/VisitHistory';
import { LoadingIndicator, ProgressBar } from '../../../shared/ui/loading/ActivityIndicator';
import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { useTranslation } from 'react-i18next';
import type { NotebookController } from './useNotebookController';
import { useNavigate } from 'react-router-dom';
import { AlertCircle, ArrowLeft, CircleStop, Settings2, Trash2 } from 'lucide-react';
import { vaultPath } from '../../../shared/routing/vaultRouting';
import StatusBadge from './StatusBadge';
import { isIndexing } from './notebookModel';

export default function NotebookDetailHeader({ controller }: { controller: NotebookController }) {
    const { t } = useTranslation();
    const navigate = useNavigate();
    const { notebook, setNotebook, patchNotebook, refresh, setShowDelete, cancelling, cancelRefresh } = controller;
    const progress = notebook.progress;
    const measured = !!progress && progress.total > 0 && Number.isFinite(progress.percent);
    const label = progress && measured ? t('notebooks.index_progress', 'Indexing {{processed}} of {{total}} Resources', progress) : t('common.loading');
    return (<>
            <header className="notebook-detail__header">
                <VisitButtons compact />
                <button className="notebook-icon-button" onClick={() => { void navigate(vaultPath('notebooks')); }} aria-label={t('notebooks.back_library', 'Back to library')}><ArrowLeft size={19} /></button>
                <div className="notebook-detail__identity">
                    <input value={notebook.title} onChange={(event) => { setNotebook((previous) => (previous ? { ...previous, title: event.target.value } : previous)); }} onBlur={(event) => { void patchNotebook({ title: event.target.value }); }} aria-label={t('notebooks.title_label', 'Title')} />
                    <div><StatusBadge status={notebook.status} /><span>{t('notebooks.revision_label', 'Revision {{revision}}', { revision: notebook.active_revision || '—' })}</span></div>
                </div>
                <div className="notebook-detail__actions">
                    {!controller.useResponsiveTabs && (
                        <button
                            type="button"
                            className="notebook-icon-button"
                            aria-label={t('notebooks.settings_tab', 'Settings')}
                            title={t('notebooks.settings_tab', 'Settings')}
                            aria-expanded={controller.settingsOpen}
                            aria-controls="notebook-settings-panel"
                            onClick={() => { controller.setSettingsOpen(open => !open); }}
                        >
                            <Settings2 size={17} aria-hidden="true" />
                        </button>
                    )}
                    {notebook.can_manage && <RefreshButton label={t('notebooks.refresh', 'Refresh')} onClick={() => { void refresh(); }} />}
                    {notebook.can_manage && <button className="notebook-icon-button notebook-icon-button--danger" onClick={() => { setShowDelete(true); }} aria-label={t('notebooks.delete', 'Delete notebook')}><Trash2 size={17} /></button>}
                </div>
            </header>

            {notebook.progress && isIndexing(notebook) && (
                <div className="notebook-progress">
                    <div className="notebook-progress__summary">
                        <div role="status" aria-live="polite" aria-atomic="true">{measured ? <span>{label}</span> : <LoadingIndicator announce={false}>{label}</LoadingIndicator>}</div>
                        {notebook.can_manage && notebook.progress.cancellable && <button type="button" disabled={cancelling} onClick={() => { void cancelRefresh(); }}><CircleStop size={14} />{t('notebooks.cancel_indexing', 'Cancel indexing')}</button>}
                    </div>
                    {notebook.progress.current_resource_title && <span className="notebook-progress__resource">{t('notebooks.current_resource', 'Current Resource: {{resource}}', { resource: notebook.progress.current_resource_title })}</span>}
                    {measured && <ProgressBar value={notebook.progress.percent} label={label} />}
                </div>
            )}
            {notebook.last_error && <div className="notebook-warning" role="alert"><AlertCircle size={16} /><span>{notebook.last_error}</span></div>}

    </>);
}
