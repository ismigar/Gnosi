import { motion } from 'framer-motion';
import { ClipboardList, Crown, Lock } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type {
  AgentOfficeStatus,
  OfficeAgentState,
  OfficeDepartmentSummary,
} from '../../shared/api/agent-office';
import { translateRoomDescription, translateRoomName } from './officeI18n';

interface IsometricRoomStageProps {
  readonly summary: OfficeDepartmentSummary;
  readonly currency?: { readonly code: string; readonly symbol: string; readonly usd_rate: number };
  readonly selectedAgentId: string;
  readonly onSelectAgent: (agent: OfficeAgentState) => void;
  readonly onOpenProcesses: () => void;
}

export function statusLabel(status: AgentOfficeStatus, t: (k: string, d: string) => string): string {
  switch (status) {
    case 'working':
      return t('office.status_working', 'Working');
    case 'waiting_user':
      return t('office.status_waiting', 'Waiting for you');
    case 'blocked':
      return t('office.status_blocked', 'Blocked');
    case 'error':
      return t('office.status_error', 'Needs attention');
    case 'done':
      return t('office.status_done', 'Done');
    case 'suspended':
      return t('office.status_suspended', 'Inactive seat');
    default:
      return t('office.status_idle', 'Ready');
  }
}

export function providerBadgeLabel(provider: string): string {
  const normalized = (provider || '').trim().toLowerCase();
  if (!normalized) return 'Auto';
  if (normalized === 'claude-cli') return 'Claude CLI';
  if (normalized === 'codex-cli') return 'Codex CLI';
  if (normalized === 'openai') return 'OpenAI';
  if (normalized === 'anthropic') return 'Anthropic';
  if (normalized === 'openrouter') return 'OpenRouter';
  if (normalized === 'deepseek') return 'DeepSeek';
  if (normalized === 'ollama') return 'Ollama';
  return provider;
}

export function IsometricRoomStage({
  summary,
  currency,
  selectedAgentId,
  onSelectAgent,
  onOpenProcesses,
}: IsometricRoomStageProps) {
  const { t, i18n } = useTranslation();
  const currencyCode = currency?.code || 'EUR';
  const usdRate = currency?.usd_rate || 1;
  const formatMoney = (usdValue: number): string => {
    const converted = usdValue * usdRate;
    return new Intl.NumberFormat(i18n.resolvedLanguage, {
      style: 'currency',
      currency: currencyCode,
      ...(Math.abs(converted) > 0 && Math.abs(converted) < 1 ? { maximumFractionDigits: 4 } : {}),
    }).format(converted);
  };
  const { department, agents } = summary;
  const [boardX, boardY] = department.board_slot;
  const roomName = translateRoomName(department.id, department.name, t);
  const roomDesc = translateRoomDescription(department.id, department.description, t);

  return (
    <section
      className="gnosi-office-stage-card"
      aria-label={t('office.room_stage_aria', '{{room}} isometric room', { room: roomName })}
    >
      <div className="gnosi-office-stage-frame">
        <img
          src={department.room_image}
          alt={roomName}
          className="gnosi-office-stage-img"
          draggable={false}
        />

        <button
          type="button"
          className="gnosi-office-board-pin"
          style={{ left: `${boardX}%`, top: `${boardY}%` }}
          onClick={onOpenProcesses}
          title={t('office.processes_board_title', 'Room processes & SOPs')}
        >
          <ClipboardList size={14} aria-hidden="true" />
          <span>
            {t('office.processes_count', '{{count}} processes', {
              count: department.processes.length,
            })}
          </span>
        </button>

        {agents.map((agent, index) => {
          const x = agent.slot?.x ?? 25 + index * 20;
          const y = agent.slot?.y ?? 55;
          const isSelected = agent.agent_id === selectedAgentId;
          const isPulsing = agent.status === 'working' || agent.status === 'waiting_user';

          return (
            <motion.button
              key={agent.agent_id}
              type="button"
              className="gnosi-office-desk-pin"
              data-selected={isSelected}
              data-status={agent.status}
              style={{ left: `${x}%`, top: `${y}%` }}
              onClick={() => onSelectAgent(agent)}
              animate={isPulsing ? { y: [0, -3, 0] } : { y: 0 }}
              transition={isPulsing ? { duration: 2.2, repeat: Infinity, ease: 'easeInOut' } : undefined}
              aria-pressed={isSelected}
              aria-label={`${agent.name} — ${statusLabel(agent.status, t)}`}
            >
              <span className="gnosi-office-pin-header">
                {agent.is_director && <Crown size={13} aria-hidden="true" />}
                {agent.private_to_owner && <Lock size={12} aria-hidden="true" />}
                <span>{agent.name}</span>
              </span>
              <span className="gnosi-office-status-pill" data-status={agent.status}>
                {statusLabel(agent.status, t)}
              </span>
              <span className="gnosi-office-pin-meta">
                <span>{providerBadgeLabel(agent.provider)}</span>
                {agent.model ? <span>· {agent.model}</span> : null}
              </span>
            </motion.button>
          );
        })}
      </div>

      <div className="gnosi-office-stage-footer">
        <span>{roomDesc}</span>
        <span>
          {t('office.room_monthly_summary', 'Month: {{cost}} (API eq. {{equiv}}) · {{calls}} calls', {
            cost: formatMoney(summary.monthly_cost_usd),
            equiv: formatMoney(summary.monthly_api_equivalent_usd),
            calls: summary.monthly_calls,
          })}
        </span>
      </div>
    </section>
  );
}
