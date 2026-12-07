import { useTranslation } from 'react-i18next';
import { LoadingIndicator } from './ActivityIndicator';

export function GraphLoadingState() {
    const { t } = useTranslation();
    return (
        <div className="flex h-full flex-col items-center justify-center bg-[var(--bg-secondary)] text-sm text-[var(--text-secondary)]">
            <LoadingIndicator>{t('graph.loading.title', 'Loading…')}</LoadingIndicator>
        </div>
    );
}
