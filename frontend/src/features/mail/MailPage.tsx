import { notificationLink, type MailNotificationLink } from '../../shared/notifications/notificationLink';
import { useRequestContext } from '../../shared/hooks/useRequestContext';
import { ContactPhotosProvider } from '../../shared/ui/avatars/ContactPhotosProvider';

import { MailTagsProvider } from './hooks/useMailTags';
import { MailPageView } from './page/MailPageView';
import { useMailPageController } from './page/useMailPageController';


interface MailPageProps { readonly notification?: MailNotificationLink }

function MailPageInner({ notification }: MailPageProps) {
  const controller = useMailPageController(notification);
  return <MailPageView controller={controller} />;
}


export default function MailPage({ navigationState }: { readonly navigationState?: unknown }) {
  const link = notificationLink(navigationState);
  const scope = useRequestContext();
  return (
    <MailTagsProvider key={JSON.stringify(scope)}>
      <ContactPhotosProvider>
        <MailPageInner notification={link?.view === 'mail' ? link : undefined} />
      </ContactPhotosProvider>
    </MailTagsProvider>
  );
}
