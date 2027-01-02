import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { createPortal } from 'react-dom';
import type { ReactNode } from 'react';
import { MailReaderActions } from './MailReaderActions';
import './mailToolbar.css';
import {
  Archive,
  Clock,
  ExternalLink,
  FolderInput,
  Forward,
  Reply,
  ReplyAll,
  ShieldAlert,
  Sparkles,
  Star,
  Tag,
  Trash2,
  X,
} from 'lucide-react';

import MailTagPicker from './MailTagPicker';
import { MailFolderPopup, MailPopup } from './MailPopup';
import type { MailViewerController } from './useMailViewerController';


interface MailViewerToolbarProps {
  readonly controller: MailViewerController;
}


function ToolbarButton({
  children,
  className = '',
  disabled = false,
  onClick,
  title,
}: {
  readonly children: ReactNode;
  readonly className?: string;
  readonly disabled?: boolean;
  readonly onClick: () => void;
  readonly title: string;
}) {
  return (
    <button
      className={`p-2 hover:bg-[var(--bg-secondary)] rounded-xl text-[var(--text-secondary)] transition-all disabled:cursor-not-allowed disabled:opacity-50 ${className}`}
      aria-label={title}
      disabled={disabled}
      onClick={onClick}
      title={title}
      type="button"
    >
      {children}
    </button>
  );
}


export function MailViewerToolbar({ controller }: MailViewerToolbarProps) {
  const { t } = controller;
  const popupAnchor = (button: HTMLButtonElement): DOMRect => {
    const more = button.closest('.mail-reader__disclosure')?.querySelector<HTMLButtonElement>('.mail-reader__more');
    const anchor = more ?? button;
    anchor.focus({ preventScroll: true });
    return anchor.getBoundingClientRect();
  };
  const spamLabel = controller.spam ? t('mail.unmark_spam_title', 'Not spam (Move to inbox)') : t('mail.mark_spam_title', 'Mark as spam');
  return (
    <div className="mail-reader__bar shrink-0 h-14 border-b border-[var(--border-primary)] flex items-center bg-[var(--bg-primary)]/80 backdrop-blur-xl sticky top-0 z-20">
      <div className="mail-reader__main flex-1 flex items-center">
        <ToolbarButton onClick={() => { controller.compose('reply'); }} title={t('mail.reply_title')}><Reply size={16} /></ToolbarButton>
        <ToolbarButton onClick={() => { controller.compose('reply_all'); }} title={t('mail.reply_all_title')}><ReplyAll size={16} /></ToolbarButton>
        <ToolbarButton onClick={() => { controller.compose('forward'); }} title={t('mail.forward_title')}><Forward size={16} /></ToolbarButton>
        <div aria-hidden="true" className="w-px h-5 bg-[var(--border-primary)] mx-1" />
        <ToolbarButton onClick={controller.archive} title={t('mail.archive_action')}><Archive size={16} /></ToolbarButton>

        <MailReaderActions>
          <button
            className="p-2 hover:bg-[var(--sidebar-item-active)] rounded-xl text-[var(--text-secondary)] hover:text-[var(--gnosi-blue)] transition-all flex items-center gap-2 text-sm font-medium"
            onClick={() => { void controller.addToVault(); }}
            disabled={controller.busy('vault')} aria-busy={controller.busy('vault')}
            aria-label={t('mail.add_to_vault')}
            title={t('mail.add_to_vault')}
            type="button"
          >
            {controller.busy('vault') ? <BusySpinner /> : <ExternalLink size={16} />}
            <span className="mail-reader__vault-label">{t('mail.add_to_vault')}</span>
          </button>
          <ToolbarButton
            className="hover:text-amber-500"
            disabled={controller.analyzing || !controller.canAnalyze}
            onClick={controller.analyzeMessage}
            title={controller.t('mail.smart_analysis', 'Smart analysis')}
          >
            {controller.analyzing
              ? <BusySpinner />
              : <Sparkles size={16} />}
          </ToolbarButton>

          <div className="relative">
            <button
              className={`p-2 rounded-xl transition-all flex items-center gap-1.5 ${controller.activeTagIds.length > 0 ? 'text-[var(--gnosi-blue)] bg-[var(--sidebar-item-active)]' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
              onClick={(event) => {
                controller.setTagPickerAnchor(popupAnchor(event.currentTarget));
                controller.setShowTagPicker(!controller.showTagPicker);
              }}
              aria-label={t('mail.labels', 'Labels')}
              title={t('mail.labels', 'Labels')}
              type="button"
            >
              <Tag size={16} />
              {controller.activeTagIds.length > 0 && <span className="mail-reader__tag-count text-[11px] font-bold">{controller.activeTagIds.length}</span>}
            </button>
            {controller.showTagPicker && (
              <MailTagPicker
                anchorRect={controller.tagPickerAnchor}
                onClose={() => { controller.setShowTagPicker(false); }}
                onCreateTag={controller.mailTags.createTag}
                onDeleteTag={controller.deleteTag}
                onToggleTag={controller.toggleTag}
                selectedTagIds={controller.activeTagIds}
                tags={controller.mailTags.tags}
              />
            )}
          </div>

          <div className="relative">
            <button
              className="p-2 hover:bg-[var(--bg-secondary)] rounded-xl text-[var(--text-secondary)] transition-all"
              disabled={controller.moving || controller.markingSpam}
              onClick={(event) => { controller.openMove(popupAnchor(event.currentTarget)); }}
              aria-label={t('mail.move_to_folder_title', 'Move to folder')}
              title={t('mail.move_to_folder_title', 'Move to folder')}
              type="button"
            >
              {controller.moving ? <BusySpinner /> : <FolderInput size={16} />}
            </button>
            {controller.showMove && createPortal((
              <MailFolderPopup
                current={controller.mailData?.imap_folder}
                email={controller.effectiveEmail}
                onClose={controller.closeMove}
                onMove={controller.moveToFolder}
                position={controller.moveMenuPos}
              />
            ), document.body)}
          </div>

          <div className="relative">
            <button
              className="p-2 hover:bg-[var(--bg-secondary)] rounded-xl text-[var(--text-secondary)] transition-all flex items-center gap-1"
              onClick={(event) => {
                const rect = popupAnchor(event.currentTarget);
                controller.setSnoozeMenuPos({ x: Math.max(12, Math.min(rect.left, window.innerWidth - 258)), y: Math.max(8, Math.min(rect.bottom + 4, window.innerHeight - 184)) });
                controller.setShowSnooze(!controller.showSnooze);
              }}
              disabled={controller.busy('snooze')} aria-busy={controller.busy('snooze')}
              aria-label={t('mail.snooze')}
              title={t('mail.snooze')}
              type="button"
            >{controller.busy('snooze') ? <BusySpinner /> : <Clock size={16} />}</button>
            {controller.showSnooze && createPortal((
              <MailPopup
                className="mail-reader__popup"
                label={t('mail.snooze')}
                onClose={() => { controller.setShowSnooze(false); }}
                style={{ left: controller.snoozeMenuPos.x, top: controller.snoozeMenuPos.y }}
              >
                {(['1h', 'tomorrow', 'next_week'] as const).map((option) => (
                  <button className="mail-popup__row" key={option} onClick={() => { void controller.snooze(option); }} type="button">
                    {t(`mail.snooze_${option}`)}
                  </button>
                ))}
              </MailPopup>
            ), document.body)}
          </div>

          <ToolbarButton className="hover:text-[var(--status-error)]" disabled={controller.busy('draft')} onClick={controller.remove} title={t('mail.delete_action')}>{controller.busy('draft') ? <BusySpinner /> : <Trash2 size={16} />}</ToolbarButton>
          <button className={`p-2 rounded-xl transition-all flex items-center gap-2 text-sm font-medium ${controller.spam ? 'bg-amber-100 text-amber-700 hover:bg-amber-200' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] hover:text-amber-600'}`} disabled={controller.moving || controller.markingSpam} onClick={() => { void controller.toggleSpam(); }} aria-label={spamLabel} title={spamLabel} type="button">{controller.markingSpam ? <BusySpinner /> : <ShieldAlert fill={controller.spam ? 'currentColor' : 'none'} size={16} />}</button>
        </MailReaderActions>
      </div>
      <div className="mail-reader__end flex items-center shrink-0 border-l border-[var(--border-primary)]">
        <button
          aria-pressed={controller.isStarred}
          className={`p-2 rounded-xl transition-all ${controller.isStarred ? 'text-[var(--status-warning)] bg-[var(--bg-secondary)]' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]'}`}
          disabled={controller.starring}
          onClick={controller.toggleStar}
          aria-label={controller.isStarred ? t('mail.unstar') : t('mail.star_action')}
          title={controller.isStarred ? t('mail.unstar') : t('mail.star_action')}
          type="button"
        >
          <Star fill={controller.isStarred ? 'currentColor' : 'none'} size={16} />
        </button>
        <ToolbarButton className="active:scale-90" onClick={() => { controller.onClose?.(); }} title={t('common.close')}><X size={16} /></ToolbarButton>
      </div>
    </div>
  );
}
