import { RefreshButton } from '../../../../shared/ui/actions/RefreshButton';
import {
  CircleDot,
  PanelLeft,
  Trash2,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';

import type { MailView } from '../../../../shared/api/mail';
import { MailComposeButton } from '../MailComposeButton';
import type { MailListController } from './useMailListController';


interface MailListHeaderProps {
  readonly activeView: MailView | null;
  readonly controller: MailListController;
  readonly folder: string | null;
  readonly onCompose?: () => void;
  readonly onToggleMailboxSidebar: () => void;
  readonly showMailboxSidebar: boolean;
}


export function MailListHeader({
  activeView,
  controller,
  folder,
  onCompose,
  onToggleMailboxSidebar,
  showMailboxSidebar,
}: MailListHeaderProps) {
  const { t } = useTranslation();

  return (
    <div className="mail-list-header px-4 py-4 flex items-center justify-between border-b border-[var(--border-primary)] min-h-[72px] gap-2">
      <button
        onClick={onToggleMailboxSidebar}
        title={showMailboxSidebar
          ? t('mail.hide_mailbox', 'Hide mailbox')
          : t('mail.show_mailbox', 'Show mailbox')}
        aria-label={showMailboxSidebar
          ? t('mail.hide_mailbox', 'Hide mailbox')
          : t('mail.show_mailbox', 'Show mailbox')}
        className="hidden p-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-secondary)] rounded-lg transition-colors shrink-0 min-[769px]:inline-flex"
      >
        <PanelLeft size={16} />
      </button>
      <div className="flex items-center gap-3 min-w-0 flex-1">
        <h2 className="text-xl font-bold text-[var(--text-primary)] tracking-tight truncate">
          {activeView ? activeView.name : t(`mail.${controller.folderTitleKey}`)}
        </h2>
        {Boolean(activeView?.filters.length) && (
          <span className="shrink-0 px-2 py-0.5 bg-[var(--sidebar-item-active)] text-[var(--gnosi-blue)] text-[11px] font-bold rounded-full">
            {activeView?.filters.length} filtre{activeView?.filters.length === 1 ? '' : 's'}
          </span>
        )}
      </div>
      <div className="flex items-center gap-1">
        {controller.selectedIds.size === 0 && (folder?.toUpperCase() === 'TRASH'
          || folder?.toUpperCase() === 'SPAM') && (
          <button
            onClick={controller.handleEmptyFolder}
            className="p-2 text-[var(--status-error)] hover:bg-[var(--status-error)]/10 rounded-xl transition-all"
            title={folder.toUpperCase() === 'TRASH'
              ? t('mail.empty_trash_tooltip', 'Empty trash')
              : t('mail.empty_junk_tooltip', 'Empty junk')}
          >
            <Trash2 size={16} />
          </button>
        )}
        <button
          onClick={() => {
            controller.setUnreadOnly(!controller.unreadOnly);
          }}
          className={`p-2 rounded-xl transition-all ${controller.unreadOnly ? 'bg-[var(--gnosi-action-bg)] text-white shadow-lg' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
          title={controller.unreadOnly
            ? t('mail.show_all', 'Show all')
            : t('mail.filter_unread', 'Filter unread')}
        >
          <CircleDot
            size={16}
            fill={controller.unreadOnly ? 'currentColor' : 'none'}
          />
        </button>
        <div className="w-px h-4 bg-[var(--border-primary)] mx-1" />
        <RefreshButton label={t('common.refresh')} loading={controller.loading || controller.syncing} onClick={() => { controller.fetchMessages({ force: true }); }} />
      </div>
      {!showMailboxSidebar && onCompose && <MailComposeButton onCompose={onCompose} />}
    </div>
  );
}
