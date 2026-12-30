import {
  Archive,
  FolderInput,
  Paperclip,
  Star,
  Tag,
  Trash2,
} from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { ContactAvatar } from '../../../../shared/ui/avatars/ContactAvatar';

import MailTagPicker, { TagPill } from '../MailTagPicker';
import {
  cleanMailSender,
  formatMailListTimestamp,
  mailListMessageIdentity,
  setMailTagsByIdentity,
} from './mailListModel';
import type { MailListMessage } from './mailListTypes';
import type { MailListController } from './useMailListController';
import type { MailMessagePreviewController } from './useMailMessagePreview';
import './MailMessageRow.css';


interface MailMessageRowProps {
  readonly accountEmail?: string | null;
  readonly controller: MailListController;
  readonly index: number;
  readonly isComposing: boolean;
  readonly message: MailListMessage;
  readonly messagePreview: MailMessagePreviewController;
  readonly selectedMailIdentity?: string;
}


export function MailMessageRow({
  accountEmail,
  controller,
  index,
  isComposing,
  message,
  messagePreview,
  selectedMailIdentity,
}: MailMessageRowProps) {
  const { t } = useTranslation();
  const messageIdentity = mailListMessageIdentity(message);
  const isFocused = controller.focusedIndex === index;
  const isSelected = controller.selectedIds.has(messageIdentity);
  const unread = message.thread_unread ?? (message.is_read ? 0 : 1);
  const showSnippet = controller.effectiveConfig.showSnippet && Boolean(message.snippet);
  const assignedTagIds = controller.messageTags[messageIdentity] ?? [];

  return (
    <div
      data-mail-index={index}
      tabIndex={-1}
      onClick={(event) => {
        event.currentTarget.focus({ preventScroll: true });
        messagePreview.close();
        controller.onSelectMail(message);
      }}
      // A pane closing under a stationary pointer also fires mouseenter.
      // Only real movement should request a preview and take keyboard focus.
      onMouseMove={(event) => {
        messagePreview.openHover(message, event.currentTarget.getBoundingClientRect());
      }}
      onMouseLeave={messagePreview.scheduleClose}
      onContextMenu={(event) => {
        event.preventDefault();
        controller.setContextMenu({
          message,
          x: event.clientX,
          y: event.clientY,
        });
      }}
      className={`group px-4 py-2 cursor-pointer border-b border-[var(--border-primary)] transition-colors
        ${isFocused ? 'ring-1 ring-inset ring-[var(--gnosi-blue)]' : ''}
        ${selectedMailIdentity === messageIdentity || isSelected ? 'bg-[var(--mail-row-selected)]' : isFocused ? 'bg-[var(--bg-secondary)]' : 'hover:bg-[var(--bg-secondary)]'}`}
    >
      <div className="mail-message-row items-center">
        <div className="grid place-items-center">
          <input
            type="checkbox"
            checked={isSelected}
            onChange={(event) => {
              controller.toggleSelect(event, message);
            }}
            onClick={(event) => {
              event.stopPropagation();
            }}
            aria-label={t('mail.select_message', 'Select message {{subject}}', {
              subject: message.subject || t('common.untitled'),
            })}
            aria-description={unread ? t('home_canvas.apps.mail.count', { count: unread }) : undefined}
            className={`peer col-start-1 row-start-1 w-4 h-4 rounded border-[var(--border-primary)] text-[var(--gnosi-blue)] focus:ring-[var(--gnosi-blue)] transition-opacity ${isSelected || isFocused ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus:opacity-100'}`}
          />
          {unread > 0 && !isSelected && !isFocused && (
            <span aria-hidden="true" className="pointer-events-none col-start-1 row-start-1 w-1.5 h-1.5 rounded-full bg-[var(--gnosi-action-bg)] group-hover:hidden peer-focus:hidden" />
          )}
        </div>
        <ContactAvatar name={cleanMailSender(message.sender)} email={message.sender} size={28} />
        <div className="flex items-center gap-2 min-w-0">
          <span className={`text-[13.5px] truncate ${unread ? 'font-bold text-[var(--text-primary)]' : 'text-[var(--text-secondary)]'}`}>
            {message.thread_senders && message.thread_senders.length > 1
              ? `${message.thread_senders.slice(0, 2).join(', ')}${message.thread_senders.length > 2 ? '…' : ''}`
              : cleanMailSender(message.sender) || t('mail.unknown_sender', 'Unknown')}
          </span>
          {(message.thread_count ?? 0) > 1 && (
            <span className="shrink-0 text-[11px] font-bold text-[var(--text-secondary)] bg-[var(--bg-secondary)] rounded px-1 py-0.5 leading-none">
              {message.thread_count}
            </span>
          )}
        </div>

        <div className="mail-message-row__content flex items-center gap-2 min-w-0">
          <div className="flex-1 flex items-center gap-2 min-w-0">
            <span className={`mail-message-row__subject text-[13.5px] text-[var(--text-primary)] truncate shrink-0 ${showSnippet ? 'max-w-[70%]' : 'max-w-full'} ${unread ? 'font-bold' : ''}`}>
              {message.subject || `(${t('common.untitled')})`}
            </span>
            {showSnippet && (
              <span className="mail-message-row__preview min-w-0 flex-1">
                <span className="block truncate text-[13px] text-[var(--text-secondary)]">{message.snippet}</span>
              </span>
            )}
          </div>

          {assignedTagIds.length > 0 && (
            <div className="flex items-center gap-1 shrink-0 max-w-[min(140px,35%)] overflow-hidden">
              {assignedTagIds.slice(0, 2).map((tagId) => {
                const tag = controller.tags.find((candidate) => candidate.id === tagId);
                return tag ? <TagPill key={tagId} tag={tag} /> : null;
              })}
              {assignedTagIds.length > 2 && (
                <span style={{ color: 'var(--text-secondary)', fontSize: 10 }}>
                  +{assignedTagIds.length - 2}
                </span>
              )}
            </div>
          )}
        </div>

        <div className="mail-message-row__meta relative flex items-center gap-1">
          {message.has_attachments && (
            <Paperclip size={14} className="text-[var(--text-secondary)]" />
          )}
          <div className={selectedMailIdentity || isComposing ? 'hidden' : 'mail-message-row__actions flex items-center gap-0.5'}>
            <button
              title={message.is_starred
                ? t('mail.unstar', 'Remove star')
                : t('mail.star_action', 'Mark as starred')}
              className="p-1.5 hover:bg-[var(--bg-tertiary)] rounded text-[var(--text-secondary)] hover:text-[var(--status-warning)] transition-colors"
              onClick={(event) => {
                void controller.handleInlineAction(event, 'star', message);
              }}
            >
              <Star
                size={15}
                fill={message.is_starred ? 'currentColor' : 'none'}
                className={message.is_starred ? 'text-[var(--status-warning)]' : ''}
              />
            </button>
            <button
              title={t('mail.archive_action', 'Archive')}
              className="p-1.5 hover:bg-[var(--bg-tertiary)] rounded text-[var(--text-secondary)] transition-colors"
              onClick={(event) => {
                void controller.handleInlineAction(event, 'archive', message);
              }}
            >
              <Archive size={15} />
            </button>
            <button
              title={t('mail.move_to_folder_title', 'Move to folder')}
              className="p-1.5 hover:bg-[var(--bg-tertiary)] rounded text-[var(--text-secondary)] transition-colors"
              onClick={(event) => {
                void controller.handleInlineMoveOpen(event, message);
              }}
            >
              <FolderInput size={15} />
            </button>
            <button
              title={t('mail.delete_action', 'Delete')}
              className="p-1.5 hover:bg-[var(--bg-tertiary)] rounded text-[var(--text-secondary)] hover:text-[var(--status-error)] transition-colors"
              onClick={(event) => {
                void controller.handleInlineAction(event, 'trash', message);
              }}
            >
              <Trash2 size={15} />
            </button>
            <button
              title={t('mail.labels', 'Labels')}
              className={`p-1.5 rounded transition-colors ${controller.inlineTagPicker?.msgId === messageIdentity ? 'text-[var(--gnosi-blue)]' : 'text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)]'}`}
              onClick={(event) => {
                event.stopPropagation();
                const rect = event.currentTarget.getBoundingClientRect();
                controller.setInlineTagPicker((current) => (
                  current?.msgId === messageIdentity
                    ? null
                    : { msgId: messageIdentity, rect }
                ));
              }}
            >
              <Tag size={15} />
            </button>
          </div>
          {controller.inlineTagPicker?.msgId === messageIdentity && (
            <MailTagPicker
              tags={controller.tags}
              selectedTagIds={assignedTagIds}
              anchorRect={controller.inlineTagPicker.rect}
              onClose={() => {
                controller.setInlineTagPicker(null);
              }}
              onToggleTag={async (tagId) => {
                const next = assignedTagIds.includes(tagId)
                  ? assignedTagIds.filter((id) => id !== tagId)
                  : [...assignedTagIds, tagId];
                controller.setMessageTags((previous) => (
                  setMailTagsByIdentity(previous, message, next)
                ));
                const saved = await controller.saveMessageTags(message, next, {
                  account_email: accountEmail || message.account || '',
                  date: message.date,
                  sender: message.sender,
                  subject: message.subject,
                }).catch(() => null);
                if (saved) {
                  controller.setMessageTags((previous) => (
                    setMailTagsByIdentity(previous, message, saved.tag_ids)
                  ));
                }
              }}
              onCreateTag={async (input) => {
                await controller.createTag(input);
              }}
              onDeleteTag={async (id) => {
                await controller.deleteTag(id);
                controller.setMessageTags((previous) => Object.fromEntries(
                  Object.entries(previous).map(([messageId, tagIds]) => [
                    messageId,
                    tagIds.filter((tagId) => tagId !== id),
                  ]),
                ));
              }}
            />
          )}
          {message.is_starred && (
            <Star aria-hidden="true" className="mail-message-row__star shrink-0 text-[var(--status-warning)]" fill="currentColor" size={14} />
          )}
          {controller.effectiveConfig.showTimestamp && (
            <span className="text-[12px] font-medium text-[var(--text-secondary)] whitespace-nowrap text-end">
              {formatMailListTimestamp(message.timestamp)}
            </span>
          )}
        </div>
      </div>
    </div>
  );
}
