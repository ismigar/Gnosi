import { lazy } from 'react';
export { prepareInbox } from './startupInbox';

export const loadMailReaderWindow = () => import('./page/MailReaderWindow');
export const MailPage = lazy(() => import('./MailPage'));
export const loadMailInboxBadge = () => import('./page/MailInboxBadge');
export const ContactMailComposer = lazy(() => import('./ContactMailComposer'));
