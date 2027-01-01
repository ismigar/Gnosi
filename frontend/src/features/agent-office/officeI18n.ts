import type { TFunction } from 'i18next';
import type { RoomId } from '../../shared/api/agent-office';

const DEFAULT_ROOM_NAMES: Readonly<Record<RoomId, string>> = {
  direction: 'Direction & Operations',
  research: 'Library & Research',
  editorial: 'Editorial & Publishing',
  secretariat: 'Secretariat & Relations',
  observatory: 'Observatory & Media',
};

const PROCESS_KEY_MAP: Readonly<Record<string, string>> = {
  'core.gnosi-project-status': 'project_status',
  'core.gnosi-weekly-review': 'weekly_review',
  'core.gnosi-notion-migration': 'notion_migration',
  'core.gnosi-research-dossier': 'research_dossier',
  'plugin.llm-wiki.maintain': 'knowledge_maintenance',
  'core.gnosi-knowledge-capture': 'knowledge_capture',
  'core.gnosi-translation-workflow': 'translation_workflow',
  'core.gnosi-social-publishing': 'social_publishing',
  'core.gnosi-inbox-triage': 'inbox_triage',
  'core.gnosi-meeting-preparation': 'meeting_preparation',
  'core.gnosi-relationship-brief': 'relationship_brief',
  'core.gnosi-follow-up-manager': 'follow_up_manager',
  'core.gnosi-daily-briefing': 'daily_briefing',
  'core.gnosi-reader-topic-evolution': 'reader_topic_evolution',
};

export function translateRoomName(roomId: RoomId, rawName: string, t: TFunction): string {
  // Preserve explicit admin-customized names; translate canonical built-in room names.
  if (rawName && DEFAULT_ROOM_NAMES[roomId] && rawName !== DEFAULT_ROOM_NAMES[roomId]) {
    return rawName;
  }
  return t(`office.rooms.${roomId}.name`, rawName);
}

export function translateRoomDescription(roomId: RoomId, rawDesc: string, t: TFunction): string {
  return t(`office.rooms.${roomId}.description`, rawDesc);
}

export function translateProcessName(procId: string, rawName: string, t: TFunction): string {
  const key = PROCESS_KEY_MAP[procId];
  if (!key) return rawName;
  return t(`office.processes.${key}`, rawName);
}

export function translateProcessKind(kind: 'workflow' | 'automation' | 'sop', t: TFunction): string {
  return t(`office.process_kind.${kind}`, kind.toUpperCase());
}

export function translateAgentRole(role: string, isDirector: boolean, t: TFunction): string {
  if (isDirector) return t('office.role_director', 'Room Director');
  return t(`office.roles.${role}`, role);
}

export function translateRoutingMode(
  mode: 'director_default' | 'explicit_mentions' | 'room_broadcast',
  t: TFunction,
): string {
  return t(`office.routing_mode.${mode}`, mode);
}
