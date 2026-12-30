import ConfirmModal from '../../../shared/ui/dialogs/ConfirmModal';
import { MailListBody } from './mail-list/MailListBody';
import { MailListHeader } from './mail-list/MailListHeader';
import { MailSelectionActions } from './mail-list/MailSelectionActions';
import { MailListMenus } from './mail-list/MailListMenus';
import type { MailListProps } from './mail-list/mailListTypes';
import { useMailListController } from './mail-list/useMailListController';
import { useMailMessagePreview } from './mail-list/useMailMessagePreview';


export type { MailListProps } from './mail-list/mailListTypes';


export default function MailList(props: MailListProps) {
  const { setListElement, setSentinelElement, view: controller } = useMailListController(props);
  const messagePreview = useMailMessagePreview(props.account?.email);
  return (
    <>
      <div className="flex-1 flex flex-col h-full bg-[var(--bg-primary)] overflow-hidden">
        <MailListHeader
          activeView={props.activeView}
          controller={controller}
          folder={props.folder}
          onCompose={props.isComposing ? undefined : props.onCompose}
          onToggleMailboxSidebar={props.onToggleMailboxSidebar}
          showMailboxSidebar={props.showMailboxSidebar}
        />
        <MailListBody
          accountEmail={props.account?.email}
          controller={controller}
          listElementRef={setListElement}
          messagePreview={messagePreview}
          selectedMailIdentity={props.selectedMailIdentity}
          sentinelElementRef={setSentinelElement}
        />
        <MailSelectionActions account={props.account} controller={controller} />
        <MailListMenus controller={controller} />
      </div>
      {messagePreview.preview}
      <ConfirmModal
        isOpen={controller.confirmConfig.isOpen}
        message={controller.confirmConfig.message}
        onClose={() => {
          controller.setConfirmConfig({ isOpen: false });
        }}
        onConfirm={controller.confirmConfig.onConfirm ?? (() => undefined)}
        title={controller.confirmConfig.title}
      />
    </>
  );
}
