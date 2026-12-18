import { useEffect, useState } from 'react';
import { fetchEditorialIndexContext, type EditorialIndexContext } from '../../../../../shared/api/resource-processing';
import { ResumeEditorialSelection } from './ResumeEditorialSelection';
import type { PageEditorController } from './usePageEditorController';

export function ManagedIndexReview({ context }: { context: PageEditorController }) {
  const { brainTableId, currentTableId, isEditor, isPluginEnabled, noteFilename, onRefreshNotes } = context;
  const enabled = Boolean(isEditor && brainTableId && currentTableId === brainTableId && isPluginEnabled('llm-wiki'));
  const [lookup, setLookup] = useState<{ page: string; result: EditorialIndexContext } | null>(null);

  useEffect(() => {
    if (!enabled || !noteFilename) return;
    const controller = new AbortController();
    void fetchEditorialIndexContext(noteFilename, controller.signal).then(result => {
      if (!controller.signal.aborted) setLookup({ page: noteFilename, result });
    }).catch(() => {
      if (!controller.signal.aborted) setLookup(null);
    });
    return () => { controller.abort(); };
  }, [enabled, noteFilename]);

  const result = enabled && lookup?.page === noteFilename ? lookup.result : null;
  if (!result?.resource_id || !result.source_table_id) return null;
  return <ResumeEditorialSelection key={noteFilename} resource={result.resource_id}
    source={result.source_table_id} onUpdated={onRefreshNotes} />;
}
