import { RefreshButton } from '../../../shared/ui/actions/RefreshButton';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { AlertCircle } from 'lucide-react';
import { ExposedFilters } from './ExposedFilters';
import { searchesWholeTable } from '../../../shared/records/hooks/useViewSearch';
import { useEmbedController } from './db-view-embed/useEmbedController';
import { useEmbedNavigation } from './db-view-embed/useEmbedNavigation';
import { useEmbedAgentContext } from './db-view-embed/useEmbedAgentContext';
import { EmbedToolbar } from './db-view-embed/EmbedToolbar';
import { EmbedTabs } from './db-view-embed/EmbedTabs';
import { EmbedDialogs } from './db-view-embed/EmbedDialogs';
import { EmbedBody } from './db-view-embed/EmbedBody';
import type { DbViewEmbedProps } from './db-view-embed/types';
export function DbViewEmbed(props: DbViewEmbedProps) {
    const model = useEmbedController(props);
    const { embedContainerRef, isInEditor, handleShellKeyDown, registerNavApi, focusShell } = useEmbedNavigation(model);
    const publishAgentContext = useEmbedAgentContext(model);
    const { loading, error, t } = model;
    if (loading) {
        return <div className="my-4 flex min-h-24 items-center justify-center">
            <LoadingIndicator>{t('views_header.loading_view', 'Loading view…')}</LoadingIndicator>
        </div>;
    }

    if (error) {
        return (
            <div className="my-4 p-3 bg-[var(--status-error)]/5 border border-[var(--status-error)]/20 rounded-lg flex items-start gap-2.5">
                <AlertCircle size={16} className="text-[var(--status-error)] mt-0.5 shrink-0" />
                <div className="text-xs text-[var(--status-error)]">{error}</div>
                {model.pageId && (model.viewId || model.block?.props?.section) &&
                    <RefreshButton className="ml-auto" label={t('common.retry', 'Retry')} onClick={model.reload} />}
            </div>
        );
    }
    return (
        <div ref={embedContainerRef} tabIndex={isInEditor ? -1 : undefined}
            onPointerDownCapture={publishAgentContext} onFocusCapture={publishAgentContext}
            onKeyDown={isInEditor ? handleShellKeyDown : undefined}
            className="mt-0 mb-4 min-w-0 w-full gnosi-view-embed-container rounded-lg outline-none focus:outline-none focus:ring-2 focus:ring-[var(--gnosi-primary)]/40">
            <EmbedToolbar model={model} />
            {model.pending && <LoadingIndicator>{t('views_header.loading_view', 'Loading view…')}</LoadingIndicator>}
            <EmbedTabs model={model} />
            <ExposedFilters controls={model.exposedFilters} schema={model.embeddedSchema} disabled={searchesWholeTable(model.searchTerm, model.searchScope)} />
            <div aria-busy={model.pending} inert={model.pending} className="contents">
                <EmbedBody model={model} registerNavApi={registerNavApi} focusShell={focusShell} />
            </div>
            <EmbedDialogs model={model} />
        </div>);
}
