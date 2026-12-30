import { useLayoutEffect, useRef } from 'react';
import type { ReaderArticle } from '../../../shared/api/reader';
import { hasOpenModal } from '../../../shared/hooks/useModalKeyboard';
import { readerScrollKeys, scrollReader } from '../../../shared/ui/readerScroll';
import { ReaderArticleContent } from './ReaderArticleContent';

interface ArticlePaneProps {
    readonly article: ReaderArticle;
    readonly focusRequest: number;
    readonly loadFullContent: boolean;
    readonly locale: string;
    readonly onBack: () => void;
    readonly onDetach?: () => void;
}

export function ArticlePane({ article, focusRequest, loadFullContent, locale, onBack, onDetach }: ArticlePaneProps) {
    const pane = useRef<HTMLDivElement>(null);
    useLayoutEffect(() => {
        if (focusRequest) pane.current?.focus({ preventScroll: true });
    }, [focusRequest]);

    const handleKey = (event: KeyboardEvent): void => {
        if (event.defaultPrevented || event.isComposing || event.altKey || hasOpenModal()
            || document.querySelector('[aria-modal="true"], dialog[open], [role="menu"]')) return;
        if (event.ctrlKey) return;
        if (event.metaKey) {
            if (event.key === 'Enter' && !event.repeat && !event.shiftKey && onDetach) {
                event.preventDefault();
                onDetach();
            }
            return;
        }
        if (event.key === 'Escape' && !event.repeat && !event.shiftKey) {
            event.preventDefault();
            onBack();
            return;
        }
        const target = pane.current;
        if (target && readerScrollKeys.includes(event.key)
            && (document.activeElement === target || document.activeElement?.tagName === 'IFRAME')) {
            scrollReader(target, event);
        }
    };
    return <div ref={pane} tabIndex={-1} aria-label={article.title} role="region"
        onKeyDown={event => { handleKey(event.nativeEvent); }}
        data-visit-scroll={'article-' + String(article.id)}
        className="flex-1 bg-[var(--bg-primary)] h-full overflow-y-auto">
        <ReaderArticleContent article={article} loadFullContent={loadFullContent}
            locale={locale} onBack={onBack} onFrameKey={handleKey} />
    </div>;
}
