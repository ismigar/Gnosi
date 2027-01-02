import { Archive, CheckCircle2, CheckSquare, FolderInput, Tag, Trash2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { SelectionActionButton, SelectionActionsBar } from '../../../../shared/ui/actions/SelectionActionsBar';
import MailTagPicker from '../MailTagPicker';
import { mailListMessageIdentity } from './mailListModel';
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
  const targets = controller.messages.filter(row => controller.selectedIds.has(mailListMessageIdentity(row)));
  const commonTags = controller.tags.filter(tag => targets.length && targets.every(row =>
    controller.messageTags[mailListMessageIdentity(row)]?.includes(tag.id),
  )).map(tag => tag.id);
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
          controller.handleBatchMoveOpen(event);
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
            selectedTagIds={commonTags}
            anchorRect={controller.inlineTagPicker.rect}
            onClose={() => {
              controller.setInlineTagPicker(null);
            }}
            onToggleTag={async tagId => {
              const add = !commonTags.includes(tagId);
              const results = await Promise.allSettled(targets.map(message =>
                controller.assignTag(message, tagId, add, account?.email),
              ));
              const failed = results.filter(result => result.status === 'rejected');
              if (failed.length) throw new Error('Some messages could not be tagged');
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
