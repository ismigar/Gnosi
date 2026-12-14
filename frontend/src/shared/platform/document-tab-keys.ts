import { dispatchWindowEvent } from './browser-events';

export function usesMacTabShortcuts(): boolean {
    return typeof navigator !== 'undefined' && /Macintosh|MacIntel|MacPPC/u.test(navigator.userAgent);
}

export function isDocumentTabShortcut(event: KeyboardEvent): boolean {
    if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey
        || !/^[1-9]$/u.test(event.key)) return false;
    return usesMacTabShortcuts() ? event.metaKey && !event.ctrlKey : event.ctrlKey && !event.metaKey;
}

/** Keyboard events do not bubble out of the reader's same-origin nested frames. */
export function subscribeReaderTabKeys(frame: HTMLIFrameElement): () => void {
    const controller = new AbortController();
    const options = { capture: true, signal: controller.signal };
    const seen = new WeakSet<Document>();
    function listen(doc: Document | null) {
        if (!doc || seen.has(doc)) return;
        seen.add(doc);
        doc.addEventListener('keydown', event => {
            if (!isDocumentTabShortcut(event)) return;
            const forwarded = new KeyboardEvent('keydown', {
                key: event.key, metaKey: event.metaKey, ctrlKey: event.ctrlKey, cancelable: true,
            });
            if (!dispatchWindowEvent(forwarded)) {
                event.preventDefault();
                event.stopPropagation();
            }
        }, options);
        doc.addEventListener('load', event => {
            const target = event.target;
            if (doc.defaultView && target instanceof doc.defaultView.HTMLIFrameElement) listen(target.contentDocument);
        }, options);
        doc.querySelectorAll('iframe').forEach(child => { listen(child.contentDocument); });
    }
    const attach = () => { listen(frame.contentDocument); };
    frame.addEventListener('load', attach, options);
    attach();
    return () => { controller.abort(); };
}
