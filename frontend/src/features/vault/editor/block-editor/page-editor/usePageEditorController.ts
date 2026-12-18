import { usePageEditorState } from './usePageEditorState';
import { usePageMetadata } from './usePageMetadata';
import { usePageProperties } from './usePageProperties';
import { usePropertyNavigation } from './usePropertyNavigation';
import { usePageLinks } from './usePageLinks';
import { usePageLayout } from './usePageLayout';
import { usePageContext } from './usePageContext';
import { useNoteComposer } from './useNoteComposer';
import { useNoteBrainConnections } from './useNoteBrainConnections';
import type { PageEditorProps } from './types';
export function usePageEditorController(props: PageEditorProps) {
  const s0 = usePageEditorState(props);
  const s1 = usePageMetadata({ ...s0 });
  const s2 = usePageProperties({ ...s0, ...s1 });
  const s3 = usePropertyNavigation({ ...s0, ...s1, ...s2 });
  const s4 = usePageLinks({ ...s0, ...s1, ...s2, ...s3 });
  const s5 = usePageLayout({ ...s0, ...s1, ...s2, ...s3, ...s4 });
  const s6 = usePageContext({ ...s0, ...s1, ...s2, ...s3, ...s4, ...s5 });
  const s7 = useNoteComposer({ ...s0, ...s1 });
  const storedNoteId = s0.metadata.id;
  const noteId = (typeof storedNoteId === 'string' && storedNoteId ? storedNoteId : s0.noteFilename).trim();
  const s8 = useNoteBrainConnections({
    brainTableId: s0.brainTableId,
    rawTableId: s2.rawTableId,
    noteId,
    isEditor: s0.isEditor,
    isPluginEnabled: s0.isPluginEnabled,
    t: s0.t,
  });
  return { ...s0, ...s1, ...s2, ...s3, ...s4, ...s5, ...s6, ...s7, ...s8, pageActions: {
    ...s7.pageActions,
    canEditWithAI: s0.isEditable && !s0.isEditLocked && !s0.isCodeView && !s7.composerLocked && s0.isPluginEnabled('ai-platform'),
    onEditWithAI: () => { s0.editorApiRef.current?.editWithAI?.(); },
    canSuggestConnections: s8.canSuggestConnections,
    onSuggestConnections: s8.suggestNoteConnections,
  } };
}
export type PageEditorController = ReturnType<typeof usePageEditorController>;
