import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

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
import type { MailImageCache } from './mailImageCache';
import { installRemoteMailImageRecovery } from './mailRemoteImageRecovery';


// Keep the sender's layout responsive as the pane resizes, including rules
// inside media queries. Never measure a fixed width into the document.
function fitMailLayout(doc: Document): void {
  const fit = (style: CSSStyleDeclaration, element?: Element): void => {
    // Mirror the sender's cascade, including !important and media queries.
    // Only the image/table rule below consumes the resulting width.
    const maximum = style.maxWidth;
    if (maximum && (!element || element.matches('img, table'))) {
      const priority = style.getPropertyPriority('max-width');
      style.setProperty('--gnosi-mail-max-width', maximum, priority);
      // An inline !important would otherwise outrank the reader's layer.
      if (element && priority) style.setProperty('max-width', maximum);
    }
    // A section cannot size itself from the very frame it is expanding.
    for (const name of ['height', 'min-height', 'block-size', 'min-block-size']) {
      if (/\d(?:[sld]?v(?:h|b|max|min))\b/i.test(style.getPropertyValue(name))) style.removeProperty(name);
    }
  };
  const walk = (rules: CSSRuleList): void => {
    for (const rule of Array.from(rules)) {
      if ('style' in rule && 'selectorText' in rule) fit((rule as CSSStyleRule).style);
      if ('cssRules' in rule) walk((rule as CSSGroupingRule).cssRules);
    }
  };
  for (const node of doc.querySelectorAll<HTMLElement>('[style]')) fit(node.style, node);
  const theme = doc.head.querySelector('style[data-gnosi-mail-theme]');
  for (const sheet of Array.from(doc.styleSheets)) {
    if (!sheet.href && sheet.ownerNode !== theme) walk(sheet.cssRules);
  }
}

// Let the thread own vertical scrolling. Contain first/last paragraph margins
// and floats so the body reports its full height independently of the frame.
const MAIL_LAYOUT = `
body { display: flow-root; overflow-wrap: anywhere; height: auto !important; min-height: 0 !important; }
/* Use the reader leading for simple messages. Layout tables often set
   their own font sizes and rely on the font's natural line height. */
:where(body:not(:has(table))) { line-height: 1.6; }
/* Keep the sender's cap local to each box. Unbounded widths such as
   "none" fall back to 100%. calc-size also handles intrinsic image sizes. */
@layer {
  @property --gnosi-mail-max-width {
    syntax: "<length-percentage>";
    inherits: false;
    initial-value: 100%;
  }
  img, table { max-width: min(100%, var(--gnosi-mail-max-width, 100%)) !important; }
  @supports (max-width: calc-size(fit-content, min(100%, size))) {
    @property --gnosi-mail-max-width {
      syntax: "<length-percentage> | fit-content | min-content | max-content";
      inherits: false;
      initial-value: 100%;
    }
    img, table { max-width: calc-size(var(--gnosi-mail-max-width, 100%), min(100%, size)) !important; }
  }
}
:where(img) { height: auto !important; display: inline-block; }
:where(table) { border-collapse: collapse; }
body > :first-child { margin-top: 0; }
body > :last-child { margin-bottom: 0; }
a:is([href^="http://" i], [href^="https://" i], [href^="//"]) {
  color: var(--mail-external-link) !important; text-decoration: underline; text-underline-offset: 3px;
}
a:is([href^="http://" i], [href^="https://" i], [href^="//"]):not(:has(img))::after { content: "\\202f↗"; font-size: .8em; }
`;

const EMAIL_CSS_LIGHT = `
${MAIL_LAYOUT}
:root { --mail-external-link: #006b60; }
html, body { margin: 0 !important; padding: 0 !important; font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 14px; color: #111 !important; background: #fff !important; color-scheme: light; }
body > :where(table, div, section, main) { background-color: transparent !important; }
td, th { word-break: break-word; }
pre, code { white-space: pre-wrap; word-break: break-word; }
a { color: #0066ff; }
* { box-sizing: border-box; }
.gnosi-remote-image-fallback { display: inline-flex; min-height: 52px; min-width: 160px; max-width: 100%; flex-direction: column; gap: 8px; align-items: center; justify-content: center; padding: 12px; border: 1px dashed #aeb4bd; border-radius: 8px; color: #5f6670; background: #f5f6f8; font-size: 12px; text-align: center; }
.gnosi-remote-image-actions { display: inline-flex; flex-wrap: wrap; gap: 6px; justify-content: center; }
.gnosi-remote-image-action { appearance: none; border: 1px solid #94a3b8; border-radius: 7px; padding: 5px 9px; color: #334155; background: #fff; font: inherit; font-weight: 600; cursor: pointer; }
.gnosi-remote-image-action:hover { border-color: #0066ff; color: #0066ff; }
.gnosi-remote-image-action:disabled { cursor: wait; opacity: .65; }
.gnosi-remote-image-alt { max-width: 320px; color: #334155; font-weight: 600; overflow-wrap: anywhere; }
.gnosi-remote-image-detail { max-width: 320px; opacity: .8; }
`;
// In the first cascade layer, important reader colors take priority over
// sender stylesheets without rewriting their layout or inverting images.
const EMAIL_CSS_DARK = `
@layer {
${MAIL_LAYOUT}
:root { --mail-external-link: #5eead4; }
html, body { margin: 0 !important; padding: 0 !important; font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 14px; color: #e6e6e6 !important; background: #1a1a1a !important; color-scheme: dark; }
body :where(address, article, aside, b, blockquote, center, cite, dd, del, div, dl, dt, em, figcaption, figure, font, footer, h1, h2, h3, h4, h5, h6, header, i, ins, li, main, mark, ol, p, s, section, small, span, strong, sub, sup, table, tbody, td, tfoot, th, thead, tr, u, ul) { background-color: transparent !important; background-image: none !important; color: inherit !important; }
body, body * { -webkit-text-fill-color: currentColor !important; }
td, th { word-break: break-word; color: inherit; }
pre, code { white-space: pre-wrap; word-break: break-word; background: #2a2a2a !important; color: #e6e6e6 !important; }
a { background-color: transparent !important; background-image: none !important; color: #93c5fd !important; }
blockquote { color: #c0c0c0 !important; }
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
  readonly imageCache?: MailImageCache;
  readonly imageVersion?: string;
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
  imageCache,
  imageVersion,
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
  const { t } = useTranslation();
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
    const cacheKey = (source: string) => imageCache && email && messageId
      ? JSON.stringify([email, folder, messageId, imageVersion, source]) : null;
    const recoverSource = async (token: string) => {
      const source = renderedBody.remoteSources.get(token);
      if (!source) return { error: 'blocked' as const };
      try {
        const key = cacheKey(source);
        const saved = key ? imageCache?.get(key) : null;
        const body = saved ?? await fetchRemoteMailImage(source, abortController.signal);
        if (abortController.signal.aborted) return { error: 'unavailable' as const };
        const objectUrl = URL.createObjectURL(body);
        objectUrls.add(objectUrl);
        return {
          source: objectUrl,
          onLoaded: key && !saved ? () => { imageCache?.set(key, body); } : undefined,
        };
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
    let observedBody: HTMLElement | null = null;
    const measure = (): void => {
      if (!observedBody || observedBody !== iframe.contentDocument?.body) return;
      const height = Math.max(observedBody.scrollHeight, Math.ceil(observedBody.getBoundingClientRect().height));
      setHeight(Math.max(32, height));
    };
    // Only react to changes of available width. Observing the body's height
    // feeds viewport-dependent styles back into the next measurement.
    let width = -1;
    const observer = typeof ResizeObserver === 'undefined' ? null : new ResizeObserver(() => {
      if (width === iframe.clientWidth) return;
      width = iframe.clientWidth;
      measure();
    });
    const setupDocument = (): void => {
      try {
        const document = iframe.contentDocument;
        if (!document?.body) return;
        if (observedBody !== document.body) {
          observer?.disconnect();
          observedBody = document.body;
          fitMailLayout(document);
          observer?.observe(iframe);
          for (const event of ['load', 'error', 'toggle'] as const) {
            recoveryCleanups.push(subscribeElementEvent(observedBody, event, measure, true));
          }
        }
        for (const anchor of document.querySelectorAll('a')) {
          anchor.target = '_blank';
          anchor.rel = 'noopener noreferrer';
        }
        recoveryCleanups.push(installRemoteMailImageRecovery(document, {
          fallbackLabel: remoteImageUnavailableLabel,
          fallbackDetail: remoteImageUnavailableDetail,
          failureDetail,
          openOriginalLabel: remoteImageOpenOriginalLabel,
          onStateChange: measure,
          recoveryActionLabel: remoteImageRecoveryLabel,
          recoveryPromptLabel: remoteImageBlockedLabel,
          recoveringLabel: remoteImageRecoveringLabel,
          openOriginalSource,
          recoverSource,
          releaseRecoveredSource,
          retryLabel: remoteImageRetryLabel,
        }));
        measure();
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
      observer?.disconnect();
      observedBody = null;
      unsubscribeLoad();
      recoveryCleanups.forEach((cleanup) => { cleanup(); });
      objectUrls.forEach((source) => { URL.revokeObjectURL(source); });
      objectUrls.clear();
    };
  }, [
    bodyHtml,
    imageCache,
    imageVersion,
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
        aria-label={t('mail.message_body', 'Message body')}
        style={{
          background: darkBody ? '#1a1a1a' : '#fff',
          border: 'none',
          borderRadius: '4px',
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
