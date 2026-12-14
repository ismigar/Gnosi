import { useEffect, useState, type Dispatch, type SetStateAction } from 'react';
import { useTranslation } from 'react-i18next';
import { readChatStreamReplay } from '../../../shared/api/chat-streaming';
import { isRecord } from '../model/agentChatMessageTypes';
import { assistantProfileSnapshot } from '../model/agentChatAuthor';
import { createChatStreamState } from './streamEventModel';
import { streamResponseMessage } from './streamResponseMessage';
import type { StoredChatMessage } from './sessionModel';

export function pendingTurn(messages: readonly StoredChatMessage[], profile: string) {
  const request = [...messages].reverse().find(row => row.role === 'user');
  const pending = request?.pendingStream;
  if (!isRecord(pending) || pending.profile !== profile || typeof request?.turnId !== 'string'
      || typeof pending.id !== 'string' || !/^[a-zA-Z0-9_-]{1,128}$/.test(pending.id)
      || typeof pending.started !== 'number' || Date.now() - pending.started >= 3600000 || pending.started > Date.now()
      || messages.some(row => row.turnId === request.turnId && (row.confirmation || row.errorCode))) return null;
  return { streamId: pending.id, turnId: request.turnId };
}

export function restoredReply(events: Awaited<ReturnType<typeof readChatStreamReplay>>, stream: string, turn: string) {
  if (!events?.length || events[0]?.type !== 'stream_open' || events.some((row, i) =>
    row.turn_id !== turn || row.stream_id !== stream || row.sequence !== i + 1
    || ['confirmation_required', 'error', 'clarification'].includes(String(row.type)))) return null;
  const last = events.at(-1);
  if (last?.type !== 'done' || last.has_response !== true) return null;
  const answer: unknown = [...events].reverse().find(row => row.type === 'message' || row.type === 'tool_start');
  if (!isRecord(answer) || answer.type !== 'message' || answer.role !== 'ai' || typeof answer.content !== 'string' || !answer.content.trim()
      || (isRecord(answer.verification) && (answer.verification.status === 'failed' || answer.verification.status === 'limited'))) return null;
  return answer;
}

export function useRestartRecovery(messages: readonly StoredChatMessage[], setMessages: Dispatch<SetStateAction<readonly StoredChatMessage[]>>,
  agentId: string, sessionId: string, profile: string, scope: string, enabled: boolean) {
  const { t } = useTranslation();
  const [recovering, setRecovering] = useState('');
  const pending = enabled ? pendingTurn(messages, profile) : null;
  const streamId = pending?.streamId;
  const turnId = pending?.turnId;
  useEffect(() => {
    if (!streamId || !turnId || !agentId || !sessionId) return;
    const controller = new AbortController();
    const { signal } = controller;
    queueMicrotask(() => { if (!signal.aborted) setRecovering(streamId); });
    const stopped = () => signal.aborted;
    async function read(id: string, turn: string) {
      for (let attempt = 0; attempt < 3 && !signal.aborted; attempt++) {
        const events = await readChatStreamReplay({ streamId: id, agentId, sessionId }, 0, signal);
        if (stopped() || events === null) return;
        const answer = restoredReply(events, id, turn);
        if (answer) {
          const state = createChatStreamState(assistantProfileSnapshot(answer.assistant_profile));
          setMessages(previous => {
            const current = pendingTurn(previous, profile);
            if (signal.aborted || current?.streamId !== id || current.turnId !== turn) return previous;
            return streamResponseMessage(previous, answer, state, { t, turnId: turn }).map(row =>
              row.turnId !== turn ? row : row.role === 'user' ? { ...row, pendingStream: undefined }
                : row.role === 'assistant' ? { ...row, recovered: true } : row);
          });
          return;
        }
        if (events.some(row => ['confirmation_required', 'error', 'done'].includes(String(row.type)))) return;
        if (attempt < 2) await new Promise(resolve => window.setTimeout(resolve, 750));
      }
    }
    void read(streamId, turnId).catch(() => undefined).finally(() => { if (!signal.aborted) setRecovering(''); });
    return () => { controller.abort(); };
  }, [streamId, turnId, agentId, sessionId, scope, profile, setMessages, t]);
  return Boolean(streamId && recovering === streamId);
}
