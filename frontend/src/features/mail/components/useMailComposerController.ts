import { registerSendUndo } from '../page/mailUndo';
import { undoOrder } from '../mailChanges';
import type { MailOperation } from '../useMailEditors';
import { delayMailSend, type PendingMailSend } from './delayMailSend';
import { currentRequestContext } from '../../../shared/api/request-context';
import type { MailEditor } from '../editor/Mail/mailSchema';
import type FullCalendar from '@fullcalendar/react';
import { format } from 'date-fns';
import { ca } from 'date-fns/locale';
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ChangeEvent,
  type KeyboardEvent,
} from 'react';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { apiErrorDetail } from '../../../shared/api/errors';
import { logError } from '../../../shared/notifications/notifyError';
import { toast } from '../../../shared/notifications/toast';
import { fetchIntegrations } from '../../../shared/api/integrations';
import {
  deleteMailDraft,
  generateMailDraft,
  saveMailDraft,
} from '../../../shared/api/mail';
import {
  MailSubmissionError,
  replyMailMultipart,
  sendMailMultipart,
} from '../../../shared/api/mail-specialized';
import { queryClient } from '../../../shared/api/query-client';
import { fetchVaultPages, fetchVaultTables } from '../../../shared/api/vaults';
import { subscribeWindowEvent } from '../../../shared/platform/browser-events';
import { useCloseActiveSurface } from '../../../shared/platform/close-active-surface';
import {
  appendUniqueFiles,
  buildMailFormData,
  composerInitialHtml,
  hasComposerContent,
  mailSnippets,
} from './mailComposerModel';
import type {
  MailAvailabilitySelection,
  MailComposerCalendarData,
  MailComposerProps,
} from './mailComposerTypes';


const INTEGRATIONS_QUERY_KEY = ['integrations'] as const;


function fetchCachedIntegrations() {
  return queryClient.query({
    queryFn: ({ signal }: { readonly signal: AbortSignal }) => fetchIntegrations(signal),
    queryKey: INTEGRATIONS_QUERY_KEY,
    retry: false,
    staleTime: 500,
  });
}


function pageSource(metadata: unknown): string | null {
  if (!metadata || typeof metadata !== 'object' || Array.isArray(metadata)) {
    return null;
  }
  const source = (metadata as Readonly<Record<string, unknown>>).source;
  return typeof source === 'string' && source ? source : null;
}


export function useMailComposerController({
  _draftId = null,
  account = null,
  accounts = [],
  initialBody = '',
  initialBcc = '',
  initialCc = '',
  initialSubject = '',
  initialTo = '',
  mode = null,
  onClose,
  background = false,
  onOperation,
  onDraftSaved,
  onSent,
  quotedHtml = '',
  replyToMessageId = null,
  sourceAccount,
  sourceFolder = '',
}: MailComposerProps) {
  const { t } = useTranslation();
  const [fromAccount, setFromAccount] = useState(
    () => accounts.find(identity => sourceAccount && identity.email === sourceAccount)
      ?? account ?? accounts[0] ?? null,
  );
  const [to, setTo] = useState(initialTo);
  const [cc, setCc] = useState(initialCc);
  const [bcc, setBcc] = useState(() => typeof initialBcc === 'string'
    ? initialBcc : initialBcc.join(', '));
  const [showCcBcc, setShowCcBcc] = useState(Boolean(initialCc || initialBcc.length));
  const [subject, setSubject] = useState(initialSubject);
  const [body, setBody] = useState(initialBody);
  const [attachments, setAttachments] = useState<File[]>([]);
  const [sending, setSending] = useState(false);
  const [pendingSend, setPendingSend] = useState<PendingMailSend | null>(null);
  const submissionRef = useRef<AbortController | null>(null);
  const interrupted = useRef<string | null>(null);
  const mountedRef = useRef(true);
  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      submissionRef.current?.abort();
      if (interrupted.current) toast.error(interrupted.current);
    };
  }, []);
  const [aiGenerating, setAiGenerating] = useState(false);
  const [showAvailability, setShowAvailability] = useState(false);
  const [showSnippets, setShowSnippets] = useState(false);
  const [showCloseConfirm, setShowCloseConfirm] = useState(false);
  const [calendarData, setCalendarData] = useState<MailComposerCalendarData>({
    integrations: {},
    pages: [],
    tables: [],
  });
  const [, setCalendarTitle] = useState('');
  const editorRef = useRef<MailEditor | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const calendarRef = useRef<FullCalendar | null>(null);
  const draftIdRef = useRef(_draftId);
  const saving = useRef<Promise<boolean> | null>(null);
  const draftAccount = useRef(fromAccount?.smtp_email || fromAccount?.email);
  const syncWarning = useRef(false);
  const savedContent = useRef(_draftId ? JSON.stringify({
    account: fromAccount?.email, bcc, body, cc, subject, to,
  }) : null);
  const closing = useRef(false);
  const bodyRef = useRef(body);
  const subjectRef = useRef(subject);
  const toRef = useRef(to);
  const ccRef = useRef(cc);
  const bccRef = useRef(bcc);

  useEffect(() => { bodyRef.current = body; }, [body]);
  useEffect(() => { subjectRef.current = subject; }, [subject]);
  useEffect(() => { toRef.current = to; }, [to]);
  useEffect(() => { ccRef.current = cc; }, [cc]);
  useEffect(() => { bccRef.current = bcc; }, [bcc]);

  const signatureHtml = fromAccount?.signature || '';
  const isReplyOrForward = mode === 'reply'
    || mode === 'reply_all'
    || mode === 'forward';
  const editorInitialHtml = useMemo(
    () => composerInitialHtml(initialBody, quotedHtml, signatureHtml),
    [initialBody, quotedHtml, signatureHtml],
  );
  const snippets = useMemo(() => mailSnippets(t), [t]);
  const selectedCalendarSources = useMemo(() => new Set(
    calendarData.pages
      .map((page) => pageSource(page.metadata))
      .filter((source): source is string => source !== null),
  ), [calendarData.pages]);

  const [origin] = useState(() => JSON.stringify(currentRequestContext()));
  const report = useCallback((phase: MailOperation['phase'], pending?: PendingMailSend, error?: string) => {
    onOperation?.({ phase, pending, error, label: subjectRef.current.trim() || toRef.current,
      draftId: () => draftIdRef.current });
  }, [onOperation]);

  const saveDraft = useCallback(async (explicit = false): Promise<boolean> => {
    const email = fromAccount?.email;
    if (!email) return false;
    while (saving.current) await saving.current;
    if (!mountedRef.current || submissionRef.current || (closing.current && !explicit)
      || origin !== JSON.stringify(currentRequestContext())) return false;
    const content = {
      account: email, bcc: bccRef.current, body: bodyRef.current, cc: ccRef.current,
      subject: subjectRef.current, to: toRef.current,
    };
    if (!hasComposerContent(content.body, content.subject, content.to) && !content.cc.trim() && !content.bcc.trim()) return false;
    const snapshot = JSON.stringify(content);
    if (snapshot === savedContent.current) return true;
    const mailbox = fromAccount.smtp_email || email;
    const priorDraft = draftAccount.current !== mailbox ? draftIdRef.current : null;
    const isFirstSave = !draftIdRef.current || Boolean(priorDraft);
    const request = saveMailDraft({ ...content, draft_id: isFirstSave ? undefined : draftIdRef.current ?? undefined }).then(async result => {
      draftIdRef.current = result.draft_id;
      draftAccount.current = mailbox;
      savedContent.current = snapshot;
      if (priorDraft && result.imap_uid && priorDraft !== result.draft_id && mountedRef.current && origin === JSON.stringify(currentRequestContext())) {
        try {
          await deleteMailDraft(priorDraft);
        } catch (error) {
          logError('mail-composer.delete-draft', error);
          toast.error(t('mail.draft_delete_failed'));
        }
      }
      if (mountedRef.current && (!closing.current || explicit) && !submissionRef.current) {
        if (!result.imap_uid && !syncWarning.current) {
          toast(t('mail.draft_sync_warning'));
        } else if (isFirstSave && result.imap_uid) {
          toast(t('mail.draft_saved'), { duration: 1500, icon: '💾' });
        }
        syncWarning.current = !result.imap_uid;
      }
      // A replacement may have retained a server copy, including on an edit.
      onDraftSaved?.();
      return true;
    }).catch((error: unknown) => {
      logError('mail-composer.draft-auto-save', error);
      return false;
    });
    saving.current = request;
    try {
      return await request;
    } finally {
      if (saving.current === request) saving.current = null;
    }
  }, [fromAccount, onDraftSaved, origin, t]);

  const removeDraft = async () => {
    if (saving.current) await saving.current;
    if (!draftIdRef.current || !mountedRef.current || origin !== JSON.stringify(currentRequestContext())) return;
    try {
      await deleteMailDraft(draftIdRef.current);
      draftIdRef.current = null;
    } catch (error) {
      logError('mail-composer.delete-draft', error);
      toast.error(t('mail.draft_delete_failed'));
    } finally {
      // A failure can still mean that an older server revision was removed.
      onDraftSaved?.();
    }
  };

  const handleDiscard = async () => {
    if (closing.current || submissionRef.current) return;
    closing.current = true;
    setShowCloseConfirm(false);
    report('discarding');
    await removeDraft();
    if (!mountedRef.current) return;
    closing.current = false;
    if (!draftIdRef.current) onClose();
    else report('recover', undefined, t('mail.draft_delete_failed'));
  };

  const handleCloseRequest = useCallback((): void => {
    if (pendingSend) { pendingSend.undo(); return; }
    if (closing.current || submissionRef.current) return;
    if (draftIdRef.current || saving.current || hasComposerContent(bodyRef.current.replace(/&nbsp;|&#160;/gi, ' '), subjectRef.current, toRef.current)
      || cc.trim() || bcc.trim() || attachments.length > 0) {
      setShowCloseConfirm(true);
      return;
    }
    onClose();
  }, [onClose, cc, bcc, attachments.length, pendingSend]);

  const handleSaveAndClose = useCallback(async (): Promise<void> => {
    if (closing.current || submissionRef.current) return;
    closing.current = true;
    setShowCloseConfirm(false);
    report('saving');
    const saved = await saveDraft(true);
    if (!mountedRef.current) return;
    closing.current = false;
    if (!saved) {
      report('recover', undefined, t('mail.draft_save_failed'));
      toast.error(t('mail.draft_save_failed'));
      return;
    }
    onClose();
  }, [onClose, report, saveDraft, t]);

  useEffect(() => {
    if (background || !fromAccount?.email) return undefined;
    const timer = window.setInterval(() => { if (!saving.current) void saveDraft(); }, 2000);
    return () => { window.clearInterval(timer); };
  }, [background, fromAccount, saveDraft]);

  useModalKeyboard({
    isOpen: !background && showSnippets,
    onClose: () => { setShowSnippets(false); },
  });

  useEffect(() => subscribeWindowEvent('keydown', (event) => {
    if (background || event.defaultPrevented || event.isComposing || event.key !== 'Escape') return;
    if (showAvailability) {
      setShowAvailability(false);
    } else if (showCloseConfirm) {
      setShowCloseConfirm(false);
    } else {
      handleCloseRequest();
    }
  }), [background, handleCloseRequest, showAvailability, showCloseConfirm]);

  useCloseActiveSurface(() => {
    if (showAvailability) {
      setShowAvailability(false);
    } else if (showCloseConfirm) {
      setShowCloseConfirm(false);
    } else {
      handleCloseRequest();
    }
    return true;
  }, !background);

  const handleFileSelect = (event: ChangeEvent<HTMLInputElement>): void => {
    const incoming = Array.from(event.target.files || []);
    setAttachments((current) => appendUniqueFiles(current, incoming));
    event.target.value = '';
  };

  const attachFile = (file: File): void => {
    setAttachments((current) => appendUniqueFiles(current, [file]));
  };

  const removeAttachment = (file: File): void => {
    setAttachments((current) => current.filter((candidate) => candidate !== file));
  };

  const handleSend = async (): Promise<void> => {
    // State updates are asynchronous; the ref also guards same-tick shortcuts.
    if (submissionRef.current || closing.current) return;
    if (!to.trim() || !body.trim() || !fromAccount?.email) {
      toast.error(t('mail.compose_missing_fields'));
      return;
    }
    const submission = new AbortController();
    submissionRef.current = submission;
    const active = () => mountedRef.current && !submission.signal.aborted;
    setSending(true);
    let releaseUndo: (() => void) | undefined;
    let confirmed = false;
    let failure: string | undefined;
    try {
      const approved = await delayMailSend(submission.signal, pending => {
        if (onOperation) {
          interrupted.current = t('mail.operation_recover');
          releaseUndo = registerSendUndo(undoOrder(), pending.undo);
          report('queued', pending);
        } else setPendingSend(pending);
      });
      releaseUndo?.();
      interrupted.current = null;
      if (!active()) return;
      setPendingSend(null);
      if (!approved) return;
      if (origin !== JSON.stringify(currentRequestContext())) {
        failure = t('mail.send_cancelled_context');
        return;
      }
      if (onOperation) interrupted.current = t('mail.delivery_interrupted');
      report('sending');
      const formData = buildMailFormData({
        attachments,
        bcc,
        body,
        cc,
        fromAccount,
        isReplyOrForward,
        signatureHtml,
        subject,
        to,
      });
      const smtpEmail = fromAccount.smtp_email || fromAccount.email;
      // An IMAP UID is local to the source mailbox. The reply endpoint
      // derives the sender and subject there. Use the complete compose form
      // instead if the user chose another identity or edited the subject.
      const canUseReply = !replyToMessageId?.startsWith('imap_')
        || (sourceAccount === smtpEmail && fromAccount.email === smtpEmail && subject === initialSubject);
      const result = mode && mode !== 'forward' && replyToMessageId && canUseReply
        ? await replyMailMultipart(
          replyToMessageId,
          smtpEmail,
          sourceFolder,
          formData,
          { signal: submission.signal },
        )
        : await sendMailMultipart(smtpEmail, formData, { signal: submission.signal });
      if (!active()) return;
      if (result.status !== 'success' && !('message_id' in result)) {
        failure = t('mail.send_error');
        return;
      }
      interrupted.current = null;
      confirmed = true;
      report('sent');
      toast.success(t('mail.sent_ok'));
      // A save already in flight may still assign the draft ID. Finish its
      // cleanup before reporting a fresh count. Never retry a successful send.
      await removeDraft();
      if (!active()) return;
      const editor = editorRef.current;
      if (editor) {
        editor.replaceBlocks(editor.document, [{ type: 'paragraph', content: [] }]);
      }
      onSent?.();
    } catch (error) {
      if (!active()) return;
      logError('mail-composer.send', error);
      if (!confirmed) failure = t(error instanceof MailSubmissionError ? `mail.send_${error.reason}` : 'mail.send_error');
    } finally {
      interrupted.current = null;
      if (submissionRef.current === submission) submissionRef.current = null;
      if (active()) {
        setSending(false);
        if (confirmed) onClose();
        else {
          if (failure) toast.error(failure);
          report('recover', undefined, failure);
        }
      }
    }
  };

  const fetchCalendarResources = useCallback(async (): Promise<void> => {
    try {
      const [pages, integrations, tables] = await Promise.all([
        fetchVaultPages(),
        fetchCachedIntegrations(),
        fetchVaultTables(),
      ]);
      setCalendarData({ integrations, pages, tables });
    } catch (error) {
      logError('mail-composer.calendar-resources', error);
      toast.error(t('mail.calendar_load_error', 'Error loading the calendar'));
    }
  }, [t]);

  const handleInsertAvailability = (): void => {
    setShowAvailability(true);
    if (calendarData.pages.length === 0) void fetchCalendarResources();
  };

  const insertEditorParagraph = (text: string): void => {
    const editor = editorRef.current;
    if (!editor) return;
    editor.insertBlocks(
      [{ type: 'paragraph', content: text }],
      editor.getTextCursorPosition().block,
      'after',
    );
  };

  const handleSlotSelection = (selection: MailAvailabilitySelection): void => {
    const start = format(
      selection.start,
      selection.allDay ? 'd MMMM' : 'd MMMM HH:mm',
      { locale: ca },
    );
    const end = selection.end
      ? format(selection.end, selection.allDay ? 'd MMMM' : 'HH:mm', { locale: ca })
      : '';
    insertEditorParagraph(selection.allDay
      ? t('mail.availability_day', { date: start })
      : t('mail.availability_range', { end, start }));
    setShowAvailability(false);
    toast.success(t('mail.availability_inserted'));
  };

  const handleInsertSnippet = (text: string): void => {
    insertEditorParagraph(text);
    setShowSnippets(false);
  };

  const handleAIAssist = async (): Promise<void> => {
    if (aiGenerating) return;
    if (!hasComposerContent(body.replace(/&nbsp;|&#160;/gi, ' '), subject, '')) {
      toast.error(t('mail.ai_needs_context'));
      return;
    }
    setAiGenerating(true);
    try {
      const result = await generateMailDraft(
        body,
        `Create a professional draft about: ${subject}`,
      );
      const editor = editorRef.current;
      if (editor) {
        editor.replaceBlocks(editor.document, result.draft.split(/\r?\n/).map(text => ({ type: 'paragraph' as const, content: text })));
      }
      setBody(result.draft);
      toast.success(t('mail.ai_draft_ok'));
    } catch (error) {
      logError('mail-composer.ai-draft', error);
      toast.error(apiErrorDetail(error, t('mail.ai_draft_error')));
    } finally {
      setAiGenerating(false);
    }
  };

  const handleRootKeyDown = (event: KeyboardEvent<HTMLDivElement>): void => {
    if (showCloseConfirm) return;
    if (pendingSend && (event.metaKey || event.ctrlKey) && !event.shiftKey && event.key.toLowerCase() === 'z') {
      event.preventDefault();
      event.stopPropagation();
      pendingSend.undo();
      return;
    }
    if ((event.metaKey || event.ctrlKey) && event.key === 'Enter') {
      event.preventDefault();
      if (!event.repeat) void handleSend();
    } else if (event.shiftKey && event.key === 'Enter') {
      event.stopPropagation();
    }
  };

  return {
    account,
    accounts,
    aiGenerating,
    attachFile,
    attachments,
    bcc,
    calendarData,
    cc,
    editorInitialHtml,
    fromAccount,
    handleAIAssist,
    handleCloseRequest,
    handleDiscard,
    handleFileSelect,
    handleInsertAvailability,
    handleInsertSnippet,
    handleRootKeyDown,
    handleSaveAndClose,
    handleSend,
    handleSlotSelection,
    isReplyOrForward,
    mode,
    onClose,
    quotedHtml,
    calendarRef,
    editorRef,
    fileInputRef,
    removeAttachment,
    selectedCalendarSources,
    pendingSend,
    sending,
    setBcc,
    setBody,
    setCalendarTitle,
    setCc,
    setFromAccount,
    setShowAvailability,
    setShowCcBcc,
    setShowCloseConfirm,
    setShowSnippets,
    setSubject,
    setTo,
    showAvailability,
    showCcBcc,
    showCloseConfirm,
    showSnippets,
    signatureHtml,
    snippets,
    subject,
    t,
    to,
  };
}


export type MailComposerController = ReturnType<typeof useMailComposerController>;
