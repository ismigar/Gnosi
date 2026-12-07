import { LoadingIndicator, PageLoadingState } from '../ui/loading/ActivityIndicator';
import {useState} from 'react';
import {useTranslation} from 'react-i18next';
import type {PluginsState} from './usePlugins';

interface Props {
    readonly state: Pick<PluginsState, 'loadError' | 'reload'>;
    readonly fullPage?: boolean;
}

/** Keep the gate closed until the active vault's plugin state is available. */
export function PluginLoadingState({state, fullPage = false}: Props) {
    const {t} = useTranslation();
    const [retrying, setRetrying] = useState(false);
    const retry = async () => {
        if (retrying) return;
        setRetrying(true);
        try {
            await state.reload();
        } finally {
            setRetrying(false);
        }
    };

    if (!state.loadError) return <PageLoadingState viewport={fullPage}>{t('common.loading')}</PageLoadingState>;

    return (
        <div className={fullPage ? 'gnosi-loading-surface gnosi-loading-surface--viewport' : 'gnosi-loading-surface'}
            role="alert">
                <div className="flex max-w-lg flex-col items-center gap-4 px-6 text-center">
                    <p>{t('settings.plugins.llm_wiki_load_error', 'The configuration could not be loaded. Please retry.')}</p>
                    <button type="button" className="btn-gnosi btn-gnosi-primary"
                        disabled={retrying} aria-busy={retrying}
                        onClick={() => {void retry();}}>
                        {retrying ? <LoadingIndicator announce={false}>{t('common.loading', 'Loading...')}</LoadingIndicator> : t('common.retry', 'Retry')}
                    </button>
                </div>
        </div>
    );
}
