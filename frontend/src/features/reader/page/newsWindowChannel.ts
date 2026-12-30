import type { ReaderArticle } from '../../../shared/api/reader';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { openBrowserWindow } from '../../../shared/platform/browser-events';

export function newsScope({ userId, userEmail, workspaceId, vaultId }: RequestContext) {
    return JSON.stringify([userId, userEmail, workspaceId, vaultId]);
}

export function newsChannel(token: string) {
    return new BroadcastChannel('gnosi-news-reader-' + token);
}

export function openNewsWindow(article: ReaderArticle, context: RequestContext, onOpen: () => void) {
    const token = crypto.randomUUID();
    const scope = newsScope(context);
    const channel = newsChannel(token);
    const timeout = setTimeout(() => { channel.close(); }, 30_000);
    channel.onmessage = ({ data }: MessageEvent<unknown>) => {
        if (data !== scope || newsScope(currentRequestContext()) !== scope) return;
        channel.postMessage({ scope, article });
        clearTimeout(timeout);
        channel.close();
        onOpen();
    };
    const url = new URL(window.location.href);
    if (url.protocol === 'app:') url.pathname = '/index.html';
    url.search = '';
    url.hash = 'news-reader=' + token;
    openBrowserWindow(url.href, '_blank', 'popup,noopener,noreferrer,width=900,height=780');
}
