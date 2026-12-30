import { renderOutlookReaction } from './mailReactions';
import { readMailBodyTheme } from '../../../shared/theme/mailBodyTheme';
import { normalizeMailQuotes, plainQuotedBody, quoteHtml } from '../mailQuotes';
import { mailCidUrl } from '../../../shared/api/mail-specialized';
import type {
  MailExtractedContact,
  MailExtractedEntities,
  MailExtractedEvent,
  MailAnalysisEvidence,
  MailAnalysisReason,
  MailLocalAnalysis,
  MailProviderAttempt,
  MailViewerMessage,
} from './mailViewerTypes';


export { MAIL_DARK_BODY_EVENT, MAIL_DARK_BODY_KEY } from '../../../shared/theme/mailBodyTheme';

const MAX_INLINE_DATA_IMAGE_CHARS = 11_200_000;
const SAFE_INLINE_DATA_IMAGE = /^data:image\/(?:avif|gif|jpeg|png|webp);base64,[a-z0-9+/=\s]+$/i;
const SAFE_LOCAL_MAIL_IMAGE = /^\/api\/mail\/messages\/[^/?#]+\/(?:cid|attachments)\/[^?#]+(?:\?[^#]*)?$/i;


function isRecord(value: unknown): value is Readonly<Record<string, unknown>> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}


function isReadonlyStringArray(
  value: string | readonly string[] | null | undefined,
): value is readonly string[] {
  return Array.isArray(value);
}


function recordString(record: Readonly<Record<string, unknown>>, key: string): string {
  const value = record[key];
  return typeof value === 'string' ? value : '';
}


function recordNumber(record: Readonly<Record<string, unknown>>, key: string): number {
  const value = record[key];
  return typeof value === 'number' && Number.isFinite(value) ? value : 0;
}


export function cleanMailAddress(value: string | readonly string[] | null | undefined): string {
  const address = isReadonlyStringArray(value) ? value.join(', ') : value || '';
  return address.split('<')[0]?.trim().replace(/^["']+|["']+$/g, '').trim()
    || address;
}


export function sanitizeMailHtml(html: string): string {
  return html
    .replace(/<script\b[^<]*(?:(?!<\/script>)<[^<]*)*<\/script>/gi, '')
    .replace(/\bon\w+\s*=\s*(?:"[^"]*"|'[^']*')/gi, '');
}


interface MailHtmlDocumentOptions {
  readonly email?: string | null;
  readonly folder?: string | null;
  readonly messageId?: string | null;
  readonly registerRemoteSource?: (source: string) => string;
  readonly theme?: 'dark' | 'light';
  readonly themeCss: string;
}


function deferredImageSource(image: HTMLImageElement): string {
  for (const name of [
    'data-src',
    'data-original',
    'data-lazy-src',
    'data-original-src',
    'data-image-src',
  ]) {
    const value = image.getAttribute(name)?.trim() || '';
    if (/^(?:https?:|\/\/|\/api\/|data:image\/(?:avif|gif|jpeg|png|webp);)/i.test(value)) {
      return value.startsWith('//') ? `https:${value}` : value;
    }
  }
  return '';
}


function isSafeInlineDataImage(source: string): boolean {
  return source.length <= MAX_INLINE_DATA_IMAGE_CHARS
    && SAFE_INLINE_DATA_IMAGE.test(source);
}


export function buildMailHtmlDocument(
  html: string,
  options: MailHtmlDocumentOptions,
): string {
  const document = new DOMParser().parseFromString(sanitizeMailHtml(html), 'text/html');
  normalizeMailQuotes(document.body, 'reader');
  if (options.theme) document.documentElement.dataset.gnosiMailTheme = options.theme;
  if (options.theme === 'dark') {
    // Sender inline !important declarations outrank the reader stylesheet.
    // Only relax their priority on this isolated display copy.
    for (const element of document.querySelectorAll<HTMLElement>('[style]')) {
      for (const property of ['color', 'background-color', 'background-image', '-webkit-text-fill-color']) {
        if (element.style.getPropertyPriority(property) === 'important') {
          element.style.setProperty(property, element.style.getPropertyValue(property));
        }
      }
    }
  }
  document.querySelectorAll('base').forEach((element) => { element.remove(); });
  document.querySelectorAll('source').forEach((element) => {
    element.removeAttribute('src');
    element.removeAttribute('srcset');
  });
  let remoteImageIndex = 0;
  for (const image of document.querySelectorAll('img')) {
    image.removeAttribute('srcset');
    const currentSource = image.getAttribute('src')?.trim() || '';
    if (currentSource.toLocaleLowerCase().startsWith('cid:')
      && options.messageId && options.email) {
      image.src = mailCidUrl(
        options.messageId,
        currentSource.slice(4),
        options.email,
        options.folder || 'INBOX',
      );
    } else if (currentSource.toLocaleLowerCase().startsWith('cid:')) {
      image.removeAttribute('src');
      image.dataset.gnosiRemoteImage = 'blocked';
    } else {
      // Lazy-loading scripts cannot run inside the sandboxed mail canvas.
      // A deferred source is therefore authoritative even when the sender
      // supplied a transparent placeholder in src.
      const deferredSource = deferredImageSource(image);
      if (deferredSource) image.src = deferredSource;
    }
    // Set attributes explicitly so the policy is preserved in the serialized
    // srcDoc in every DOM implementation, not only in browsers that reflect
    // these properties back to attributes.
    image.setAttribute('decoding', 'async');
    image.setAttribute('loading', 'eager');
    image.setAttribute('referrerpolicy', 'no-referrer');
    const finalSource = image.getAttribute('src')?.trim() || '';
    if (/^(?:https?:)?\/\//i.test(finalSource)) {
      try {
        const normalizedSource = finalSource.startsWith('//')
          ? `https:${finalSource}`
          : finalSource;
        if (renderOutlookReaction(image, normalizedSource)) continue;
        const parsed = new URL(normalizedSource);
        if (parsed.protocol !== 'https:' || parsed.username || parsed.password) {
          image.removeAttribute('src');
          image.dataset.gnosiRemoteImage = 'blocked';
        } else {
          remoteImageIndex += 1;
          image.dataset.gnosiRemoteToken = options.registerRemoteSource?.(
            normalizedSource,
          ) ?? `remote-image-${String(remoteImageIndex)}`;
          image.removeAttribute('src');
          image.dataset.gnosiRemoteImage = 'pending';
        }
      } catch {
        image.removeAttribute('src');
        image.dataset.gnosiRemoteImage = 'blocked';
      }
    } else if (finalSource.startsWith('data:')) {
      if (isSafeInlineDataImage(finalSource)) {
        image.dataset.gnosiLocalImage = 'pending';
      } else {
        image.removeAttribute('src');
        image.dataset.gnosiRemoteImage = 'blocked';
      }
    } else if (SAFE_LOCAL_MAIL_IMAGE.test(finalSource)) {
      image.dataset.gnosiLocalImage = 'pending';
    } else if (finalSource) {
      image.removeAttribute('src');
      image.dataset.gnosiRemoteImage = 'blocked';
    }
  }
  const policy = document.createElement('meta');
  policy.httpEquiv = 'Content-Security-Policy';
  policy.content = [
    "default-src 'none'",
    "img-src 'self' data: blob:",
    "style-src 'unsafe-inline'",
    "font-src 'none'",
    "media-src 'none'",
    "object-src 'none'",
    "frame-src 'none'",
    "connect-src 'none'",
    "base-uri 'none'",
    "form-action 'none'",
  ].join('; ');
  document.head.prepend(policy);
  const theme = document.createElement('style');
  theme.dataset.gnosiMailTheme = 'true';
  theme.textContent = options.themeCss;
  if (options.theme === 'dark') policy.after(theme);
  else document.head.append(theme);
  return `<!doctype html>${document.documentElement.outerHTML}`;
}


export function escapeMailHtml(value: unknown): string {
  const text = typeof value === 'string'
    || typeof value === 'number'
    || typeof value === 'boolean'
    ? String(value)
    : '';
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}


export function linkPlainMailText(text: string): string {
  const escaped = escapeMailHtml(text).replace(/'/g, '&#39;');
  return escaped.replace(
    /(https?:\/\/[^\s<>"']+)/g,
    '<a href="$1" target="_blank" rel="noopener noreferrer" class="gnosi-content-link" style="color:var(--gnosi-external-link);text-decoration:underline;text-underline-offset:3px">$1</a>',
  );
}


export function readMailDarkBody(): boolean {
  const preference = readMailBodyTheme();
  return preference === 'auto' ? document.documentElement.classList.contains('dark') : preference === 'dark';
}


export function detectMailFormLinks(html?: string | null, text?: string | null): string[] {
  const patterns = [
    /https:\/\/forms\.gle\/[a-zA-Z0-9_-]+/g,
    /https:\/\/docs\.google\.com\/forms\/[a-zA-Z0-9_/-]+/g,
    /https:\/\/[a-zA-Z0-9-]+\.typeform\.com\/to\/[a-zA-Z0-9_-]+/g,
    /https:\/\/forms\.office\.com\/[a-zA-Z0-9_-]+/g,
  ];
  const found = patterns.flatMap((pattern) => (html || text || '').match(pattern) ?? []);
  return [...new Set(found)];
}


function normalizeContact(value: unknown): MailExtractedContact | null {
  if (!isRecord(value)) return null;
  const name = recordString(value, 'name');
  if (!name) return null;
  return {
    company: recordString(value, 'company'),
    email: recordString(value, 'email'),
    name,
    notes: recordString(value, 'notes'),
    phone: recordString(value, 'phone'),
  };
}


function normalizeEvent(value: unknown): MailExtractedEvent | null {
  if (!isRecord(value)) return null;
  const title = recordString(value, 'title');
  if (!title) return null;
  return {
    description: recordString(value, 'description'),
    end: recordString(value, 'end'),
    location: recordString(value, 'location'),
    start: recordString(value, 'start'),
    title,
  };
}


function normalizeEvidence(value: unknown): MailAnalysisEvidence | null {
  if (!isRecord(value)) return null;
  const kind = recordString(value, 'kind');
  const origin = recordString(value, 'origin');
  const allowedKinds = new Set(['summary', 'participant', 'attachment', 'indicator', 'task', 'date']);
  const allowedOrigins = new Set(['message_body', 'message_header', 'attachment_metadata', 'message_metadata', 'vevent']);
  const evidenceValue = recordString(value, 'value');
  if (!allowedKinds.has(kind) || !allowedOrigins.has(origin) || !evidenceValue) return null;
  return {
    confidence: Math.max(0, Math.min(1, recordNumber(value, 'confidence'))),
    kind: kind as MailAnalysisEvidence['kind'],
    label: recordString(value, 'label'),
    origin: origin as MailAnalysisEvidence['origin'],
    value: evidenceValue,
  };
}


function normalizeEvidenceList(value: unknown): MailAnalysisEvidence[] {
  if (!Array.isArray(value)) return [];
  return value.map(normalizeEvidence)
    .filter((item): item is MailAnalysisEvidence => item !== null);
}


function normalizeLocalAnalysis(value: unknown): MailLocalAnalysis | null {
  if (!isRecord(value)) return null;
  const summary = normalizeEvidence(value.summary);
  const result = {
    attachments: normalizeEvidenceList(value.attachments),
    dates: normalizeEvidenceList(value.dates),
    indicators: normalizeEvidenceList(value.indicators),
    participants: normalizeEvidenceList(value.participants),
    summary,
    tasks: normalizeEvidenceList(value.tasks),
  };
  return summary || Object.values(result).some((item) => Array.isArray(item) && item.length > 0)
    ? result
    : null;
}


function normalizeProviderAttempts(value: unknown): MailProviderAttempt[] {
  if (!Array.isArray(value)) return [];
  const allowed = new Set([
    'success', 'timeout', 'unauthorized', 'rate_limited', 'server_error',
    'network_error', 'invalid_response', 'unavailable',
  ]);
  return value.flatMap((item) => {
    if (!isRecord(item)) return [];
    const provider = recordString(item, 'provider');
    const status = recordString(item, 'status');
    return provider && allowed.has(status)
      ? [{ provider, status: status as MailProviderAttempt['status'] }]
      : [];
  });
}


export function normalizeMailEntities(value: {
  readonly analysis_reason?: unknown;
  readonly contacts?: readonly unknown[];
  readonly degraded_reason?: unknown;
  readonly events?: readonly unknown[];
  readonly local_analysis?: unknown;
  readonly provider_attempts?: unknown;
  readonly result_source?: unknown;
}): MailExtractedEntities {
  const allowedAnalysisReasons = new Set<MailAnalysisReason>([
    'not_configured', 'disabled', 'timeout', 'credentials', 'quota',
    'temporarily_unavailable', 'invalid_response', 'internal_error',
  ]);
  const analysisReason = value.analysis_reason;
  const degradedReason = value.degraded_reason;
  const resultSource = value.result_source;
  return {
    analysisReason: typeof analysisReason === 'string'
      && allowedAnalysisReasons.has(analysisReason as MailAnalysisReason)
      ? analysisReason as MailAnalysisReason
      : null,
    contacts: (value.contacts ?? [])
      .map(normalizeContact)
      .filter((item): item is MailExtractedContact => item !== null),
    degradedReason: degradedReason === 'not_configured' || degradedReason === 'providers_failed'
      ? degradedReason
      : null,
    events: (value.events ?? [])
      .map(normalizeEvent)
      .filter((item): item is MailExtractedEvent => item !== null),
    localAnalysis: normalizeLocalAnalysis(value.local_analysis),
    providerAttempts: normalizeProviderAttempts(value.provider_attempts),
    resultSource: resultSource === 'provider' || resultSource === 'local'
      || resultSource === 'previous_valid' ? resultSource : null,
  };
}


export function isSentMail(
  message: MailViewerMessage,
  accountEmail: string,
): boolean {
  const sender = message.sender || '';
  const senderEmail = sender.match(/<([^>]+)>/)?.[1]?.toLocaleLowerCase()
    || sender.toLocaleLowerCase();
  return message.type === 'Sent'
    || Boolean(accountEmail && senderEmail.trim() === accountEmail.trim().toLocaleLowerCase());
}


export function isSpamMail(message: MailViewerMessage | null): boolean {
  const folder = message?.imap_folder?.toLocaleUpperCase();
  return message?.category === 'SPAM'
    || message?.is_spam === true
    || folder === 'SPAM'
    || folder === 'JUNK'
    || folder === 'CORREU BROSSA';
}


export type MailViewerTranslate = (
  key: 'mail.date_label' | 'mail.from_label' | 'mail.subject_label',
) => string;


export function buildQuotedMailHtml(
  message: MailViewerMessage,
  fallbackEmail: string,
  t: MailViewerTranslate,
): string {
  const header = `<strong>${t('mail.from_label')}:</strong> ${escapeMailHtml(message.sender)}<br><strong>${t('mail.date_label')}:</strong> ${escapeMailHtml(message.date)}<br><strong>${t('mail.subject_label')}:</strong> ${escapeMailHtml(message.subject)}`;
  let content = message.body_html
    ? sanitizeMailHtml(message.body_html)
    : plainQuotedBody(escapeMailHtml(message.body_text || ''));
  const email = message.account || fallbackEmail;
  if (message.body_html && message.id && email) {
    content = content.replace(/src=(["'])cid:([^"']+)\1/gi, (_match, quote: string, cid: string) => (
      `src=${quote}${mailCidUrl(message.id, cid, email, message.imap_folder || 'INBOX')}${quote}`
    ));
  }
  return quoteHtml(`<p>${header}</p>${content}`);
}


export function mailErrorDetail(error: unknown): string {
  if (!isRecord(error)) return '';
  const payload = error.payload;
  return isRecord(payload) ? recordString(payload, 'detail') : '';
}
