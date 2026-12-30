function field(record: object, key: string): string | undefined {
  const value: unknown = Reflect.get(record, key);
  return typeof value === 'string' ? value.trim() || undefined : undefined;
}

/** Only an in-app click can select a message. Keep identifiers out of browser URLs. */
export function notificationLink(state: unknown) {
  if (!state || typeof state !== 'object' || !('notification' in state)) return;
  const target = state.notification;
  if (!target || typeof target !== 'object') return;
  const view = field(target, 'view');
  const account = field(target, 'account');
  if (view === 'mail' && account) {
    const uid = field(target, 'imap_uid');
    if (!uid || !/^[1-9]\d{0,9}$/u.test(uid) || Number(uid) > 0xffffffff) return;
    const generation = field(target, 'uidvalidity');
    const internetId = field(target, 'internet_message_id');
    if (!generation && !internetId) return;
    return { view, account, uid, generation, internetId } as const;
  }
}

export type MailNotificationLink = Extract<ReturnType<typeof notificationLink>, { view: 'mail' }>;
