import { hashKey } from '@tanstack/react-query';

import type { MailCounts } from '../../shared/api/mail';
import { queryClient } from '../../shared/api/query-client';
import { currentRequestContext, type RequestContext } from '../../shared/api/request-context';
import { purgeMailListCacheMessages } from './components/mail-list/mailListCache';
import { mailMessageIdentity, type MailIdentityMessage } from './mailIdentity';

type Message = MailIdentityMessage & { readonly is_read?: boolean | null; readonly type?: string | null };
type Action = 'read' | 'trash' | 'archive' | 'move';

export function countsKey(scope: RequestContext, email?: string) {
  return ['mail-counts', scope, ...(email ? [email.trim().toLowerCase()] : [])];
}

export function refreshMailCounts(scope: RequestContext, email?: string) {
  const filter = { queryKey: countsKey(scope, email) };
  void queryClient.cancelQueries(filter);
  return queryClient.invalidateQueries(filter);
}

interface Adjustment {
  active: number;
  accepted: boolean;
  changed: boolean;
}

interface ArchiveTransfer {
  reads: number;
  archives: number;
  counted: boolean;
}

interface AccountChanges {
  transfers: Map<string, ArchiveTransfer>;
  active: number;
  fields: Map<string, Adjustment>;
}

const changes = new Map<string, AccountChanges>();

// An IDLE notification or manual refresh can race a pending provider write.
export function pendingCounts(scope: RequestContext, email: string) {
  const key = countsKey(scope, email);
  return changes.has(hashKey(key)) ? queryClient.getQueryData<MailCounts>(key) : undefined;
}

function adjust(scope: RequestContext, email: string, folder: string, field: 'unread' | 'total', delta: number) {
  const key = countsKey(scope, email);
  const counts = queryClient.getQueryData<MailCounts>(key);
  const name = folder === 'INBOX' && !counts?.INBOX ? 'inbox' : folder;
  const previous = counts?.[name];
  if (!counts || !previous || !Number.isSafeInteger(previous[field]) || previous[field] + delta < 0) return false;
  void queryClient.cancelQueries({ queryKey: key });
  queryClient.setQueryData(key, { ...counts, [name]: { ...previous, [field]: previous[field] + delta } });
  return true;
}

function sourceFolder(message: Message, folder?: string | null) {
  // Graph has no IMAP path. Only a folder-specific listing establishes membership.
  const physical = message.imap_folder?.toUpperCase();
  if (physical && ['INBOX', 'SENT', 'DRAFTS', 'TRASH', 'SPAM', 'ARCHIVE'].includes(physical)) return physical;
  if (message.type === 'Deleted') return 'TRASH';
  if (message.type === 'Spam') return 'SPAM';
  if (message.type === 'Archived') return 'ARCHIVE';
  if (message.type === 'Sent') return 'SENT';
  if (message.type === 'Draft') return 'DRAFTS';
  if (folder && folder !== 'all' && folder !== 'STARRED' && (!physical || folder !== 'INBOX')) return folder;
  return physical;
}

// Reading and deleting can overlap. Reserve each affected counter once per
// physical message, and restore only fields for which every writer failed.
export async function changeMailCounts<T>(
  email: string, message: Message, action: Action, request: () => Promise<T>,
  folder?: string | null, scope = currentRequestContext(),
): Promise<T> {
  if (!email || message.source === 'vault') return request();
  const key = hashKey(countsKey(scope, email));
  const account = changes.get(key) ?? { active: 0, fields: new Map<string, Adjustment>(), transfers: new Map<string, ArchiveTransfer>() };
  changes.set(key, account);
  account.active++;
  const id = mailMessageIdentity(message, email);
  const release: ((success: boolean) => void)[] = [];
  function reserve(name: string, field: 'total' | 'unread', delta = -1) {
    const token = JSON.stringify([id, name, field, delta]);
    const entry = account.fields.get(token) ?? { active: 0, accepted: false, changed: adjust(scope, email, name, field, delta) };
    account.fields.set(token, entry);
    entry.active++;
    release.push(success => {
      entry.active--;
      entry.accepted ||= success;
      if (!entry.active && !entry.accepted) {
        if (entry.changed) adjust(scope, email, name, field, -delta);
        account.fields.delete(token);
      }
    });
  }
  const source = sourceFolder(message, folder);
  const unread = message.is_read === false;
  if (source && source !== 'all' && !(action === 'archive' && source === 'ARCHIVE')) {
    if (unread) reserve(source, 'unread');
    if (action !== 'read') reserve(source, 'total');
  }
  // Gmail removes an Inbox label. Only project a transfer to a distinct,
  // known archive mailbox. An overlapping read may settle in either order.
  const toArchive = action === 'archive' && source && source !== 'ARCHIVE' && source !== 'all'
    && (message.source === 'microsoft' || (message.source === 'imap' && !message.gm_thrid));
  if (toArchive) reserve('ARCHIVE', 'total', 1);
  if (unread && (toArchive || action === 'read')) {
    const transfer = account.transfers.get(id) ?? { reads: 0, archives: 0, counted: false };
    account.transfers.set(id, transfer);
    const operation = action === 'read' ? 'reads' : 'archives';
    function update(delta: number) {
      transfer[operation] += delta;
      const incoming = transfer.archives > 0 && transfer.reads === 0;
      if (incoming !== transfer.counted && adjust(scope, email, 'ARCHIVE', 'unread', incoming ? 1 : -1)) {
        transfer.counted = incoming;
      }
    }
    update(1);
    release.push(success => { if (!success) update(-1); });
  }
  // Graph /me/messages also includes Deleted Items. Archiving keeps mail
  // in All Mail, whereas IMAP trash moves it outside the aggregate.
  const inAll = message.source === 'microsoft' || (source !== 'TRASH' && source !== 'SPAM');
  if (action === 'read' && unread && inAll) reserve('all', 'unread');
  if (action === 'trash' && inAll && message.source !== 'microsoft') {
    reserve('all', 'total');
    if (unread) reserve('all', 'unread');
  }
  let success = false;
  try {
    const result = await request();
    success = true;
    return result;
  } finally {
    for (const finish of release) finish(success);
    account.active--;
    if (!account.active) {
      changes.delete(key);
      void refreshMailCounts(scope, email);
    }
  }
}

// A rejected move can reopen the same message before its read returns.
// Both reader instances must receive the result of that one provider write.
const pendingReads = new Map<string, Promise<unknown>>();

export function readMailOnce(
  email: string, message: Message, request: () => Promise<unknown>,
  folder: string | null | undefined, scope: RequestContext,
) {
  const key = hashKey([scope, mailMessageIdentity(message, email)]);
  const active = pendingReads.get(key);
  if (active) return active;
  const read = changeMailCounts(email, message, 'read', request, folder, scope)
    .finally(() => { pendingReads.delete(key); });
  pendingReads.set(key, read);
  return read;
}

// A slow trash confirmation can arrive after a later archive. Order undo
// actions by the gesture, not by the provider response. Never retain bodies.
let gesture = 0;
const started = new WeakMap<MailIdentityMessage, number>();
export function undoOrder(message?: MailIdentityMessage) {
  return (message && started.get(message)) ?? ++gesture;
}

const archiveCancelled = new Error('Archive cancelled');

export interface ArchiveDecision {
  readonly commit: () => void;
  readonly cancel: () => void;
}

// IMAP can assign a different UID during the move. Cancel the original
// operation while the page offers Undo instead of moving a stale UID back.
// A detached reader without an undo surface still commits immediately.
function archiveWindow(scope: string, request: () => Promise<unknown>) {
  let decision: Promise<unknown> | undefined;
  function hold(): ArchiveDecision | undefined {
    if (decision) return;
    let finish!: (cancelled: boolean) => void;
    decision = new Promise((resolve, reject) => {
      let open = true;
      finish = cancelled => {
        if (!open) return;
        open = false;
        if (cancelled || JSON.stringify(currentRequestContext()) !== scope) {
          reject(archiveCancelled);
          return;
        }
        try {
          resolve(request());
        } catch (error) {
          reject(error instanceof Error ? error : new Error('Archive request failed', { cause: error }));
        }
      };
    });
    return { commit: () => { finish(false); }, cancel: () => { finish(true); } };
  }
  return { hold, run: () => decision ?? request(), claimed: () => Boolean(decision) };
}

export interface MailRemoval {
  readonly batch?: ReadonlySet<string>;
  readonly holdArchive?: () => ArchiveDecision | undefined;
  readonly scope: string;
  readonly message: MailIdentityMessage;
}

type Listener = (removal: MailRemoval, status: 'pending' | 'confirmed' | 'failed') => void;
const listeners = new Set<Listener>();
const pending = new Map<string, MailRemoval>();

export function observeMailRemovals(listener: Listener) {
  listeners.add(listener);
  return () => { listeners.delete(listener); };
}

export function pendingRemovals(scope: string) {
  return [...pending.values()].filter(removal => removal.scope === scope);
}

export async function removeMail(
  email: string, message: Message, action: 'trash' | 'archive' | 'move', folder: string | null | undefined,
  request: () => Promise<unknown>, batch?: ReadonlySet<string>,
) {
  const context = currentRequestContext();
  const scope = JSON.stringify(context);
  const key = JSON.stringify([scope, mailMessageIdentity(message, email)]);
  if (pending.has(key)) return false;
  started.set(message, ++gesture);
  // A list may retain this identity until its next refresh. Do not retain the reader body.
  const { id, source, imap_uid, imap_folder, thread_id } = message;
  const archive = !batch && action === 'archive' ? archiveWindow(scope, request) : undefined;
  const removal: MailRemoval = {
    batch, holdArchive: archive?.hold, scope,
    // Batch requests settle per message. A sibling in the same thread may be refused.
    message: { id, source, imap_uid, imap_folder, thread_id: batch ? null : thread_id,
      account: message.account || message.account_email || email },
  };
  pending.set(key, removal);
  for (const listener of listeners) listener(removal, 'pending');
  let confirmed = false;
  try {
    await changeMailCounts(email, message, action, archive?.run ?? request, folder, context);
    confirmed = true;
    // The optimistic removal already advanced the selection and offered Undo.
    return !archive?.claimed() && JSON.stringify(currentRequestContext()) === scope;
  } catch (error) {
    if (error === archiveCancelled) return false;
    throw error;
  } finally {
    pending.delete(key);
    if (confirmed && JSON.stringify(currentRequestContext()) === scope) purgeMailListCacheMessages([removal.message]);
    for (const listener of listeners) listener(removal, confirmed ? 'confirmed' : 'failed');
  }
}
