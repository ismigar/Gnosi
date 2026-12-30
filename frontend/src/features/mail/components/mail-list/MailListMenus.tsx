import { Archive, Trash2 } from 'lucide-react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { browserDocumentBody } from '../../../../shared/platform/browser-events';
import { usesMacTabShortcuts } from '../../../../shared/platform/document-tab-keys';
import { MailFolderPopup } from '../MailPopup';
import type { MailListController } from './useMailListController';


const shortcutClass = 'ml-auto shrink-0 font-sans text-xs text-[var(--text-secondary)]';


interface MailListMenusProps {
  readonly controller: MailListController;
}


export function MailListMenus({ controller }: MailListMenusProps) {
  const { t } = useTranslation();
  return (
    <>
      {controller.moveMenu && createPortal((
        <MailFolderPopup
          current={controller.moveMenu.msg.imap_folder}
          folders={controller.moveMenu.folders}
          onClose={() => { controller.setMoveMenu(null); }}
          onMove={controller.handleInlineMoveToFolder}
          position={controller.moveMenu}
        />
      ), browserDocumentBody())}

      {controller.batchMoveMenu && createPortal((
        <MailFolderPopup
          folders={controller.batchMoveMenu.folders}
          label={t('mail.move_batch_menu_title', {
            count: controller.selectedIds.size,
            defaultValue_one: 'Move {{count}} message to...',
            defaultValue_other: 'Move {{count}} messages to...',
          })}
          onClose={() => { controller.setBatchMoveMenu(null); }}
          onMove={controller.handleBatchMoveToFolder}
          position={controller.batchMoveMenu}
        />
      ), browserDocumentBody())}

      {controller.contextMenu && (
        <>
          <div
            className="fixed inset-0 z-[var(--z-overlay)]"
            onClick={() => {
              controller.setContextMenu(null);
            }}
          />
          <div
            className="fixed z-[var(--z-modal)] bg-[var(--bg-primary)] border border-[var(--border-primary)] rounded-xl shadow-xl py-1 min-w-48 w-max animate-in fade-in zoom-in-95 duration-100"
            style={{
              left: controller.contextMenu.x,
              top: controller.contextMenu.y,
            }}
            onClick={(event) => {
              event.stopPropagation();
            }}
          >
            <button
              aria-keyshortcuts="Control+Meta+A"
              onClick={() => {
                const message = controller.contextMenu?.message;
                if (message) {
                  void controller.handleInlineAction(
                    { stopPropagation: () => undefined },
                    'archive',
                    message,
                  );
                }
                controller.setContextMenu(null);
              }}
              className="w-full text-left px-4 py-2 text-sm text-[var(--text-primary)] hover:bg-[var(--bg-secondary)] flex items-center gap-2"
            >
              <Archive size={14} /> {t('mail.archive_action')}
              <kbd aria-hidden="true" className={shortcutClass}>{usesMacTabShortcuts() ? '⌃⌘A' : 'Ctrl+Meta+A'}</kbd>
            </button>
            <button
              aria-keyshortcuts="Backspace Delete"
              onClick={() => {
                const message = controller.contextMenu?.message;
                if (message) {
                  void controller.handleInlineAction(
                    { stopPropagation: () => undefined },
                    'trash',
                    message,
                  );
                }
                controller.setContextMenu(null);
              }}
              className="w-full text-left px-4 py-2 text-sm text-[var(--status-error)] hover:bg-[var(--bg-secondary)] flex items-center gap-2"
            >
              <Trash2 size={14} /> {t('mail.delete_action')}
              <kbd aria-hidden="true" className={shortcutClass}>⌫ / ⌦</kbd>
            </button>
            <div className="border-t border-[var(--border-primary)] my-1" />
            <button
              onClick={() => {
                controller.setContextMenu(null);
              }}
              className="w-full text-left px-4 py-2 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)]"
            >
              {t('mail.cancel')}
            </button>
          </div>
        </>
      )}
    </>
  );
}
