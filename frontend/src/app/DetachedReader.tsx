import { lazy } from 'react';
import { PluginRoute } from '../shared/plugins/PluginGate';

const NewsReaderWindow = lazy(() => import('../features/reader').then(reader => reader.loadNewsReaderWindow()));
const MailReaderWindow = lazy(() => import('../features/mail').then(mail => mail.loadMailReaderWindow()));

export default function DetachedReader({ mail, token }: { readonly mail: boolean; readonly token: string }) {
  return (
    <PluginRoute pluginId={mail ? 'mail' : 'feeds-reader'}>
      {mail ? <MailReaderWindow token={token} /> : <NewsReaderWindow token={token} />}
    </PluginRoute>
  );
}
