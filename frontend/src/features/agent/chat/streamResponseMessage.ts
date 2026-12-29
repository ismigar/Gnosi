import { boundedMemoryProvenance } from './memoryProvenance';
import { boundedTurnMetrics } from '../model/agentChatTiming';
import type { TFunction } from 'i18next';
import { boundedTransparencyMetadata, isRetryableErrorCode } from '../model/agentChatTransparency';
import { isRecord, type LooseRecord } from '../model/agentChatMessageTypes';
import type { StoredChatMessage } from './sessionModel';
import { definedTransparency, type ChatStreamState, type StreamEventContext } from './streamEventModel';

function streamError(data: LooseRecord, t: TFunction): string {
  let content = typeof data.content === 'string' ? data.content.trim() : '';
  const localized = Boolean(content) && typeof data.content_language === 'string'
    && ['ca', 'es', 'en', 'fr'].includes(data.content_language);
  if (localized) return `❌ ${t('chat.error_prefix', 'Error')}: ${content}`;
  content ||= t('errors.unknown', 'Unknown error');
  if (data.code === 'agent_model_unavailable') content = t('chat.agent_model_unavailable', 'The selected agent model is unavailable. Configure the agent and try again.');
  else if (data.code === 'agent_turn_timeout') content = t('chat.turn_timeout', 'The response exceeded the 120-second processing limit. Please try again.');
  else if (data.code === 'agent_loop_exhausted') content = t('chat.agent_loop_exhausted', 'The agent repeated the same operation and stopped safely. Refine the request or try again.');
  if (content.includes('rate_limit_exceeded')) content = t('chat.rate_limit_message', "You've exceeded this agent model's quota. Try a different agent or wait a few minutes.");
  return `❌ ${t('chat.error_prefix', 'Error')}: ${content}`;
}

export function streamResponseMessage(previous: readonly StoredChatMessage[], data: LooseRecord, state: ChatStreamState, context: Pick<StreamEventContext, 'turnId' | 't'>): readonly StoredChatMessage[] {
  const { t, turnId } = context;
  let insertAt: number | undefined;
  let replaceAt: number | undefined;
  for (let index = previous.length - 1; index >= 0; index -= 1) {
    const row = previous[index];
    if (row?.turnId !== turnId) continue;
    insertAt ??= index + 1;
    if (row.role === 'assistant' && !row.confirmation) {
      replaceAt = index;
      break;
    }
  }
  let message: StoredChatMessage = (replaceAt === undefined ? undefined : previous[replaceAt])
    ?? { role: 'assistant', content: '', llm: state.model, turnId, ...definedTransparency(state.transparency) };
  if (data.type === 'tool_start') {
    message = { ...message, content: t('chat.tool_start', '🛠️ *Calling tool: {{tool}}...*', { tool: data.tool }) };
  } else if (data.type === 'tool_end') {
    message = { ...message, content: data.awaiting_confirmation
      ? t('chat.tool_pending_confirmation', '🟡 *Tool {{tool}} is awaiting confirmation.*', { tool: data.tool })
      : t('chat.tool_end', '✅ *Tool {{tool}} finished.*', { tool: data.tool }) };
  } else if (data.type === 'message' || data.type === 'thought') {
    const responseMs = boundedTurnMetrics(data.timings)?.response_ms;
    const metadata = boundedTransparencyMetadata({
      plan: data.plan || message.plan || state.transparency.plan,
      privacy: data.privacy || message.privacy || state.transparency.privacy,
      verification: data.verification, citations: data.citations, freshness: data.freshness, job: data.job,
      explanation: data.explanation, quality: data.quality, conflicts: data.conflicts, evidence_security: data.evidence_security,
      gauntlet: data.gauntlet,
    });
    message = { ...message, ...(data.memory_provenance !== undefined ? { memory_provenance: boundedMemoryProvenance(data.memory_provenance) } : {}), ...(typeof data.content === 'string' && data.content ? { content: data.content } : {}), ...definedTransparency(metadata),
      ...(data.gauntlet !== undefined ? { gauntlet: metadata.gauntlet } : {}),
      ...(typeof responseMs === 'number' ? { processingMs: responseMs } : {}),
    };
  } else if (data.type === 'error') {
    const errorCode = typeof data.code === 'string' && data.code ? data.code : 'agent_error';
    message = { ...message, content: streamError(data, t), errorCode,
      retryable: Boolean(data.retryable) || isRetryableErrorCode(errorCode),
      ...(data.recovery !== null && typeof data.recovery === 'object' ? { recovery: data.recovery } : {}),
    };
  }
  const messages = [...previous];
  if (state.assistantProfile) message = { ...message, assistant_profile: state.assistantProfile };
  messages.splice(replaceAt ?? insertAt ?? previous.length, replaceAt === undefined ? 0 : 1, message);
  return messages;
}

/** Runtime configuration has an open payload; only fields consumed by status UI are refined. */
export function streamRuntime(data: LooseRecord, selection: ChatStreamState['model']) {
  // A local command reports whether this turn enabled a tool. It never probes the configured model.
  const localCommand = selection?.provider === 'local' && (selection.mode === 'routine' || selection.mode === 'page_format');
  const supportsTools = typeof data.supports_tools === 'boolean' ? data.supports_tools : null;
  const strings = (value: unknown) => Array.isArray(value) ? value.filter((item: unknown): item is string => typeof item === 'string') : undefined;
  return {
    ...data,
    active_skill_ids: strings(data.active_skill_ids), missing_skill_ids: strings(data.missing_skill_ids), unavailable_tool_ids: strings(data.unavailable_tool_ids),
    supports_tools: localCommand && supportsTools === false ? null : supportsTools,
    tool_count: typeof data.tool_count === 'number' || typeof data.tool_count === 'string' ? data.tool_count : null,
  };
}

export function selectedStreamModel(data: LooseRecord) {
  const strategy = isRecord(data.strategy) ? data.strategy : null;
  return {
    mode: typeof data.mode === 'string' && data.mode ? data.mode : 'agent_default',
    provider: typeof data.provider === 'string' ? data.provider : undefined,
    model: typeof data.model === 'string' ? data.model : undefined,
    strategy: strategy ? { ...strategy, mode: typeof strategy.mode === 'string' ? strategy.mode : undefined } : undefined,
  };
}
