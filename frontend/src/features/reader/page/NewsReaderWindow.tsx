import { BookOpen, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { ReaderArticle } from '../../../shared/api/reader';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { getIntlLocale } from '../../../shared/i18n/locales/registry';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { ArticlePane } from './ArticlePane';
import { newsChannel, newsScope } from './newsWindowChannel';

function closeWindow() {
    if (window.electronAPI?.closeWindow) void window.electronAPI.closeWindow();
    else window.close();
}

interface Selection { scope: string; article: ReaderArticle }

export default function NewsReaderWindow({ token }: { readonly token: string }) {
    const { t, i18n } = useTranslation();
    const scope = newsScope(useRequestContext());
    const [selection, setSelection] = useState<Selection | null>(null);
    const [expired, setExpired] = useState(false);
    useEffect(() => {
        const channel = newsChannel(token);
        const timeout = setTimeout(() => { setExpired(true); channel.close(); }, 15_000);
        channel.onmessage = ({ data }: MessageEvent<Selection>) => {
            if (data.scope !== scope || !data.article.id) return;
            clearTimeout(timeout);
            channel.close();
            setSelection(data);
        };
        channel.postMessage(scope);
        return () => { clearTimeout(timeout); channel.close(); };
    }, [scope, token]);
    useEffect(() => subscribeWindowEvent('keydown', event => {
        if (event.key === 'Escape' && !event.defaultPrevented && !event.repeat
            && !event.isComposing && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey
            && !document.activeElement?.closest('[data-visit-scroll]')) closeWindow();
    }), []);
    return <main className="flex h-screen flex-col overflow-hidden bg-[var(--bg-primary)] text-[var(--text-primary)]">
        <header className="flex items-center gap-2 border-b border-[var(--border-primary)] px-5 py-3">
            <BookOpen size={18} /><span className="flex-1 font-semibold">{t('reader_title')}</span>
            <button type="button" className="gnosi-icon-button" aria-label={t('common.close')} onClick={closeWindow}><X size={18} /></button>
        </header>
        {selection?.scope === scope
            ? <ArticlePane article={selection.article} focusRequest={1} loadFullContent
                locale={getIntlLocale(i18n.resolvedLanguage || i18n.language)} onBack={closeWindow} />
            : expired || selection ? <p className="p-6" role="alert">{t('reader_analysis_evidence_error')}</p>
                : <LoadingIndicator className="m-auto">{t('common.loading')}</LoadingIndicator>}
    </main>;
}
