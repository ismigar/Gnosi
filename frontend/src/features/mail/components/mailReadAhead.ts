import { fetchMailMessage } from '../../../shared/api/mail';
import { isCurrentScope } from '../../../shared/api/prepareQuery';
import type { RequestContext } from '../../../shared/api/request-context';
import { canUseMailBody, mailContentVersion, tryMailMessageIdentity } from '../mailIdentity';
import { messageImageContext } from './mailImagePolicy';
import type { MailViewerMessage } from './mailViewerTypes';

interface Pending {
  readonly key: string;
  readonly abort: AbortController;
  readonly result: Promise<MailViewerMessage | null>;
  readonly expires: number;
}

// Body reads never mark an item read.
// IMAP UIDs can be reused, so require a matching Message-ID. Graph exposes
// an account-scoped item ID even when its listing omits internetMessageId.
function target(message: MailViewerMessage) {
  const identity = tryMailMessageIdentity(message);
  const version = mailContentVersion(message);
  const email = message.account || message.account_email;
  if (!identity || !email || (message.source === 'imap' && !version)
    || message.is_spam || message.category?.toLowerCase() === 'spam'
    || (message.type !== 'Received' && message.type !== 'Sent')
    || (message.source !== 'imap' && message.source !== 'microsoft')) return null;
  return { key: JSON.stringify([identity, message.id, version]), email, version };
}

export function mailWindow<T>(rows: readonly T[], index: number) {
  if (index < 0) return [];
  const forward = rows.slice(index + 1, index + 11);
  const backward = rows.slice(Math.max(0, index - 5), index).reverse();
  return [...forward.slice(0, 2), ...backward.slice(0, 1), ...forward.slice(2), ...backward.slice(1)];
}

export type SpareImageSlot = (work: () => Promise<void>) => Promise<void> | undefined;
type WarmImages = (
  row: MailViewerMessage, detail: MailViewerMessage, signal: AbortSignal, spare: SpareImageSlot, queued: () => boolean,
) => Promise<void>;
interface Slot {
  row: MailViewerMessage;
  pending?: Pending;
  detail?: MailViewerMessage;
  images?: AbortController;
  warming?: boolean;
}

// A fresh list object or the move from Home to Mail need not interrupt an
// authorized transfer. Re-evaluate the header before retaining its worker.
function sameImagePolicy(slot: Slot, row: MailViewerMessage) {
  const detail = slot.detail;
  if (!detail || !slot.warming || slot.row.thread_id !== row.thread_id) return false;
  const policy = (header: MailViewerMessage) => messageImageContext(header, detail, { selected: header, main: true });
  const previous = policy(slot.row);
  const next = policy(row);
  return Boolean(!previous.manualOnly && !next.manualOnly && previous.sender && previous.sender === next.sender);
}

export function createMailReadAhead() {
  let slots = new Map<string, Slot>();
  let running = 0;
  let owner: RequestContext | undefined;
  let warm: WarmImages | undefined;
  function cancel(slot: Slot) {
    slot.pending?.abort.abort();
    slot.images?.abort();
  }
  function clear() {
    slots.forEach(cancel);
    slots.clear();
  }
  function release() {
    running--;
    pump();
  }
  // A second image can borrow an idle slot without multiplying the overall
  // limit by the number of newsletters in the window.
  const spare: SpareImageSlot = work => {
    if (running >= 3 || !owner || !isCurrentScope(owner)) return;
    running++;
    return work().finally(release);
  };
  function pump() {
    if (!slots.size) return;
    if (!owner || !isCurrentScope(owner)) {
      clear();
      return;
    }
    for (const [key, slot] of slots) {
      if (running >= 3) return;
      if (slot.pending) continue;
      const message = slot.row;
      const next = target(message);
      if (!next) continue;
      running++;
      const abort = new AbortController();
      const result = fetchMailMessage(message.id, {
        email: next.email, folder: message.imap_folder || undefined,
      }, abort.signal).then(data => {
        if (abort.signal.aborted || (next.version && mailContentVersion(data) !== next.version)
          || !canUseMailBody(message, data, next.version, next.email)
          || JSON.stringify(data).length > 1024 * 1024) return null;
        slot.detail = data;
        return data;
      }).catch(() => null).finally(release);
      slot.pending = { key, abort, result, expires: Date.now() + 60_000 };
    }
    // Images share the three slots and never hold up adoption of the text.
    if (!warm) return;
    for (const [key, slot] of slots) {
      if (running >= 3) return;
      if (slot.images || !slot.detail) continue;
      const images = new AbortController();
      slot.images = images;
      slot.warming = true;
      running++;
      void warm(slot.row, slot.detail, images.signal, spare, () => slots.get(key) === slot)
        .catch(() => undefined).finally(() => {
          if (slot.images === images) slot.warming = false;
          release();
        });
    }
  }
  function prepare(rows: readonly MailViewerMessage[], scope: RequestContext, images?: WarmImages) {
    if (!isCurrentScope(scope)) {
      clear();
      return;
    }
    owner = scope;
    const updated = new Map<string, Slot>();
    for (const row of rows.slice(0, 15)) {
      const next = target(row);
      if (!next || updated.has(next.key)) continue;
      const old = slots.get(next.key);
      if (old && (!old.pending || old.pending.expires > Date.now())) {
        if ((old.row !== row || warm !== images) && !(images && sameImagePolicy(old, row))) {
          old.images?.abort();
          old.images = undefined;
        }
        old.row = row;
        updated.set(next.key, old);
      } else updated.set(next.key, { row });
    }
    for (const [key, slot] of slots) if (updated.get(key) !== slot) cancel(slot);
    slots = updated;
    warm = images;
    pump();
  }
  function take(message: MailViewerMessage) {
    const key = target(message)?.key;
    const slot = key && slots.get(key);
    if (!key || !slot || !owner || !isCurrentScope(owner)) {
      // A jump outside the prepared range invalidates speculative requests.
      clear();
      return null;
    }
    slots.delete(key);
    if (!slot.pending || slot.pending.expires <= Date.now()) {
      cancel(slot);
      return null;
    }
    // Removing the slot stops further speculative starts. Keep authorized
    // downloads alive until the selected message releases ownership.
    const images = slot.images;
    if (images && slot.warming) {
      if (sameImagePolicy(slot, message)) {
        slot.pending.abort.signal.addEventListener('abort', () => { images.abort(); }, { once: true });
      } else images.abort();
    }
    return slot.pending;
  }
  function resetImages() {
    warm = undefined;
    for (const slot of slots.values()) {
      slot.images?.abort();
      slot.images = undefined;
    }
  }
  return { clear, prepare, take, resetImages };
}
