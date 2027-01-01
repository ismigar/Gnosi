import { motion } from 'framer-motion';
import { ClipboardList, Crown, Lock } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import type {
  OfficeAgentState,
  OfficeDepartmentSummary,
  RoomId,
} from '../../shared/api/agent-office';
import { statusLabel, providerBadgeLabel } from './IsometricRoomStage';
import { translateProcessName, translateRoomName } from './officeI18n';

interface WholeOfficeStageProps {
  readonly departments: readonly OfficeDepartmentSummary[];
  readonly currency?: { readonly code: string; readonly symbol: string; readonly usd_rate: number };
  readonly focusedRoomId: RoomId;
  readonly selectedAgentId: string;
  readonly onSelectAgent: (agent: OfficeAgentState) => void;
  readonly onEnterRoom: (roomId: RoomId) => void;
  readonly onInspectRoomProcesses: (roomId: RoomId) => void;
}

interface RoomFloorplanLayout {
  readonly label: readonly [number, number];
  readonly board: readonly [number, number];
  readonly desks: readonly (readonly [number, number])[];
}

const WHOLE_OFFICE_LAYOUT: Record<RoomId, RoomFloorplanLayout> = {
  direction: {
    label: [36, 11],
    board: [45, 19],
    desks: [
      [38, 29],
      [31, 38],
      [46, 36],
      [37, 43],
    ],
  },
  research: {
    label: [71, 14],
    board: [61, 25],
    desks: [
      [63, 36],
      [72, 31],
      [69, 47],
      [78, 43],
      [60, 44],
    ],
  },
  editorial: {
    label: [18, 39],
    board: [30, 46],
    desks: [
      [25, 62],
      [14, 58],
      [21, 52],
      [17, 71],
      [29, 75],
    ],
  },
  secretariat: {
    label: [49, 56],
    board: [40, 65],
    desks: [
      [43, 76],
      [55, 76],
      [48, 84],
      [49, 67],
    ],
  },
  observatory: {
    label: [83, 47],
    board: [76, 56],
    desks: [
      [84, 67],
      [73, 73],
      [84, 77],
      [77, 83],
    ],
  },
};

function resolveFloorplanDesk(roomId: RoomId, index: number): readonly [number, number] {
  const layout = WHOLE_OFFICE_LAYOUT[roomId];
  const preset = layout.desks[index];
  if (preset) return preset;
  const overflow = index - layout.desks.length;
  const anchor = layout.desks[0] ?? layout.label;
  const col = overflow % 2;
  const row = Math.floor(overflow / 2);
  return [
    Math.min(92, Math.max(8, anchor[0] + (col === 0 ? -5 : 5))),
    Math.min(90, Math.max(12, anchor[1] + 7 + row * 7)),
  ];
}

export function WholeOfficeStage({
  departments,
  currency,
  focusedRoomId,
  selectedAgentId,
  onSelectAgent,
  onEnterRoom,
  onInspectRoomProcesses,
}: WholeOfficeStageProps) {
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

  const totals = departments.reduce(
    (acc, item) => ({
      cost: acc.cost + item.monthly_cost_usd,
      equiv: acc.equiv + item.monthly_api_equivalent_usd,
      calls: acc.calls + item.monthly_calls,
    }),
    { cost: 0, equiv: 0, calls: 0 },
  );

  return (
    <section
      className="gnosi-office-stage-card gnosi-office-whole-card"
      aria-label={t('office.whole_office_aria', 'Whole office floorplan')}
    >
      <div className="gnosi-office-stage-frame gnosi-office-whole-frame">
        <img
          src="/office/rooms/whole-office.jpg"
          alt={t('office.whole_office_aria', 'Whole office floorplan')}
          className="gnosi-office-stage-img"
          draggable={false}
        />

        {departments.map((item) => {
          const roomId = item.department.id;
          const layout = WHOLE_OFFICE_LAYOUT[roomId];
          if (!layout) return null;
          const roomName = translateRoomName(roomId, item.department.name, t);
          const isFocusedRoom = roomId === focusedRoomId;
          const processTitles = item.department.processes
            .map((proc) => translateProcessName(proc.id, proc.name, t))
            .join(' · ');

          return (
            <div key={roomId} className="gnosi-office-whole-room-layer">
              <button
                type="button"
                className="gnosi-office-whole-room-tag"
                data-focused={isFocusedRoom}
                style={{ left: `${layout.label[0]}%`, top: `${layout.label[1]}%` }}
                onClick={() => onEnterRoom(roomId)}
                title={t('office.enter_room', 'Open {{room}}', { room: roomName })}
              >
                <span>{roomName}</span>
                <span className="gnosi-office-badge">{item.agents.length}</span>
              </button>

              {item.department.processes.length > 0 ? (
                <button
                  type="button"
                  className="gnosi-office-whole-proc-pin"
                  style={{ left: `${layout.board[0]}%`, top: `${layout.board[1]}%` }}
                  onClick={() => onInspectRoomProcesses(roomId)}
                  title={`${t('office.processes_board_title', 'Room processes & SOPs')}: ${processTitles}`}
                  aria-label={`${roomName} — ${t('office.processes_count', '{{count}} processes', {
                    count: item.department.processes.length,
                  })}`}
                >
                  <ClipboardList size={12} aria-hidden="true" />
                  <span>{item.department.processes.length}</span>
                </button>
              ) : null}

              {item.agents.map((agent, index) => {
                const [x, y] = resolveFloorplanDesk(roomId, index);
                const isSelected = agent.agent_id === selectedAgentId;
                const isPulsing = agent.status === 'working' || agent.status === 'waiting_user';
                const statusText = statusLabel(agent.status, t);

                return (
                  <motion.button
                    key={agent.agent_id}
                    type="button"
                    className="gnosi-office-whole-agent-pin"
                    data-selected={isSelected}
                    data-status={agent.status}
                    style={{ left: `${x}%`, top: `${y}%` }}
                    onClick={() => onSelectAgent(agent)}
                    animate={isPulsing ? { y: [0, -2.5, 0] } : { y: 0 }}
                    transition={
                      isPulsing ? { duration: 2.2, repeat: Infinity, ease: 'easeInOut' } : undefined
                    }
                    aria-pressed={isSelected}
                    title={`${agent.name} — ${statusText} · ${providerBadgeLabel(agent.provider)}${agent.model ? ` · ${agent.model}` : ''}`}
                    aria-label={`${agent.name} (${roomName}) — ${statusText}`}
                  >
                    <span className="gnosi-office-mini-dot" data-status={agent.status} aria-hidden="true" />
                    {agent.is_director && <Crown size={11} aria-hidden="true" />}
                    {agent.private_to_owner && <Lock size={10} aria-hidden="true" />}
                    <span className="gnosi-office-whole-agent-name">{agent.name}</span>
                  </motion.button>
                );
              })}
            </div>
          );
        })}
      </div>

      <div className="gnosi-office-stage-footer">
        <span>
          {t(
            'office.whole_office_hint',
            'Click any agent or process badge to inspect it, or click a room label to zoom in.',
          )}
        </span>
        <span>
          {t('office.room_monthly_summary', 'Month: {{cost}} (API eq. {{equiv}}) · {{calls}} calls', {
            cost: formatMoney(totals.cost),
            equiv: formatMoney(totals.equiv),
            calls: totals.calls,
          })}
        </span>
      </div>
    </section>
  );
}
