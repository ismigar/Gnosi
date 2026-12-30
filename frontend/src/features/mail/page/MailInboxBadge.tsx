import { useMailInboxBadge } from './useMailInboxBadge';

export default function MailInboxBadge() {
  const unread = useMailInboxBadge(true);
  if (!unread) return null;
  return <span aria-hidden="true" className="app-sidebar__badge">{unread > 999 ? '999+' : unread}</span>;
}
