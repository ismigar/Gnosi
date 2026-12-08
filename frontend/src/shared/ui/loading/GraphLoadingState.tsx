import { useTranslation } from 'react-i18next';
import { PageLoadingState } from './ActivityIndicator';

export function GraphLoadingState() {
    const { t } = useTranslation();
    return <PageLoadingState>{t('graph.loading.title', 'Loading…')}</PageLoadingState>;
}
