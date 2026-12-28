import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { FileText, Tag } from 'lucide-react';

import { TagPill } from './MailTagPicker';
import { MailSmartSuggestions } from './MailSmartSuggestions';
import { MailReaderError } from './MailReaderError';
import { MailThread } from './MailThread';
import type { MailViewerController } from './useMailViewerController';


export function MailViewerContent({ controller }: { readonly controller: MailViewerController }) {
  const { t } = controller;
  return (
    <div className="flex-1 overflow-y-auto overflow-x-hidden scrollbar-hide" data-role="mail-viewer-scroll">
      <div className="max-w-5xl mx-auto px-6 lg:px-12 pt-8">
        <h1 className="text-2xl font-extrabold text-[var(--text-primary)] leading-tight mb-3 tracking-tight [overflow-wrap:anywhere]">{controller.mailData?.subject}</h1>
        <div className="flex flex-wrap gap-2 items-center mb-6">
          <div className="flex items-center gap-1.5 bg-[var(--bg-secondary)] px-2 py-1 rounded-lg border border-[var(--border-primary)]">
            <Tag className="text-[var(--text-secondary)]" size={11} />
            <span className="text-[10px] font-bold text-[var(--text-secondary)] uppercase tracking-widest">{controller.mailData?.category || t('mail.category_general', 'General')}</span>
          </div>
          {controller.activeTagIds.map((tagId) => {
            const tag = controller.mailTags.tags.find((item) => item.id === tagId);
            return tag ? (
              <TagPill key={tagId} onRemove={(id) => { void controller.setTags(controller.activeTagIds.filter((item) => item !== id)); }} tag={tag} />
            ) : null;
          })}
          {controller.allThreadMessages.length > 1 && (
            <div className="flex items-center gap-1.5 bg-[var(--bg-secondary)] px-2 py-1 rounded-lg border border-[var(--border-primary)]">
              <span className="text-[10px] font-bold text-[var(--text-secondary)] uppercase tracking-widest">{t('mail.thread_messages_count', { count: controller.allThreadMessages.length })}</span>
            </div>
          )}
          {controller.formLinks.map((link) => (
            <button className="flex items-center gap-2 bg-gradient-to-r from-orange-500 to-amber-500 text-white px-2.5 py-1 rounded-lg shadow-sm hover:shadow-md transition-all animate-pulse hover:animate-none" key={link} onClick={() => { void controller.fillForm(link); }} type="button">
              <FileText size={12} /><span className="text-[10px] font-bold uppercase tracking-wider">{t('mail.fill_form_button', 'Fill Form')}</span>
            </button>
          ))}
        </div>
        {(controller.messageError || controller.threadError) && (
          <div className="mb-6 space-y-2">
            {controller.messageError && (
              <MailReaderError kind="message" onRetry={controller.retryMessage} retryLabel={t('common.retry', 'Try again')}>
                {t('mail.reader_message_error', 'The message could not be loaded. Try again.')}
              </MailReaderError>
            )}
            {controller.threadError && (
              <MailReaderError kind="thread" onRetry={controller.retryThread} retryLabel={t('common.retry', 'Try again')}>
                {t('mail.reader_thread_error', 'The conversation could not be loaded. Try again.')}
              </MailReaderError>
            )}
          </div>
        )}
        <MailSmartSuggestions controller={controller} />
        <MailThread controller={controller} />
      </div>
    </div>
  );
}


export function MailViewerLoading({ controller }: { readonly controller: MailViewerController }) {
  return (
    <div className="flex-1 flex flex-col items-center justify-center bg-[var(--bg-primary)]">
      <LoadingIndicator className="text-[var(--text-secondary)] font-medium">{controller.t('mail.loading')}</LoadingIndicator>
    </div>
  );
}
