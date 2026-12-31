import { subscribeReaderKeys } from '../readerKeyboard';
import { Mail, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { MailTagsProvider } from '../hooks/useMailTags';
import { ContactPhotosProvider } from '../../../shared/ui/avatars/ContactPhotosProvider';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { MailViewerContent, MailViewerLoading } from '../components/MailViewerContent';
import { useMailViewerController } from '../components/useMailViewerController';
import { readerChannel, readerScope, type ReaderSelection } from './mailWindowChannel';

function closeReader() {
  if (window.electronAPI?.closeWindow) void window.electronAPI.closeWindow();
  else window.close();
}

function Message({ selection, onRead }: { readonly selection: ReaderSelection; readonly onRead: () => void }) {
  const controller = useMailViewerController({
    account: { email: selection.mail.account || selection.mail.account_email },
    activeFolder: selection.activeFolder, mail: selection.mail, onClose: closeReader, onMailRead: onRead,
    imageWarnings: selection.imageWarnings,
  });
  return controller.loading ? <MailViewerLoading controller={controller} /> : <MailViewerContent controller={controller} />;
}

export default function MailReaderWindow({ token }: { readonly token: string }) {
  const { t } = useTranslation();
  useEffect(() => subscribeReaderKeys(closeReader, true), []);
  const scope = readerScope(useRequestContext());
  const [reader, setReader] = useState<{ selection: ReaderSelection; onRead: () => void } | null>(null);
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    const channel = readerChannel(token);
    const timeout = setTimeout(() => { setExpired(true); }, 15_000);
    const stop = subscribeWindowEvent('pagehide', () => { channel.postMessage('closed'); });
    channel.onmessage = ({ data }: MessageEvent<ReaderSelection | Pick<ReaderSelection, 'scope' | 'imageWarnings'>>) => {
      if (data.scope !== scope) return;
      if (!('mail' in data)) {
        setReader(current => current?.selection.scope === scope
          ? { ...current, selection: { ...current.selection, imageWarnings: data.imageWarnings } } : current);
        return;
      }
      if (!data.mail.id) return;
      clearTimeout(timeout);
      setReader({ selection: data, onRead: () => { channel.postMessage('read'); } });
    };
    channel.postMessage('ready');
    return () => { clearTimeout(timeout); stop(); channel.close(); };
  }, [scope, token]);

  return (
    <main className="flex h-screen flex-col overflow-hidden bg-[var(--bg-primary)] text-[var(--text-primary)]">
      <header className="flex items-center gap-2 border-b border-[var(--border-primary)] px-5 py-3">
        <Mail size={18} /> <span className="flex-1 font-semibold">{t('sidebar.nav_mail')}</span>
        <button type="button" className="gnosi-icon-button" aria-label={t('common.close')} onClick={closeReader}><X size={18} /></button>
      </header>
      {reader?.selection.scope === scope
        ? (
          <MailTagsProvider key={scope}>
            <ContactPhotosProvider>
              <Message selection={reader.selection} onRead={reader.onRead} />
            </ContactPhotosProvider>
          </MailTagsProvider>
        )
        : expired || reader ? <p className="p-6" role="alert">{t('mail.reader_message_error')}</p>
          : <LoadingIndicator className="m-auto">{t('mail.loading')}</LoadingIndicator>}
    </main>
  );
}
