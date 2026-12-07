import { useTranslation } from 'react-i18next';
import { LoadingIndicator, ProgressBar } from './ActivityIndicator';

export interface GraphLoadingStateProps {
    readonly progress?: number | null;
}

export function GraphLoadingState({ progress = null }: GraphLoadingStateProps) {
    const { t } = useTranslation();
    const label = t('graph.loading.title', 'Loading...');
    return (
        <div className="flex h-full flex-col items-center justify-center gap-3 bg-[var(--bg-secondary)] text-sm text-[var(--text-secondary)]">
            {progress === null || !Number.isFinite(progress) ? <LoadingIndicator>{label}</LoadingIndicator> : <>
                <span>{label}</span>
                <ProgressBar value={progress} label={t('graph.loading.progress', 'Graph loading progress')} className="w-64 max-w-full" />
            </>}
        </div>
    );
}
