import type FullCalendar from '@fullcalendar/react';
import { format } from 'date-fns';
import { ca } from 'date-fns/locale';
import { useCallback, useMemo, useRef, useState, type RefObject } from 'react';
import { useTranslation } from 'react-i18next';

import { logError } from '../../../shared/notifications/notifyError';
import { toast } from '../../../shared/notifications/toast';
import type { MailEditor } from '../editor/Mail/mailSchema';
import { loadComposerCalendar, selectedSources } from './mailComposerCalendar';
import type { MailAvailabilitySelection, MailComposerCalendarData } from './mailComposerTypes';


export function useComposerInsertions(editorRef: RefObject<MailEditor | null>) {
  const { t } = useTranslation();
  const [showAvailability, setShowAvailability] = useState(false);
  const [showSnippets, setShowSnippets] = useState(false);
  const calendarRef = useRef<FullCalendar | null>(null);
  const [calendarData, setCalendarData] = useState<MailComposerCalendarData>({
    integrations: {},
    pages: [],
    tables: [],
  });
  const [, setCalendarTitle] = useState('');
  const selectedCalendarSources = useMemo(() => selectedSources(calendarData.pages), [calendarData.pages]);

  const fetchCalendarResources = useCallback(async (): Promise<void> => {
    try {
      setCalendarData(await loadComposerCalendar());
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

  return {
    calendarData,
    handleInsertAvailability,
    handleInsertSnippet,
    handleSlotSelection,
    calendarRef,
    selectedCalendarSources,
    setCalendarTitle,
    setShowAvailability,
    setShowSnippets,
    showAvailability,
    showSnippets,
  };
}
