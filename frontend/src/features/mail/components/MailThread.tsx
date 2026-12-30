import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { format } from 'date-fns';
import { ca } from 'date-fns/locale';
import { ChevronDown } from 'lucide-react';

import { ContactAvatar } from '../../../shared/ui/avatars/ContactAvatar';

import { MailReactionButton } from './MailReactionButton';
import { MailAttachments } from './MailAttachments';
import { MailBody } from './MailBody';
import { messageImageContext } from './mailImagePolicy';
import { MailReaderError } from './MailReaderError';
import { useMailReactions } from './useMailReactions';
import { isSelectedMailBody, mailContentVersion, mailMessageIdentity } from '../mailIdentity';
import { cleanMailAddress } from './mailViewerModel';
import type { MailViewerController } from './useMailViewerController';


// Moving a mounted iframe to a different sibling position reloads its
// document. Keep existing rows in their reading order, with fresh headers.
// New replies keep their positions in the server's sequence.
function readingOrder({ selectedMail, allThreadMessages, threadRowKey }: MailViewerController) {
  const local = selectedMail?.thread_messages;
  if (!local || local.length < 2 || allThreadMessages.length < 2 || local === allThreadMessages) {
    return allThreadMessages;
  }
  const headers = new Map(allThreadMessages.map(row => [threadRowKey(row), row]));
  const known = new Set(local.map(threadRowKey).filter(key => headers.has(key)));
  if (known.size < 2 || headers.size !== allThreadMessages.length) return allThreadMessages;
  const order = known.values();
  return allThreadMessages.map(row => {
    if (!known.has(threadRowKey(row))) return row;
    const next = order.next();
    return next.done ? row : headers.get(next.value) ?? row;
  });
}


export function MailThread({ controller }: { readonly controller: MailViewerController }) {
  const { t } = controller;
  const reactionFor = useMailReactions();
  return (
    <div className="mail-thread space-y-2">
      {readingOrder(controller).map((message) => {
        const identity = mailMessageIdentity(message, controller.account?.email);
        const main = isSelectedMailBody(
          message,
          controller.mailData,
          controller.selectedMail,
          controller.account?.email,
        );
        const rowKey = controller.threadRowKey(message);
        const expanded = controller.expandedThreadIds.has(rowKey);
        const sent = controller.isSentMessage(message);
        const sender = sent
          ? t('mail.you_label', 'You')
          : cleanMailAddress(message.sender);
        const content = main
          ? controller.mailData
          : controller.threadMessageData[identity];
        const contentEmail = content?.account
          || content?.account_email
          || message.account
          || message.account_email
          || controller.account?.email;
        const contentFolder = content?.imap_folder || message.imap_folder;
        const reaction = !sent && content && contentEmail && content.source !== 'vault'
          && message.source !== 'vault' && content.type !== 'Draft' && message.type !== 'Draft'
          ? reactionFor(content, contentEmail, contentFolder || '', content.sender || message.sender || '')
          : null;
        const date = message.timestamp
          ? format(new Date(message.timestamp * 1000), 'd MMM yyyy · HH:mm', { locale: ca })
          : '';
        return (
          <div className={`rounded-xl overflow-hidden border transition-all ${sent ? 'border-[var(--gnosi-blue)]/40 bg-[var(--sidebar-item-active)]/40' : 'border-[var(--border-primary)] bg-[var(--bg-primary)]'}`} key={rowKey}>
            <div className="flex items-center">
              <button className="min-w-0 flex-1 flex flex-wrap items-center gap-x-3 gap-y-1 px-3 sm:px-4 py-2.5 hover:bg-[var(--bg-secondary)]/60 transition-colors text-left" onClick={() => { controller.toggleThreadMessage(message); }} type="button">
                <ContactAvatar name={cleanMailAddress(message.sender)} email={message.sender} />
                <div className="grow basis-40 min-w-0 [overflow-wrap:anywhere]">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`text-[13px] font-bold ${sent ? 'text-[var(--gnosi-blue)]' : 'text-[var(--text-primary)]'}`}>{sender}</span>
                    {sent && <span className="text-[11px] font-medium text-[var(--gnosi-link)] capitalize">{t('mail.sent_badge', 'sent')}</span>}
                  </div>
                  {!sent && !expanded && message.snippet && (
                    <span className="mt-0.5 block truncate text-[12px] text-[var(--text-secondary)]">{message.snippet}</span>
                  )}
                  {expanded && (
                    <div className="text-[11px] text-[var(--text-secondary)] mt-0.5">
                      {sent ? t('mail.to_label_short', 'To') : t('mail.to_label', 'To')}: {cleanMailAddress(message.recipient || controller.mailData?.recipient)}
                      {(message.cc || (main && controller.mailData?.cc)) && <span className="ml-2">{t('mail.cc_label', 'CC')}: {cleanMailAddress(message.cc || controller.mailData?.cc)}</span>}
                    </div>
                  )}
                </div>
                <div className="ms-auto flex items-center gap-2 shrink-0">
                  <span className="text-[11px] text-[var(--text-secondary)] font-medium">{date}</span>
                  <ChevronDown className={`text-[var(--text-secondary)] transition-transform ${expanded ? 'rotate-180' : ''}`} size={14} />
                </div>
              </button>
              {reaction && (expanded || reaction.status) && (
                <MailReactionButton key={reaction.key} reaction={reaction} />
              )}
            </div>
            {expanded && (
              <div className="border-t border-[var(--border-primary)]/60 p-3 sm:px-4">
                {content ? (
                  <>
                    <MailBody
                      waitingForThread={controller.threadLoading}
                      imageContext={messageImageContext(message, content, {
                        selected: controller.selectedMail,
                        latest: controller.latestMail,
                        imageWarnings: controller.imageWarnings,
                        main,
                        activeFolder: controller.activeFolder,
                        threadError: controller.threadError,
                      })}
                      imageCache={controller.imageCache}
                      imageVersion={mailContentVersion(content)}
                      bodyHtml={content.body_html}
                      bodyText={content.body_text || message.snippet}
                      email={contentEmail}
                      folder={contentFolder}
                      messageId={content.id || message.id}
                      remoteImageBlockedDetail={t('mail.remote_image_blocked_detail', 'Gnosi blocked this source because it is not safe to request.')}
                      remoteImageBlockedLabel={t('mail.remote_image_blocked', 'Remote image blocked for privacy')}
                      remoteImageOpenOriginalLabel={t('mail.remote_image_open_original', 'Open original')}
                      remoteImageRecoveryLabel={t('mail.remote_image_recovery', 'Load safely')}
                      remoteImageRecoveringLabel={t('mail.remote_image_recovering', 'Loading safely…')}
                      remoteImageRetryLabel={t('common.retry', 'Try again')}
                      remoteImageTimeoutDetail={t('mail.remote_image_timeout_detail', 'The image server did not respond before the safe time limit.')}
                      remoteImageTooLargeDetail={t('mail.remote_image_too_large_detail', 'The image exceeds the safe download limit.')}
                      remoteImageUnavailableDetail={t('mail.remote_image_unavailable_detail', 'The origin blocked access or requires data that Gnosi does not send.')}
                      remoteImageUnavailableLabel={t('mail.remote_image_unavailable', 'Remote image unavailable')}
                      remoteImageUnsupportedDetail={t('mail.remote_image_unsupported_detail', 'The source is not a verified supported raster image.')}
                    />
                    {(content.attachments?.length ?? 0) > 0 && (
                      <MailAttachments attachments={content.attachments ?? []} email={contentEmail || ''} folder={contentFolder} messageId={content.id || message.id} />
                    )}
                  </>
                ) : controller.threadMessageErrors.has(identity) ? (
                  <MailReaderError kind="thread-message" onRetry={() => { controller.retryThreadMessage(message); }} retryLabel={t('common.retry', 'Try again')}>
                    {t('mail.reader_message_error', 'The message could not be loaded. Try again.')}
                  </MailReaderError>
                ) : (
                  <div aria-label={t('mail.loading')} data-mail-body-loading="true" role="status" className="flex items-center justify-center py-8"><LoadingIndicator announce={false}>{t('mail.loading')}</LoadingIndicator></div>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
