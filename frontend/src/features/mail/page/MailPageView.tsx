import { MailOperations } from '../MailOperations';
import type { MailOperation } from '../useMailEditors';
import { MailPreload, useMailPreload } from '../components/useMailPreload';
import { mailWindow } from '../components/mailReadAhead';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { lazy, Suspense, useEffect, useLayoutEffect, useRef, useCallback, useMemo, useState, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';
import { Inbox, PanelLeft, TriangleAlert } from 'lucide-react';

import { AppHeader } from '../../../shared/ui/layout/AppHeader';
import { useCloseActiveSurface } from '../../../shared/platform/close-active-surface';
import type { MailViewerProps } from '../components/mailViewerTypes';
import MailList from '../components/MailList';
import MailSidebar from '../components/MailSidebar';
import { MailViewerEmpty } from '../components/MailViewerEmpty';
import type { MailView } from '../../../shared/api/mail';
import type { MailPageController } from './useMailPageController';
import { useRequestContext } from '../../../shared/hooks/useRequestContext';
import { createMailImageWarnings } from '../components/mailImagePolicy';
import { openMailReaderWindow, readerScope } from './mailWindowChannel';
import { isSameMailMessage, mailContentVersion, mailMessageIdentity } from '../mailIdentity';
import './MailPageView.css';
import type {
  MailAccount,
  MailComposeData,
  MailPageMessage,
} from './mailPageModel';

const MailComposer = lazy(() => import('../components/MailComposer'));
const importReader = () => import('../components/MailViewer');
let preparedReader: ComponentType<MailViewerProps> | undefined;
let pendingReader: ReturnType<typeof importReader> | undefined;
function loadReader() {
  pendingReader ??= importReader().then(module => {
    preparedReader = module.default;
    return module;
  }).catch((error: unknown) => {
    pendingReader = undefined;
    throw error;
  });
  return pendingReader;
}
const LazyReader = lazy(loadReader);

function MailViewer(props: MailViewerProps) {
  // A first render of React.lazy suspends even for a resolved import. Keep
  // the chosen component stable if the code finishes loading during a read.
  const [Reader] = useState(() => preparedReader ?? LazyReader);
  return <Reader {...props} />;
}

interface MailSidebarBoundaryProps {
  readonly hiddenAccounts?: readonly string[];
  readonly onToggleAccountVisibility?: (account: MailAccount) => void;
  readonly accounts: readonly MailAccount[];
  readonly activeCategory: string | null;
  readonly activeFolder: string | null;
  readonly activeTagId: string | null;
  readonly activeViewId?: string;
  readonly counts: MailPageController['counts'];
  readonly onCompose: () => void;
  readonly onSearch: (value: string) => void;
  readonly onSelectAccount: (account: MailAccount | null) => void;
  readonly onSelectCategory: (category: string) => void;
  readonly onSelectFolder: (folder: string) => void;
  readonly onSelectTag: (tagId: string | null) => void;
  readonly onSelectView: (view: MailView | null) => void;
  readonly selectedAccount: MailAccount | null;
}


interface MailComposerBoundaryProps extends MailComposeData {
  readonly background: boolean;
  readonly onOperation: (operation: MailOperation) => void;
  readonly account: MailAccount | null;
  readonly accounts: readonly MailAccount[];
  readonly onClose: () => void;
  readonly onDraftSaved: () => void;
  readonly onSent: () => void;
}


const TypedMailSidebar = MailSidebar as unknown as ComponentType<MailSidebarBoundaryProps>;
const TypedMailComposer = MailComposer as unknown as ComponentType<MailComposerBoundaryProps>;


interface MailPageViewProps {
  readonly controller: MailPageController;
}


export function MailPageView({ controller }: MailPageViewProps) {
  const { t } = useTranslation();
  const scope = useRequestContext();
  const warnings = useMemo(() => ({ scope: readerScope(scope), ...createMailImageWarnings() }), [scope]);
  const { setMessages, selectedMail } = controller;
  const receiveMessages = useCallback((messages: readonly MailPageMessage[]) => {
    warnings.remember(messages);
    setMessages(messages);
  }, [setMessages, warnings]);
  const latest = selectedMail && (controller.messages.find(row => isSameMailMessage(row, selectedMail)) ?? selectedMail);
  const selectedIdentity = controller.selectedMail ? mailMessageIdentity(controller.selectedMail) : undefined;
  const readerIdentity = selectedMail ? JSON.stringify([
    readerScope(scope), mailMessageIdentity(selectedMail, controller.selectedAccount?.email), mailContentVersion(selectedMail),
  ]) : undefined;
  const activeReader = useRef(readerIdentity);
  useLayoutEffect(() => { activeReader.current = readerIdentity; }, [readerIdentity]);
  const [readerRevision, setReaderRevision] = useState(0);
  const selectedIndex = selectedIdentity
    ? controller.messages.findIndex(row => mailMessageIdentity(row) === selectedIdentity)
    : -1;
  const selectedRow = controller.messages[selectedIndex];
  const nearbyMail = useMemo(() => mailWindow(controller.messages, selectedIndex), [controller.messages, selectedIndex]);
  const preload = useMailPreload(JSON.stringify([
    controller.activeFolder, controller.activeCategory, controller.activeTagId, controller.activeView?.id,
    controller.selectedAccount?.email, controller.visibleAccounts.map(account => account.email || account.username),
    controller.searchQuery, controller.isComposing,
  ]), warnings);
  const hasMessages = controller.messages.length > 0;
  useEffect(() => {
    // Warm the same lazy module without mounting the reader or selecting mail.
    // Leave failures to the normal loading boundary on an actual open.
    if (hasMessages) void loadReader().catch(() => undefined);
  }, [hasMessages]);
  const hasDetail = controller.selectedMail !== null || controller.isComposing;

  useCloseActiveSurface(() => {
    if (controller.isComposing || !controller.selectedMail) return false;
    controller.setSelectedMail(null);
    return true;
  }, !controller.isComposing && controller.selectedMail !== null);

  return (
    <div className="mail-page flex h-full min-h-0 flex-col overflow-hidden bg-[var(--bg-primary)]">
      <AppHeader icon={Inbox} title={t('sidebar.nav_mail', 'Mail')}>
        <button
          type="button"
          className="gnosi-icon-button min-[769px]:hidden"
          onClick={() => {
            controller.setShowMailboxSidebar((open) => !open);
          }}
          title={controller.showMailboxSidebar
            ? t('mail.hide_mailbox', 'Hide mailbox')
            : t('mail.show_mailbox', 'Show mailbox')}
          aria-label={controller.showMailboxSidebar
            ? t('mail.hide_mailbox', 'Hide mailbox')
            : t('mail.show_mailbox', 'Show mailbox')}
          aria-expanded={controller.showMailboxSidebar}
        >
          <PanelLeft size={18} />
        </button>
        {controller.countStatuses.some(account => account.status !== 'ready') && (
          <details className="relative">
            <summary className="gnosi-icon-button list-none text-[var(--status-warning)]" aria-label={t('mail.counts_partial')} title={t('mail.counts_partial')}>
              <TriangleAlert size={16} />
            </summary>
            <div
              role="status"
              data-mail-counts-status={controller.countStatuses.some(account => account.status === 'unavailable') ? 'unavailable' : 'pending'}
              className="absolute right-0 top-full z-[var(--z-popover)] mt-2 max-h-60 w-72 max-w-[80vw] overflow-auto rounded-xl border border-[var(--border-primary)] bg-[var(--bg-primary)] p-3 text-xs text-[var(--text-secondary)] shadow-lg [overflow-wrap:anywhere]"
            >
              <p>{t('mail.counts_partial', 'Folder counts are incomplete or awaiting an update.')}</p>
              <ul className="mt-1 flex flex-wrap gap-x-4 gap-y-1">
                {controller.countStatuses.filter(account => account.status !== 'ready').map(account => (
                  <li key={account.email} data-mail-count-account={account.email} data-count-state={account.status}>
                    {account.email}: {account.status === 'pending'
                      ? t('mail.counts_pending', 'Updating')
                      : t('mail.counts_unavailable', 'Unavailable')}
                    {account.hasPrevious && <> · {t('mail.counts_previous', 'Previous count retained')}</>}
                  </li>
                ))}
              </ul>
              {controller.countStatuses.some(account => account.status === 'unavailable') && (
                <button type="button" className="mt-1 font-semibold text-[var(--gnosi-blue)] hover:underline" onClick={controller.refreshCounts}>
                  {t('common.retry', 'Retry')}
                </button>
              )}
            </div>
          </details>
        )}
      </AppHeader>
      <MailOperations editors={controller.editors} />
      <MailPreload.Provider value={preload}>
      <div className="mail-workspace">
        {controller.isCompact && controller.showMailboxSidebar && (
          <button
            type="button"
            className="mail-workspace__backdrop"
            onClick={() => {
              controller.setShowMailboxSidebar(false);
            }}
            aria-label={t('common.close', 'Close')}
          />
        )}
        {controller.showMailboxSidebar && (
          <div className="mail-workspace__mailboxes">
            <TypedMailSidebar
              selectedAccount={controller.selectedAccount}
              onSelectAccount={controller.setSelectedAccount}
              accounts={controller.accounts}
              hiddenAccounts={controller.hiddenAccounts}
              onToggleAccountVisibility={controller.toggleAccountVisibility}
              activeFolder={controller.activeFolder}
              activeCategory={controller.activeCategory}
              activeViewId={controller.activeView?.id}
              activeTagId={controller.activeTagId}
              onSelectFolder={controller.handleSelectFolder}
              onSelectCategory={controller.handleSelectCategory}
              onSelectView={controller.handleSelectView}
              onSelectTag={controller.handleSelectTag}
              onCompose={controller.handleCompose}
              onSearch={controller.setSearchQuery}
              counts={controller.counts}
            />
          </div>
        )}

        <div className="mail-workspace__content">
          <div className={`mail-workspace__list ${hasDetail ? 'mail-workspace__list--with-detail' : ''}`}>
            <MailList
              key={JSON.stringify([controller.selectedAccount?.email, controller.visibleAccounts.map(account => account.email || account.username)])}
              account={controller.visibleAccounts.length > 0 ? controller.selectedAccount : null}
              accounts={controller.visibleAccounts}
              accountsLoading={controller.accountsLoading}
              folder={controller.activeFolder}
              category={controller.activeCategory}
              activeView={controller.activeView}
              activeTagId={controller.activeTagId}
              onSelectMail={controller.handleMailSelected}
              onOpenMail={(mail, listHidden) => {
                if (listHidden) controller.setSelectedMail(null);
                openMailReaderWindow(mail, controller.activeFolder, warnings, () => {
                  controller.handleMailRead(mail);
                  controller.refreshCounts();
                });
              }}
              selectedMailIdentity={selectedIdentity}
              isComposing={controller.isComposing}
              searchQuery={controller.searchQuery}
              onMessagesLoaded={receiveMessages}
              onMailRead={controller.handleMailRead}
              onCompose={controller.handleCompose}
              onBatchDone={controller.refreshCounts}
              showMailboxSidebar={controller.showMailboxSidebar}
              onToggleMailboxSidebar={() => {
                controller.setShowMailboxSidebar((open) => !open);
              }}
              removedMail={controller.removedMail}
              readMail={controller.readMail}
              listRefreshToken={controller.listRefreshToken}
              onRecordAction={controller.handleRecordAction}
            />
          </div>

          <div tabIndex={-1} className={`mail-workspace__detail ${hasDetail ? 'mail-workspace__detail--active' : ''}`}>
            <Suspense fallback={
              <div className="flex flex-1 flex-col items-center justify-center gap-3">
                <p role="status"><LoadingIndicator announce={false}>{t('mail.loading')}</LoadingIndicator></p>
                <button type="button" className="gnosi-btn gnosi-btn-secondary" onClick={() => {
                  if (controller.isComposing) controller.closeComposer();
                  else controller.setSelectedMail(null);
                }}>{t('common.close', 'Close')}</button>
              </div>
            }>
              {controller.editors.items.map(({ id, data, operation }) => (
                <div key={id} className={operation ? 'hidden' : 'contents'} inert={Boolean(operation)}>
                  <TypedMailComposer
                    background={Boolean(operation)}
                    onOperation={operation => { controller.editors.update(id, operation); }}
                    account={controller.identities.find(identity => identity.email && identity.email === data?.draftSender
                      && (identity.smtp_email || identity.email) === data.draftAccount)
                      ?? controller.identities.find(identity => identity.email && identity.email === data?.draftAccount)
                      ?? controller.selectedAccount}
                    accounts={controller.identities}
                    onClose={() => { controller.editors.close(id); }}
                    onSent={() => {
                      // The reader reopened during the countdown, before the reply existed.
                      if (data?.replyOrigin && data.replyOrigin === activeReader.current) {
                        setReaderRevision(value => value + 1);
                      }
                      controller.setListRefreshToken((current) => current + 1);
                      controller.refreshCounts();
                    }}
                    onDraftSaved={() => {
                      controller.refreshCounts();
                      controller.setListRefreshToken((current) => current + 1);
                    }}
                    {...(data ?? {})}
                  />
                </div>
              ))}
              {controller.isComposing ? null : controller.selectedMail ? (
              <MailViewer
                  key={readerRevision}
                  activeFolder={controller.activeFolder}
                  account={controller.selectedAccount}
                  mail={controller.selectedMail}
                  listStarred={selectedRow?.is_starred}
                  nearbyMail={nearbyMail}
                  warningsFor={warnings.forAccount}
                  latestMail={latest}
                  imageWarnings={warnings.forAccount(controller.selectedMail)}
                  onClose={() => {
                    controller.setSelectedMail(null);
                  }}
                  onMailRead={controller.handleMailRead}
                  onActionDone={controller.handleActionDone}
                  onMoved={controller.handleMailMoved}
                  onCompose={request => { controller.handleOpenComposer({
                    ...request, replyOrigin: request.mode === 'forward' ? undefined : readerIdentity,
                  }); }}
                />
              ) : <MailViewerEmpty />}
            </Suspense>
          </div>
        </div>
      </div>
      </MailPreload.Provider>
    </div>
  );
}
