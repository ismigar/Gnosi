import { agentChatStorageScope } from '../model/agentConfirmationUtils';
import { isRecord } from '../model/agentChatMessageTypes';
import { readChatStorage, scopedChatStorageKey, writeChatStorage } from './chatPersistence';
import { CHAT_SESSIONS_KEY } from './sessionModel';
import { parseStoredSessions } from './sessionRestore';

export function prepareNotebookConversationCacheClear(sessionId: string, userId: string): () => boolean {
    const scope = agentChatStorageScope({
        vaultId: readChatStorage('gnosi_active_vault'),
        workspaceId: readChatStorage('gnosi_workspace_id'),
        userId,
    });
    const key = scopedChatStorageKey(CHAT_SESSIONS_KEY, scope);

    // Capture the scope before the remote request, but preserve other sessions' latest state.
    return () => {
        const sessions = parseStoredSessions(readChatStorage(key));
        if (!Array.isArray(sessions) || !sessions.some(row => isRecord(row) && row.id === sessionId)) return true;
        const updated = sessions.map((row: unknown) =>
            isRecord(row) && row.id === sessionId ? { ...row, messages: [] } : row);
        return writeChatStorage(key, JSON.stringify(updated));
    };
}
