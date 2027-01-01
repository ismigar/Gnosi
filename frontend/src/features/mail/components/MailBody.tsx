import { readerScrollKeys } from '../readerKeyboard';
import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  openBrowserWindow,
  subscribeElementEvent,
  subscribeWindowEvent,
} from '../../../shared/platform/browser-events';
import { emitAppEvent, subscribeAppSignal } from '../../../shared/platform/app-events';
import {
  RemoteMailImageFetchError,
  type RemoteMailImageFailureReason,
} from '../../../shared/api/mail-specialized';
import {
  buildMailHtmlDocument,
  linkPlainMailText,
  MAIL_DARK_BODY_EVENT,
  readMailDarkBody,
} from './mailViewerModel';
import { useMailImagePreferences } from '../../../shared/hooks/useMailImagePreferences';
import { MailImageControls } from './MailImageControls';
import { createMailImageLoader } from './mailImageLoader';
import type { messageImageContext } from './mailImagePolicy';
import { mailImageFrame, mailImageKey, type MailImageCache } from './mailImageCache';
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
.gnosi-remote-image-fallback { display: inline-block !important; vertical-align: middle; line-height: 0; }
.gnosi-remote-image-icon { display: inline-grid !important; place-items: center; vertical-align: middle; width: 18px !important; height: 18px !important; min-width: 0 !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important; border: 1px solid #8794a4; border-radius: 3px; background: #f5f6f8; color: #334155; font: 15px/1 sans-serif; }
button.gnosi-remote-image-icon { cursor: pointer; }
.gnosi-remote-image-actions[hidden] { display: none !important; }
.gnosi-remote-image-actions:not([hidden]) { display: inline-flex; gap: 4px; flex-wrap: wrap; vertical-align: middle; }
.gnosi-remote-image-action { padding: 4px 6px; border: 1px solid #94a3b8; border-radius: 4px; background: #fff; color: #334155; font: 12px/1.3 sans-serif; cursor: pointer; }
/* Frame height excludes outer margins. */
html, body { margin: 0 !important; }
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
@layer {
  :where(a) { color: #0066ff; }
  a:is([href^="http://" i], [href^="https://" i], [href^="//"]) {
    color: var(--mail-external-link); text-decoration: underline; text-underline-offset: 3px;
  }
}
`;

// Keep the sender's canvas and palette intact. Defaults go before sender
// rules, and the white backing belongs to the iframe, not to layout tables.
const EMAIL_CSS_LIGHT = `
${MAIL_LAYOUT}
@layer {
  :root { --mail-external-link: #006b60; color-scheme: light; background: #fff; color: #111; }
  body { margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, sans-serif; font-size: 14px; }
  td, th { word-break: break-word; }
  pre, code { white-space: pre-wrap; word-break: break-word; }
}
* { box-sizing: border-box; }
`;

// Plain correspondence sometimes arrives as an unstyled HTML fragment.
// Only those fragments follow the reading theme.
const EMAIL_CSS_DARK = `
${MAIL_LAYOUT}
:root { --mail-external-link: #5eead4; color-scheme: dark; }
html, body { margin: 0; padding: 0; font: 14px -apple-system, BlinkMacSystemFont, sans-serif; color: #e6e6e6; background: #1a1a1a; }
pre, code { white-space: pre-wrap; word-break: break-word; }
blockquote { color: #c0c0c0; }
* { box-sizing: border-box; }
`;

function hasMailDesign(html: string): boolean {
  return /<(?:style|table|img|picture|font|header|footer|section|article|main|h[1-6]|hr|center|a)\b|\s(?:style|bgcolor|background|color|text|link|align)\s*=/i.test(html);
}

interface MailBodyProps {
  readonly imageCache?: MailImageCache;
  readonly imageVersion?: string;
  readonly waitingForThread?: boolean;
  readonly imageContext?: ReturnType<typeof messageImageContext>;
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
  waitingForThread = false,
  imageContext,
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
  const preferences = useMailImagePreferences();
  const account = email?.trim().toLowerCase() || '';
  const sender = imageContext?.sender;
  const mayRemember = !!(account && sender && !imageContext.manualOnly);
  const automatic = !!imageContext && !imageContext.manualOnly && (preferences.automatic
    || (mayRemember && preferences.senders.some(item => item.account === account && item.sender === sender)));
  const identity = JSON.stringify([preferences.scope, account, folder, messageId, sender, imageContext?.manualOnly]);
  const [allowedOnce, setAllowedOnce] = useState<string | null>(null);
  const loadAll = !waitingForThread && (automatic || allowedOnce === identity);
  // Authorization can change after the HTML is visible. Notify only the
  // image placeholders. A new document would lose selection and scroll.
  const frameKey = mailImageFrame(preferences.scope, account, folder, messageId, imageVersion);
  useLayoutEffect(() => {
    if (!automatic) imageCache?.revoke(frameKey);
  }, [automatic, frameKey, imageCache]);
  const access = useRef({ waitingForThread, loadAll });
  const imageUpdates = useRef(new Set<() => void>());
  useLayoutEffect(() => {
    access.current = { waitingForThread, loadAll };
    imageUpdates.current.forEach(update => { update(); });
  }, [waitingForThread, loadAll]);
  const [darkPreference, setDarkPreference] = useState(readMailDarkBody);
  const designed = useMemo(() => hasMailDesign(bodyHtml ?? ''), [bodyHtml]);
  const darkBody = darkPreference && !designed;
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
    const update = (): void => { setDarkPreference(readMailDarkBody()); };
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

  useLayoutEffect(() => {
    const iframe = iframeRef.current;
    if (!bodyHtml || !iframe) return undefined;
    const abortController = new AbortController();
    const loadImage = createMailImageLoader(abortController.signal, imageCache);
    const recoveryCleanups: Array<() => void> = [];
    let keyDocument: Document | null = null;
    const objectUrls = new Set<string>();
    const releaseRecoveredSource = (source: string): void => {
      if (!objectUrls.delete(source)) return;
      URL.revokeObjectURL(source);
    };
    // A one-time approval, including a message flagged by thread headers,
    // never authorizes reuse while the next visit is checking its headers.
    const cacheKey = (source: string) => automatic && imageCache && email && messageId
      ? mailImageKey(frameKey, sender, source) : null;
    const recoverSource = async (token: string) => {
      const source = renderedBody.remoteSources.get(token);
      if (!source) return { error: 'blocked' as const };
      try {
        const key = cacheKey(source);
        const saved = key ? imageCache?.get(key) : null;
        // Rehydrate previously decoded bytes only. A new download requires
        // this visit's thread headers and permission, even on a cache miss.
        if (access.current.waitingForThread && (!automatic || !saved)) return { error: 'blocked' as const };
        const body = saved ?? await loadImage(source, key);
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
    let pendingDocument: Document | null = null;
    let stopWaitingForDocument: (() => void) | undefined;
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
        if (!document) return;
        // srcdoc can expose a body before the parser has inserted all sender
        // tables, inline styles and stylesheets. Do not mark that partial
        // document as fitted: a later load can reuse the very same body.
        if (document.readyState === 'loading') {
          if (pendingDocument !== document) {
            stopWaitingForDocument?.();
            pendingDocument = document;
            document.addEventListener('DOMContentLoaded', setupDocument, { once: true });
            stopWaitingForDocument = () => { document.removeEventListener('DOMContentLoaded', setupDocument); };
          }
          return;
        }
        stopWaitingForDocument?.();
        stopWaitingForDocument = undefined;
        pendingDocument = null;
        const body = document.querySelector('body');
        if (!body) return;
        if (observedBody !== body) {
          fitMailLayout(document);
          observer?.disconnect();
          observedBody = body;
          observer?.observe(iframe);
          for (const event of ['load', 'error', 'toggle'] as const) {
            recoveryCleanups.push(subscribeElementEvent(observedBody, event, measure, true));
          }
        }
        // Keystrokes in a same-origin, sandboxed HTML message do not bubble
        // into the list. Forward only unclaimed reading shortcuts.
        if (document !== keyDocument) {
          keyDocument = document;
          recoveryCleanups.push(subscribeElementEvent(document.documentElement, 'keydown', event => {
            if (event.defaultPrevented || ![...readerScrollKeys, 'Delete', 'Backspace', 'Enter', 'Escape', 'A', 'a', 'Z', 'z'].includes(event.key)) return;
            if (event.key !== 'Escape' && document.activeElement !== document.body
              && document.activeElement !== document.documentElement) return;
            if (document.getSelection()?.isCollapsed === false && !readerScrollKeys.includes(event.key)
              && event.key !== 'Escape') return;
            emitAppEvent('gnosi-mail-reader-keydown', event);
          }));
        }
        for (const anchor of document.querySelectorAll('a')) {
          anchor.target = '_blank';
          anchor.rel = 'noopener noreferrer';
        }
        recoveryCleanups.push(installRemoteMailImageRecovery(document, {
          get loadAll() { return access.current.loadAll; },
          get waitingForThread() { return access.current.waitingForThread; },
          subscribeAccess(update) {
            const updates = imageUpdates.current;
            updates.add(update);
            return () => { updates.delete(update); };
          },
          canRestore: token => {
            const source = renderedBody.remoteSources.get(token);
            const key = source && cacheKey(source);
            return Boolean(automatic && key && imageCache?.get(key));
          },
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
      stopWaitingForDocument?.();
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
    frameKey,
    sender,
    // A new junk warning also revokes a one-time load when automatic stays off.
    imageContext?.manualOnly,
    automatic,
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
      <>
        {!waitingForThread && imageContext && renderedBody.remoteSources.size > 0 && !automatic && (
          <MailImageControls
            failed={preferences.failed}
            loaded={loadAll}
            onLoad={() => { setAllowedOnce(identity); }}
            onRemember={() => {
              if (mayRemember && sender && preferences.setSender({ account, sender }, true)) setAllowedOnce(null);
            }}
            sender={mayRemember ? sender : undefined}
          />
        )}
        <iframe
          key={frameKey}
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
      </>
    );
  }

  return (
    <div
      className="whitespace-pre-wrap break-words font-sans text-[15px] leading-relaxed text-[var(--text-primary)]"
      dangerouslySetInnerHTML={{ __html: linkPlainMailText(bodyText || '') }}
    />
  );
}
