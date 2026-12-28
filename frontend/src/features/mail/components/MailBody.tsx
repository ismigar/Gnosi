import { useEffect, useMemo, useRef, useState } from 'react';

import {
  openBrowserWindow,
  subscribeElementEvent,
  subscribeWindowEvent,
} from '../../../shared/platform/browser-events';
import { subscribeAppSignal } from '../../../shared/platform/app-events';
import {
  fetchRemoteMailImage,
  RemoteMailImageFetchError,
  type RemoteMailImageFailureReason,
} from '../../../shared/api/mail-specialized';
import {
  buildMailHtmlDocument,
  linkPlainMailText,
  MAIL_DARK_BODY_EVENT,
  readMailDarkBody,
} from './mailViewerModel';
import { installRemoteMailImageRecovery } from './mailRemoteImageRecovery';


const EMAIL_CSS_LIGHT = `
html, body { margin: 0; padding: 16px; font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 14px; line-height: 1.6; color: #111 !important; background: #fff !important; color-scheme: light; }
body > :where(table, div, section, main) { background-color: transparent !important; }
img { max-width: 100% !important; height: auto !important; display: inline-block; }
table { max-width: 100% !important; border-collapse: collapse; }
td, th { word-break: break-word; }
pre, code { white-space: pre-wrap; word-break: break-word; }
a { color: #3b82f6; }
* { box-sizing: border-box; }
.gnosi-remote-image-fallback { display: inline-flex; min-height: 52px; min-width: 160px; max-width: 100%; flex-direction: column; gap: 8px; align-items: center; justify-content: center; padding: 12px; border: 1px dashed #aeb4bd; border-radius: 8px; color: #5f6670; background: #f5f6f8; font-size: 12px; text-align: center; }
.gnosi-remote-image-actions { display: inline-flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
.gnosi-remote-image-action { appearance: none; border: 1px solid #94a3b8; border-radius: 7px; padding: 5px 9px; color: #334155; background: #fff; font: inherit; font-weight: 600; cursor: pointer; }
.gnosi-remote-image-action:hover { border-color: #3b82f6; color: #2563eb; }
.gnosi-remote-image-action:disabled { cursor: wait; opacity: .65; }
.gnosi-remote-image-alt { max-width: 320px; color: #334155; font-weight: 600; overflow-wrap: anywhere; }
.gnosi-remote-image-detail { max-width: 320px; opacity: .8; }
`;
// In the first cascade layer, important reader colors take priority over
// sender stylesheets without rewriting their layout or inverting images.
const EMAIL_CSS_DARK = `
@layer {
html, body { margin: 0; padding: 16px; font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 14px; line-height: 1.6; color: #e6e6e6 !important; background: #1a1a1a !important; color-scheme: dark; }
body :where(address, article, aside, b, blockquote, center, cite, dd, del, div, dl, dt, em, figcaption, figure, font, footer, h1, h2, h3, h4, h5, h6, header, i, ins, li, main, mark, ol, p, s, section, small, span, strong, sub, sup, table, tbody, td, tfoot, th, thead, tr, u, ul) { background-color: transparent !important; background-image: none !important; color: inherit !important; }
body, body * { -webkit-text-fill-color: currentColor !important; }
img { max-width: 100% !important; height: auto !important; display: inline-block; }
table { max-width: 100% !important; border-collapse: collapse; }
td, th { word-break: break-word; color: inherit; }
pre, code { white-space: pre-wrap; word-break: break-word; background: #2a2a2a !important; color: #e6e6e6 !important; }
a { background-color: transparent !important; background-image: none !important; color: #6ea8fe !important; }
blockquote { border-left: 3px solid #444; color: #c0c0c0 !important; }
hr { border-color: #444; }
* { box-sizing: border-box; }
.gnosi-remote-image-fallback { display: inline-flex; min-height: 52px; min-width: 160px; max-width: 100%; flex-direction: column; gap: 8px; align-items: center; justify-content: center; padding: 12px; border: 1px dashed #555d68; border-radius: 8px; color: #c0c6ce !important; background: #25282d !important; font-size: 12px; text-align: center; }
.gnosi-remote-image-actions { display: inline-flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
.gnosi-remote-image-action { appearance: none; border: 1px solid #64748b; border-radius: 7px; padding: 5px 9px; color: #dbeafe; background: #1e293b; font: inherit; font-weight: 600; cursor: pointer; }
.gnosi-remote-image-action:hover { border-color: #60a5fa; color: #bfdbfe; }
.gnosi-remote-image-action:disabled { cursor: wait; opacity: .65; }
.gnosi-remote-image-alt { max-width: 320px; color: #e2e8f0 !important; font-weight: 600; overflow-wrap: anywhere; }
.gnosi-remote-image-detail { max-width: 320px; opacity: .8; }
}
`;


interface MailBodyProps {
  readonly bodyHtml?: string | null;
  readonly bodyText?: string | null;
  readonly email?: string | null;
  readonly folder?: string | null;
  readonly messageId?: string | null;
  readonly remoteImageBlockedLabel?: string;
  readonly remoteImageOpenOriginalLabel?: string;
  readonly remoteImageRecoveryLabel?: string;
  readonly remoteImageRecoveringLabel?: string;
  readonly remoteImageRetryLabel?: string;
  readonly remoteImageUnavailableDetail?: string;
  readonly remoteImageBlockedDetail?: string;
  readonly remoteImageTimeoutDetail?: string;
  readonly remoteImageTooLargeDetail?: string;
  readonly remoteImageUnsupportedDetail?: string;
  readonly remoteImageUnavailableLabel?: string;
}


export function MailBody({
  bodyHtml,
  bodyText,
  email,
  folder,
  messageId,
  remoteImageBlockedLabel = 'Remote image blocked for privacy',
  remoteImageOpenOriginalLabel = 'Open original',
  remoteImageRecoveryLabel = 'Load safely',
  remoteImageRecoveringLabel = 'Loading safely…',
  remoteImageRetryLabel = 'Try again',
  remoteImageUnavailableDetail = 'The origin blocked access or requires data that Gnosi does not send.',
  remoteImageBlockedDetail = 'Gnosi blocked this source because it is not safe to request.',
  remoteImageTimeoutDetail = 'The image server did not respond before the safe time limit.',
  remoteImageTooLargeDetail = 'The image exceeds the safe download limit.',
  remoteImageUnsupportedDetail = 'The source is not a verified supported raster image.',
  remoteImageUnavailableLabel = 'Remote image unavailable',
}: MailBodyProps) {
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [height, setHeight] = useState(200);
  const [darkBody, setDarkBody] = useState(readMailDarkBody);
  const renderedBody = useMemo(() => {
    const remoteSources = new Map<string, string>();
    let remoteImageIndex = 0;
    const srcDoc = bodyHtml ? buildMailHtmlDocument(bodyHtml, {
      email,
      folder,
      messageId,
      registerRemoteSource: (source) => {
        remoteImageIndex += 1;
        const token = `remote-image-${String(remoteImageIndex)}`;
        remoteSources.set(token, source);
        return token;
      },
      theme: darkBody ? 'dark' : 'light',
      themeCss: darkBody ? EMAIL_CSS_DARK : EMAIL_CSS_LIGHT,
    }) : '';
    return { remoteSources, srcDoc };
  }, [bodyHtml, darkBody, email, folder, messageId]);

  useEffect(() => {
    if (!bodyHtml) return;
    const update = (): void => { setDarkBody(readMailDarkBody()); };
    // Observe the effective app theme, including changes made by the OS.
    const theme = new MutationObserver(update);
    theme.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] });
    update();
    const unsubscribeTheme = subscribeAppSignal(MAIL_DARK_BODY_EVENT, update);
    const unsubscribeStorage = subscribeWindowEvent('storage', update);
    return () => {
      theme.disconnect();
      unsubscribeTheme();
      unsubscribeStorage();
    };
  }, [bodyHtml]);

  useEffect(() => {
    const iframe = iframeRef.current;
    if (!bodyHtml || !iframe) return undefined;
    const abortController = new AbortController();
    const recoveryCleanups: Array<() => void> = [];
    const objectUrls = new Set<string>();
    const releaseRecoveredSource = (source: string): void => {
      if (!objectUrls.delete(source)) return;
      URL.revokeObjectURL(source);
    };
    const recoverSource = async (token: string) => {
      const source = renderedBody.remoteSources.get(token);
      if (!source) return { error: 'blocked' as const };
      try {
        const body = await fetchRemoteMailImage(source, abortController.signal);
        const objectUrl = URL.createObjectURL(body);
        objectUrls.add(objectUrl);
        return { source: objectUrl };
      } catch (error) {
        if (error instanceof RemoteMailImageFetchError) {
          return { error: error.reason };
        }
        return { error: 'unavailable' as const };
      }
    };
    const failureDetail = (reason: RemoteMailImageFailureReason): string => ({
      blocked: remoteImageBlockedDetail,
      timeout: remoteImageTimeoutDetail,
      too_large: remoteImageTooLargeDetail,
      unavailable: remoteImageUnavailableDetail,
      unsupported: remoteImageUnsupportedDetail,
    })[reason];
    const openOriginalSource = (token: string): void => {
      const source = renderedBody.remoteSources.get(token);
      if (!source) return;
      const parsed = new URL(source);
      if (parsed.protocol !== 'https:' || parsed.username || parsed.password) return;
      openBrowserWindow(source, '_blank', 'noopener,noreferrer');
    };
    const setupDocument = (): void => {
      try {
        const document = iframe.contentDocument;
        if (!document) return;
        for (const anchor of document.querySelectorAll('a')) {
          anchor.target = '_blank';
          anchor.rel = 'noopener noreferrer';
        }
        recoveryCleanups.push(installRemoteMailImageRecovery(document, {
          fallbackLabel: remoteImageUnavailableLabel,
          fallbackDetail: remoteImageUnavailableDetail,
          failureDetail,
          openOriginalLabel: remoteImageOpenOriginalLabel,
          onStateChange: () => {
            setHeight(Math.max(200, document.body.scrollHeight + 32));
          },
          recoveryActionLabel: remoteImageRecoveryLabel,
          recoveryPromptLabel: remoteImageBlockedLabel,
          recoveringLabel: remoteImageRecoveringLabel,
          openOriginalSource,
          recoverSource,
          releaseRecoveredSource,
          retryLabel: remoteImageRetryLabel,
        }));
        // Measure content plus the HTML padding, not the iframe's current viewport.
        // Adding space to the viewport on every poll makes the message keep growing.
        setHeight(Math.max(200, document.body.scrollHeight + 32));
      } catch {
        // A cross-origin iframe body cannot be inspected.
      }
    };
    setupDocument();
    const unsubscribeLoad = subscribeElementEvent(iframe, 'load', setupDocument);
    const pollTimer = setInterval(setupDocument, 100);
    const stopPollTimer = setTimeout(() => { clearInterval(pollTimer); }, 2000);
    return () => {
      abortController.abort();
      clearInterval(pollTimer);
      clearTimeout(stopPollTimer);
      unsubscribeLoad();
      recoveryCleanups.forEach((cleanup) => { cleanup(); });
      objectUrls.forEach((source) => { URL.revokeObjectURL(source); });
      objectUrls.clear();
    };
  }, [
    bodyHtml,
    darkBody,
    email,
    folder,
    messageId,
    renderedBody,
    remoteImageBlockedLabel,
    remoteImageBlockedDetail,
    remoteImageOpenOriginalLabel,
    remoteImageRecoveryLabel,
    remoteImageRecoveringLabel,
    remoteImageRetryLabel,
    remoteImageUnavailableDetail,
    remoteImageUnavailableLabel,
    remoteImageTimeoutDetail,
    remoteImageTooLargeDetail,
    remoteImageUnsupportedDetail,
  ]);

  if (bodyHtml) {
    return (
      <iframe
        ref={iframeRef}
        srcDoc={renderedBody.srcDoc}
        sandbox="allow-same-origin allow-popups"
        title="mail-body"
        style={{
          background: darkBody ? '#1a1a1a' : '#fff',
          border: 'none',
          borderRadius: '12px',
          display: 'block',
          height: `${String(height)}px`,
          width: '100%',
        }}
      />
    );
  }

  return (
    <div
      className="whitespace-pre-wrap break-words font-sans text-[15px] leading-relaxed text-[var(--text-primary)]"
      dangerouslySetInnerHTML={{ __html: linkPlainMailText(bodyText || '') }}
    />
  );
}
