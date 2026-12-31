import { useLayoutEffect } from 'react';
import { useMailInboxBadge } from './useMailInboxBadge';

export default function MailInboxBadge({ onChange }: { readonly onChange: (count: number | undefined) => void }) {
  const unread = useMailInboxBadge(true);
  useLayoutEffect(() => { onChange(unread); }, [onChange, unread]);
  if (!unread) return null;
  return <span aria-hidden="true" className="app-sidebar__badge">{unread > 999 ? '999+' : unread}</span>;
}
