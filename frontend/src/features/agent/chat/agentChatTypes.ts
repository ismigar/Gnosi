import type { ChatStreamRequest } from '../../../shared/api/chat-streaming';

export interface AgentChatProps {
  readonly openRequest?: { readonly sessionId?: string; readonly agentId?: string };
  readonly storageIdentity?: string;
  readonly contextRefs?: Readonly<NonNullable<ChatStreamRequest['context_refs']>>;
  readonly embedded?: boolean;
  readonly forcedSessionId?: string;
  readonly forcedAgentId?: string;
  readonly notebookId?: string;
  readonly conversationMode?: string;
  readonly readOnly?: boolean;
  readonly initiallyOpen?: boolean;
}
