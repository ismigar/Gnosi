import { lazy } from 'react';
export { prepareInbox } from './startupInbox';

export const loadMailReaderWindow = () => import('./page/MailReaderWindow');
export const MailPage = lazy(() => import('./MailPage'));
export { useMailInboxBadge } from './page/useMailInboxBadge';
export const ContactMailComposer = lazy(() => import('./ContactMailComposer'));
export { MailOperations } from './MailOperations';
export { useMailEditors } from './useMailEditors';
