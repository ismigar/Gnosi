import { useEffect, useRef, useState } from 'react';
import type { TFunction } from 'i18next';
import { apiErrorDetail } from '../../../../../shared/api/errors';
import {
  fetchPluginLlmWikiConfig,
  runPluginLlmWikiMaintenance,
  type PluginLlmWikiMaintenanceResponse,
} from '../../../../../shared/api/plugins';

interface NoteBrainConnectionsArgs {
  readonly brainTableId?: string | null;
  readonly rawTableId?: string;
  readonly noteId: string;
  readonly isEditor: boolean;
  readonly isPluginEnabled: (id: string) => boolean;
  readonly t: TFunction;
}

export function useNoteBrainConnections({
  brainTableId,
  rawTableId,
  noteId,
  isEditor,
  isPluginEnabled,
  t,
}: NoteBrainConnectionsArgs) {
  const [reportOpen, setReportOpen] = useState(false);
  const [connectionsOpen, setConnectionsOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [lint, setLint] = useState<PluginLlmWikiMaintenanceResponse['lint'] | null>(null);
  const [activeNoteId, setActiveNoteId] = useState(noteId);
  const requestRef = useRef<{ noteId: string; controller: AbortController } | null>(null);

  // Reset the derived dialog state before displaying a different note.
  if (activeNoteId !== noteId) {
    setActiveNoteId(noteId);
    setReportOpen(false);
    setConnectionsOpen(false);
    setBusy(false);
    setError('');
    setLint(null);
  }

  useEffect(() => () => {
    const active = requestRef.current;
    if (active?.noteId === noteId) {
      requestRef.current = null;
      active.controller.abort();
    }
  }, [noteId]);

  const canSuggestConnections = Boolean(
    isEditor && brainTableId && rawTableId === brainTableId && noteId && isPluginEnabled('llm-wiki'),
  );

  const ownsRequest = (request: AbortController) => requestRef.current?.controller === request;

  const suggestConnections = async (): Promise<void> => {
    if (!canSuggestConnections || !brainTableId || requestRef.current) return;
    const request = new AbortController();
    requestRef.current = { noteId, controller: request };
    setConnectionsOpen(false);
    setBusy(true);
    setError('');
    setLint(null);
    setReportOpen(true);
    try {
      const config = await fetchPluginLlmWikiConfig(request.signal);
      request.signal.throwIfAborted();
      if (!config.validation.valid || config.brain.table_id !== brainTableId) {
        setError(t('llm_wiki.tools.unavailable'));
        return;
      }
      const response = await runPluginLlmWikiMaintenance(true, request.signal, [noteId]);
      request.signal.throwIfAborted();
      setLint(response.lint);
      setReportOpen(false);
      setConnectionsOpen(true);
    } catch (cause) {
      if (!request.signal.aborted) setError(apiErrorDetail(cause, t('settings.plugins.llm_wiki_error')));
    } finally {
      if (ownsRequest(request)) {
        requestRef.current = null;
        if (!request.signal.aborted) setBusy(false);
      }
    }
  };

  return {
    canSuggestConnections,
    noteConnectionsBusy: busy,
    noteConnectionsError: error,
    noteConnectionsLint: lint,
    noteConnectionsOpen: connectionsOpen,
    setNoteConnectionsOpen: setConnectionsOpen,
    noteConnectionsReportOpen: reportOpen,
    setNoteConnectionsReportOpen: setReportOpen,
    suggestNoteConnections: () => { void suggestConnections(); },
    noteConnectionsId: noteId,
  };
}
