import type { Dispatch, SetStateAction } from 'react';
import type { TFunction } from 'i18next';

import { mailListMessageIdentity } from './mailListModel';
import type { MailAccount, MailListMessage, MailUndoExtra } from './mailListTypes';

export interface UseMailListActionsOptions {
  readonly account: MailAccount | null;
  readonly clearCurrentMemoryCache: () => void;
  readonly emails: readonly string[];
  readonly enabledAccounts: readonly MailAccount[];
  readonly fetchMessages: (options?: { readonly force?: boolean }) => void;
  readonly folder: string | null;
  readonly messages: readonly MailListMessage[];
  readonly onBatchDone?: () => void;
  readonly onRecordAction?: (
    type: string,
    mailId: string,
    email: string,
    extra?: MailUndoExtra,
    mail?: MailListMessage,
  ) => void;
  readonly purgeMessagesFromCaches: (messages: readonly MailListMessage[]) => void;
  readonly selectedIds: ReadonlySet<string>;
  readonly setLoading: Dispatch<SetStateAction<boolean>>;
  readonly setMessages: Dispatch<SetStateAction<MailListMessage[]>>;
  readonly setSelectedIds: Dispatch<SetStateAction<Set<string>>>;
  readonly t: TFunction;
}


interface EmailIdGroup {
  readonly email: string;
  readonly messages: MailListMessage[];
}


export interface ActionResult {
  readonly identities: readonly string[];
  readonly ok: boolean;
}


export function errorMessage(error: unknown): string | null {
  return error instanceof Error ? error.message : null;
}


export function messageEmail(message: MailListMessage): string {
  return message.account_email || message.account || '';
}


export function groupMessageIdsByEmail(
  messages: readonly MailListMessage[],
): EmailIdGroup[] {
  const groups: Record<string, EmailIdGroup> = {};
  messages.forEach((message) => {
    const email = messageEmail(message);
    if (!email) return;
    (groups[email] ??= { email, messages: [] }).messages.push(message);
  });
  return Object.values(groups);
}


export function selectedMessages(
  messages: readonly MailListMessage[],
  identities: ReadonlySet<string>,
): MailListMessage[] {
  return messages.filter((message) => identities.has(mailListMessageIdentity(message)));
}
