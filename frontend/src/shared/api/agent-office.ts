import { readNdjsonRecords } from './ndjson';
import { transportFetch } from './transports';
import { readStorage } from '../platform/browser-storage';
import {
  USER_ID_STORAGE_KEY,
  VAULT_ID_STORAGE_KEY,
  WORKSPACE_ID_STORAGE_KEY,
} from './request-context';

export type RoomId = 'direction' | 'research' | 'editorial' | 'secretariat' | 'observatory';
export type AgentOfficeStatus =
  | 'idle'
  | 'working'
  | 'waiting_user'
  | 'blocked'
  | 'done'
  | 'error'
  | 'suspended';

export interface OfficeDeskSlot {
  readonly slot_id: string;
  readonly role: string;
  readonly x: number;
  readonly y: number;
  readonly agent_id: string;
  readonly label: string;
}

export interface OfficeProcessRef {
  readonly id: string;
  readonly name: string;
  readonly skill_id: string;
  readonly operation: string;
  readonly kind: 'workflow' | 'automation' | 'sop';
  readonly vault_path: string;
}

export interface OfficeDepartment {
  readonly id: RoomId;
  readonly name: string;
  readonly description: string;
  readonly room_image: string;
  readonly director_id: string;
  readonly member_ids: readonly string[];
  readonly vault_scope: readonly string[];
  readonly budget_monthly_eur: number | null;
  readonly operations: readonly string[];
  readonly processes: readonly OfficeProcessRef[];
  readonly desk_slots: readonly OfficeDeskSlot[];
  readonly board_slot: readonly [number, number];
}

export interface OfficeAgentState {
  readonly agent_id: string;
  readonly name: string;
  readonly department_id: RoomId;
  readonly role: string;
  readonly is_director: boolean;
  readonly status: AgentOfficeStatus;
  readonly provider: string;
  readonly model: string;
  readonly enabled: boolean;
  readonly suspended: boolean;
  readonly current_run_id: string;
  readonly current_operation: string;
  readonly summary: string;
  readonly owner_user_id: string;
  readonly private_to_owner: boolean;
  readonly pending_confirmations: number;
  readonly open_alerts: number;
  readonly progress_pct: number | null;
  readonly updated_at: number | null;
  readonly slot: OfficeDeskSlot | null;
}

export interface OfficeAttentionItem {
  readonly id: string;
  readonly kind: 'confirmation' | 'watchdog_alert' | 'retention_proposal' | 'workflow_chain';
  readonly department_id: RoomId;
  readonly agent_id: string;
  readonly run_id: string;
  readonly title: string;
  readonly summary: string;
  readonly action_id: string;
  readonly session_id: string;
  readonly created_at: number;
  readonly can_act: boolean;
}

export interface OfficeDepartmentSummary {
  readonly department: OfficeDepartment;
  readonly agents: readonly OfficeAgentState[];
  readonly active_count: number;
  readonly waiting_count: number;
  readonly blocked_count: number;
  readonly monthly_cost_usd: number;
  readonly monthly_api_equivalent_usd: number;
  readonly monthly_calls: number;
}

export interface OfficeNodePosition {
  readonly x: number;
  readonly y: number;
}

export interface OfficeDepartmentOverridePayload {
  readonly id: RoomId;
  readonly name?: string;
  readonly director_id?: string;
  readonly member_ids?: readonly string[];
  readonly vault_scope?: readonly string[];
  readonly budget_monthly_eur?: number | null;
}

export interface OfficeOrgUpdatePayload {
  readonly departments: readonly OfficeDepartmentOverridePayload[];
  readonly reports_to?: Readonly<Record<string, string>>;
  readonly node_positions?: Readonly<Record<string, OfficeNodePosition>>;
}

export interface OfficeSnapshot {
  readonly protocol_version: number;
  readonly workspace_id: string;
  readonly vault_path: string;
  readonly viewer_role: string;
  readonly generated_at: number;
  readonly revision: string;
  readonly departments: readonly OfficeDepartmentSummary[];
  readonly reports_to: Readonly<Record<string, string>>;
  readonly node_positions: Readonly<Record<string, OfficeNodePosition>>;
  readonly attention_items: readonly OfficeAttentionItem[];
  readonly active_chains: number;
  readonly total_working: number;
  readonly total_waiting: number;
  readonly total_blocked: number;
  readonly monthly_cost_usd: number;
  readonly monthly_api_equivalent_usd: number;
  readonly currency?: { readonly code: string; readonly symbol: string; readonly usd_rate: number };
}

export interface OfficeStreamEvent {
  readonly type: 'office_snapshot' | 'office_update' | 'heartbeat';
  readonly sequence: number;
  readonly timestamp: number;
  readonly snapshot?: OfficeSnapshot;
  readonly revision?: string;
}

export interface OfficeDepartmentUsageRow {
  readonly department_id: RoomId;
  readonly name: string;
  readonly calls: number;
  readonly tokens: number;
  readonly cost_usd: number;
  readonly api_equivalent_cost_usd: number;
  readonly share_pct: number;
  readonly budget_monthly_eur: number | null;
}

export interface OfficeSubscriptionRoiRow {
  readonly provider: string;
  readonly monthly_fee_usd: number;
  readonly api_equivalent_cost_usd: number;
  readonly net_savings_usd: number;
  readonly calls: number;
  readonly tokens: number;
}

export interface OfficeUserUsageRow {
  readonly user_id: string;
  readonly calls: number;
  readonly tokens: number;
  readonly cost_usd: number;
  readonly api_equivalent_cost_usd: number;
}

export interface OfficeUsageReport {
  readonly currency: { readonly code: string; readonly symbol: string; readonly usd_rate: number };
  readonly days: number;
  readonly start: string;
  readonly end: string;
  readonly total_cost_usd: number;
  readonly total_api_equivalent_cost_usd: number;
  readonly total_tokens: number;
  readonly departments: readonly OfficeDepartmentUsageRow[];
  readonly users: readonly OfficeUserUsageRow[];
  readonly subscription_roi: readonly OfficeSubscriptionRoiRow[];
}

export interface RoomDispatchPlan {
  readonly department_id: RoomId;
  readonly routing_mode: 'director_default' | 'explicit_mentions' | 'room_broadcast';
  readonly target_agent_ids: readonly string[];
  readonly participants: readonly string[];
  readonly unmatched_mentions: readonly string[];
  readonly clean_message: string;
}

export interface OfficeArtifactRef {
  readonly kind: 'note' | 'pdf' | 'image' | 'video' | 'table';
  readonly path: string;
  readonly title: string;
}

function officeHeaders(): Record<string, string> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  const vaultId = readStorage(VAULT_ID_STORAGE_KEY);
  const workspaceId = readStorage(WORKSPACE_ID_STORAGE_KEY);
  const userId = readStorage(USER_ID_STORAGE_KEY);
  if (vaultId) headers['X-Vault-Id'] = vaultId;
  if (workspaceId) headers['X-Workspace-Id'] = workspaceId;
  if (userId) headers['X-User-Id'] = userId;
  return headers;
}

export async function fetchOfficeSnapshot(signal?: AbortSignal): Promise<OfficeSnapshot> {
  const res = await transportFetch('/api/agent/office', {
    method: 'GET',
    credentials: 'include',
    headers: officeHeaders(),
    signal,
  });
  if (!res.ok) throw new Error(`Failed to load office snapshot (${res.status})`);
  return (await res.json()) as OfficeSnapshot;
}

export async function subscribeOfficeEvents(
  onEvent: (event: OfficeStreamEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const res = await transportFetch('/api/agent/office/events', {
    method: 'GET',
    credentials: 'include',
    headers: { ...officeHeaders(), Accept: 'application/x-ndjson' },
    signal,
  });
  if (!res.ok || !res.body) throw new Error(`Office stream unavailable (${res.status})`);
  for await (const record of readNdjsonRecords(res)) {
    onEvent(record as unknown as OfficeStreamEvent);
  }
}

export async function fetchOfficeUsage(days = 30, signal?: AbortSignal): Promise<OfficeUsageReport> {
  const tz = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
  const params = new URLSearchParams({ days: String(days), timezone: tz });
  const res = await transportFetch(`/api/agent/office/usage?${params.toString()}`, {
    method: 'GET',
    credentials: 'include',
    headers: officeHeaders(),
    signal,
  });
  if (!res.ok) throw new Error(`Failed to load office usage (${res.status})`);
  return (await res.json()) as OfficeUsageReport;
}

export async function resolveRoomMentions(
  departmentId: RoomId,
  message: string,
  existingParticipants: readonly string[],
): Promise<RoomDispatchPlan> {
  const res = await transportFetch(`/api/agent/office/rooms/${departmentId}/resolve-mentions`, {
    method: 'POST',
    credentials: 'include',
    headers: { ...officeHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({
      message,
      existing_participants: existingParticipants,
    }),
  });
  if (!res.ok) throw new Error(`Failed to resolve room mentions (${res.status})`);
  return (await res.json()) as RoomDispatchPlan;
}

export async function fetchRoomProcesses(
  departmentId: RoomId,
  signal?: AbortSignal,
): Promise<OfficeProcessRef[]> {
  const res = await transportFetch(`/api/agent/office/rooms/${departmentId}/processes`, {
    method: 'GET',
    credentials: 'include',
    headers: officeHeaders(),
    signal,
  });
  if (!res.ok) throw new Error(`Failed to load room processes (${res.status})`);
  return (await res.json()) as OfficeProcessRef[];
}

export async function extractOfficeArtifacts(text: string): Promise<OfficeArtifactRef[]> {
  const res = await transportFetch('/api/agent/office/artifacts/extract', {
    method: 'POST',
    credentials: 'include',
    headers: { ...officeHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify({ text }),
  });
  if (!res.ok) return [];
  return (await res.json()) as OfficeArtifactRef[];
}

export interface OfficeAgentCreatePayload {
  readonly name: string;
  readonly department_id: RoomId;
  readonly supervisor_id?: string;
  readonly persona?: string;
}

export interface OfficeAgentCreatedResponse {
  readonly agent_id: string;
  readonly name: string;
  readonly department_id: RoomId;
  readonly supervisor_id: string;
}

export async function updateOfficeOrg(payload: OfficeOrgUpdatePayload): Promise<void> {
  const res = await transportFetch('/api/agent/office/org', {
    method: 'PUT',
    credentials: 'include',
    headers: { ...officeHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to save office hierarchy (${res.status})`);
}

export async function createOfficeAgent(payload: OfficeAgentCreatePayload): Promise<OfficeAgentCreatedResponse> {
  const res = await transportFetch('/api/agent/office/agents', {
    method: 'POST',
    credentials: 'include',
    headers: { ...officeHeaders(), 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) throw new Error(`Failed to create agent (${res.status})`);
  return (await res.json()) as OfficeAgentCreatedResponse;
}
