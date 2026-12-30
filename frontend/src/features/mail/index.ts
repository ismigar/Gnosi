import { lazy } from 'react';

export const loadMailReaderWindow = () => import('./page/MailReaderWindow');
export const MailPage = lazy(() => import('./MailPage'));
export const loadMailInboxBadge = () => import('./page/MailInboxBadge');
