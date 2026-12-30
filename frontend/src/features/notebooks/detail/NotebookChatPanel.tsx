import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { useTranslation } from 'react-i18next';
import type { NotebookController } from './useNotebookController';
import { BookOpen } from 'lucide-react';
import { AgentChat } from '../../agent';
import { isEmptyNotebook, isIndexing, notebookChatContext, notebookStorageIdentity } from './notebookModel';

export default function NotebookChatPanel({ controller }: { controller: NotebookController }) {
    const { t } = useTranslation();
    const { notebook, mobileTab, useResponsiveTabs, selectedSourceIds, chatOptionsLoaded, chatEpoch } = controller;
    const selectedSourceCount = chatOptionsLoaded ? selectedSourceIds.size : notebook.source_counts.available;
    const chatContext = notebookChatContext(notebook, chatOptionsLoaded, selectedSourceIds);
    const indexing = isIndexing(notebook);
    const empty = isEmptyNotebook(notebook);
    return (
                <section
                    id="notebook-chat-panel"
                    className={`notebook-chat-panel notebook-mobile-tabpanel ${mobileTab === 'chat' ? 'is-mobile-active' : ''}`}
                    role={useResponsiveTabs ? 'tabpanel' : undefined}
                    aria-labelledby={useResponsiveTabs ? 'notebook-chat-tab' : undefined}
                    hidden={useResponsiveTabs && mobileTab !== 'chat'}
                >
                    {notebook.chat_ready ? (
                        <>
                            <div className="notebook-chat-context-bar">
                                <div>
                                    <BookOpen size={15} aria-hidden="true" />
                                    <span>
                                        {t('notebooks.chat_context_summary', '{{sources}} sources', { sources: selectedSourceCount })}
                                    </span>
                                </div>
                            </div>
                            {selectedSourceCount > 0 ? (
                                <AgentChat
                                    key={`${notebook.conversation_session_id}:${String(chatEpoch)}`}
                                    embedded
                                    storageIdentity={notebookStorageIdentity()}
                                    forcedSessionId={notebook.conversation_session_id}
                                    notebookId={notebook.id}
                                    conversationMode={notebook.conversation_mode}
                                    contextRefs={chatContext}
                                    readOnly={!notebook.can_chat}
                                />
                            ) : (
                                <div className="notebook-chat-blocked"><BookOpen size={26} /><h2>{t('notebooks.no_chat_sources_title', 'Choose at least one source')}</h2><p>{t('notebooks.no_chat_sources_description', 'Select sources from this notebook or add another notebook to start a grounded conversation.')}</p></div>
                            )}
                        </>
                    ) : (
                        <div className="notebook-chat-blocked">
                            {indexing ? <BusySpinner size={26} /> : <BookOpen size={26} aria-hidden="true" />}
                            <h2>{indexing
                                ? t('notebooks.chat_preparing_title', 'Preparing the first sources')
                                : t('notebooks.chat_unavailable_title', 'No sources are available yet')}</h2>
                            <p>{t('notebooks.chat_preparing_description', 'Conversation becomes available when at least one source has been indexed.')}</p>
                            {empty && useResponsiveTabs && notebook.can_manage && (
                                <button type="button" className="gnosi-button gnosi-button--primary mt-3" onClick={() => { controller.setShowAdd(true); }}>
                                    {t('notebooks.add_first_source', 'Add the first source')}
                                </button>
                            )}
                        </div>
                    )}
                </section>

    );
}
