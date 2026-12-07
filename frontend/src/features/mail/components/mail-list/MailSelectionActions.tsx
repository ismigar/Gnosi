import { Archive, CheckCircle2, CheckSquare, FolderInput, Tag, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { SelectionActionButton, SelectionActionsBar } from '../../../../shared/ui/actions/SelectionActionsBar';
import MailTagPicker from '../MailTagPicker';
import { mailListMessageIdentity, setMailTagsByIdentity } from './mailListModel';
import type { MailAccount } from './mailListTypes';
import type { MailListController } from './useMailListController';

interface MailSelectionActionsProps {
  readonly account: MailAccount | null;
  readonly controller: MailListController;
}

export function MailSelectionActions({ account, controller }: MailSelectionActionsProps) {
  const { t } = useTranslation();
  const count = controller.selectedIds.size;
  if (count === 0) return null;
  return (
    <SelectionActionsBar count={count} onClearSelection={() => {
      controller.setInlineTagPicker(null);
      controller.setBatchMoveMenu(null);
      controller.setSelectedIds(new Set());
    }}>
      {count < controller.messages.length && <SelectionActionButton
        onClick={controller.selectAll}
        title={t('bulk_actions.select_all_title', 'Select all')}
      ><CheckSquare aria-hidden="true" size={14} />{t('bulk_actions.select_all_count', { count: controller.messages.length })}</SelectionActionButton>}
      <SelectionActionButton
        onClick={() => {
          controller.handleBatchActionWithConfirm('archive');
        }}
        title={t('mail.archive_selected', 'Archive selected')}
      >
        <Archive aria-hidden="true" size={14} />
      </SelectionActionButton>
      <SelectionActionButton
        onClick={() => {
          controller.handleBatchActionWithConfirm('trash');
        }}
        title={t('mail.delete_selected', 'Delete selected')}
        variant="danger"
      >
        <Trash2 aria-hidden="true" size={14} />
      </SelectionActionButton>
      <SelectionActionButton
        onClick={(event) => {
          void controller.handleBatchMoveOpen(event);
        }}
        title={t('mail.move_to_folder_title', 'Move to folder')}
      >
        <FolderInput aria-hidden="true" size={14} />
      </SelectionActionButton>
      <SelectionActionButton
        onClick={() => {
          void controller.handleBatchAction('read');
        }}
        title={t('mail.mark_read', 'Mark as read')}
      >
        <CheckCircle2 aria-hidden="true" size={14} />
      </SelectionActionButton>
      <div>
        <SelectionActionButton
          aria-expanded={controller.inlineTagPicker?.msgId === '__batch__'}
          title={t('mail.assign_tag', 'Assign tag')}
          onClick={(event) => {
            const rect = event.currentTarget.getBoundingClientRect();
            controller.setInlineTagPicker((current) => (
              current?.msgId === '__batch__'
                ? null
                : { msgId: '__batch__', rect }
            ));
          }}
        >
          <Tag aria-hidden="true" size={14} />
        </SelectionActionButton>
        {controller.inlineTagPicker?.msgId === '__batch__' && (
          <MailTagPicker
            tags={controller.tags}
            selectedTagIds={[]}
            anchorRect={controller.inlineTagPicker.rect}
            onClose={() => {
              controller.setInlineTagPicker(null);
            }}
            onToggleTag={async (tagId) => {
              await Promise.all([...controller.selectedIds].map(async (identity) => {
                const message = controller.messages.find(
                  (candidate) => mailListMessageIdentity(candidate) === identity,
                );
                if (!message) return;
                const current = controller.messageTags[identity] ?? [];
                const next = current.includes(tagId)
                  ? current.filter((id) => id !== tagId)
                  : [...current, tagId];
                const saved = await controller.saveMessageTags(message, next, {
                  account_email: account?.email || message.account || '',
                  date: message.date || '',
                  sender: message.sender || '',
                  subject: message.subject || '',
                }).catch(() => null);
                controller.setMessageTags((previous) => (
                  setMailTagsByIdentity(
                    previous,
                    message,
                    saved?.tag_ids ?? next,
                  )
                ));
              }));
            }}
            onCreateTag={async (input) => {
              await controller.createTag(input);
            }}
            onDeleteTag={async (id) => {
              await controller.deleteTag(id);
            }}
          />
        )}
      </div>
    </SelectionActionsBar>
  );
}
