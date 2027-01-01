import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent, type PointerEvent } from 'react';
import { Crown, Link2, RotateCcw, Save, Settings, UserPlus } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import {
  createOfficeAgent,
  updateOfficeOrg,
  type OfficeAgentState,
  type OfficeDepartmentOverridePayload,
  type OfficeNodePosition,
  type OfficeSnapshot,
  type RoomId,
} from '../../shared/api/agent-office';
import { toast } from '../../shared/notifications/toast';
import { providerBadgeLabel, statusLabel } from './IsometricRoomStage';
import { translateRoomName } from './officeI18n';

interface OfficeOrgChartProps {
  readonly snapshot: OfficeSnapshot;
  readonly selectedAgentId: string;
  readonly onSelectAgent: (agent: OfficeAgentState) => void;
  readonly onOpenAgentSettings: (agentId: string) => void;
  readonly onSaved: () => void;
}

const NODE_WIDTH = 220;
const NODE_HEIGHT = 112;
const CANVAS_WIDTH = 1320;
const CANVAS_HEIGHT = 760;

function createsCycle(edges: Readonly<Record<string, string>>, childId: string, parentId: string): boolean {
  if (childId === parentId) return true;
  let cursor: string | undefined = parentId;
  const seen = new Set<string>([childId]);
  let steps = 0;
  while (cursor && steps < 64) {
    if (seen.has(cursor)) return true;
    seen.add(cursor);
    cursor = edges[cursor];
    steps += 1;
  }
  return false;
}

function defaultTreeLayout(snapshot: OfficeSnapshot): Record<string, OfficeNodePosition> {
  const positions: Record<string, OfficeNodePosition> = {};
  const direction = snapshot.departments.find((d) => d.department.id === 'direction');
  const rootId = direction?.department.director_id || snapshot.departments[0]?.department.director_id || '';
  if (rootId) {
    positions[rootId] = { x: CANVAS_WIDTH / 2 - NODE_WIDTH / 2, y: 28 };
  }

  const otherDepts = snapshot.departments.filter((d) => d.department.id !== 'direction');
  const colSpacing = CANVAS_WIDTH / Math.max(1, otherDepts.length);

  otherDepts.forEach((deptSummary, colIdx) => {
    const centerX = colSpacing * colIdx + colSpacing / 2 - NODE_WIDTH / 2;
    const dirId = deptSummary.department.director_id;
    if (dirId && !positions[dirId]) {
      positions[dirId] = { x: Math.max(16, Math.min(CANVAS_WIDTH - NODE_WIDTH - 16, centerX)), y: 200 };
    }
    const members = deptSummary.agents.filter((a) => a.agent_id !== dirId);
    members.forEach((member, rowIdx) => {
      if (!positions[member.agent_id]) {
        positions[member.agent_id] = {
          x: Math.max(16, Math.min(CANVAS_WIDTH - NODE_WIDTH - 16, centerX + (rowIdx % 2 === 1 ? 18 : -18))),
          y: 365 + rowIdx * 138,
        };
      }
    });
  });

  // Also place extra direction members (if any) cleanly on top-right/left wings.
  const dirExtras = (direction?.agents ?? []).filter((a) => a.agent_id !== rootId);
  dirExtras.forEach((agent, idx) => {
    if (!positions[agent.agent_id]) {
      const side = idx % 2 === 0 ? -1 : 1;
      const offset = (Math.floor(idx / 2) + 1) * 260;
      positions[agent.agent_id] = {
        x: Math.max(16, Math.min(CANVAS_WIDTH - NODE_WIDTH - 16, CANVAS_WIDTH / 2 - NODE_WIDTH / 2 + side * offset)),
        y: 36,
      };
    }
  });

  return positions;
}

export function OfficeOrgChart({
  snapshot,
  selectedAgentId,
  onSelectAgent,
  onOpenAgentSettings,
  onSaved,
}: OfficeOrgChartProps) {
  const { t } = useTranslation();
  const canEdit = snapshot.viewer_role === 'admin' || snapshot.viewer_role === 'owner';

  const allAgents = useMemo(
    () => snapshot.departments.flatMap((d) => d.agents),
    [snapshot.departments],
  );

  const initialRoomByAgent = useMemo(() => {
    const map: Record<string, RoomId> = {};
    for (const d of snapshot.departments) {
      for (const a of d.agents) {
        map[a.agent_id] = d.department.id;
      }
    }
    return map;
  }, [snapshot.departments]);

  const initialDirectorByRoom = useMemo(() => {
    const map: Record<RoomId, string> = {
      direction: '',
      research: '',
      editorial: '',
      secretariat: '',
      observatory: '',
    };
    for (const d of snapshot.departments) {
      map[d.department.id] = d.department.director_id;
    }
    return map;
  }, [snapshot.departments]);

  const [positions, setPositions] = useState<Record<string, OfficeNodePosition>>(() => ({
    ...defaultTreeLayout(snapshot),
    ...snapshot.node_positions,
  }));
  const [reportsTo, setReportsTo] = useState<Record<string, string>>(() => ({ ...snapshot.reports_to }));
  const [roomByAgent, setRoomByAgent] = useState<Record<string, RoomId>>(() => ({ ...initialRoomByAgent }));
  const [directorByRoom, setDirectorByRoom] = useState<Record<RoomId, string>>(() => ({ ...initialDirectorByRoom }));
  const [linkingParentId, setLinkingParentId] = useState<string>('');
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [createOpen, setCreateOpen] = useState(false);
  const [newName, setNewName] = useState('');
  const [newRoom, setNewRoom] = useState<RoomId>('direction');
  const [newSupervisor, setNewSupervisor] = useState('');
  const [newPersona, setNewPersona] = useState('');
  const [creating, setCreating] = useState(false);

  // Sync fresh server state when clean
  useEffect(() => {
    if (dirty) return;
    setPositions({ ...defaultTreeLayout(snapshot), ...snapshot.node_positions });
    setReportsTo({ ...snapshot.reports_to });
    setRoomByAgent({ ...initialRoomByAgent });
    setDirectorByRoom({ ...initialDirectorByRoom });
  }, [snapshot, initialRoomByAgent, initialDirectorByRoom, dirty]);

  const canvasRef = useRef<HTMLDivElement | null>(null);
  const dragStateRef = useRef<{
    agentId: string;
    startClientX: number;
    startClientY: number;
    originX: number;
    originY: number;
  } | null>(null);

  const handlePointerDown = useCallback(
    (event: PointerEvent<HTMLDivElement>, agentId: string) => {
      if (!canEdit) return;
      const target = event.target as HTMLElement;
      if (target.closest('button, select, input')) return;
      const pos = positions[agentId] ?? { x: 40, y: 40 };
      dragStateRef.current = {
        agentId,
        startClientX: event.clientX,
        startClientY: event.clientY,
        originX: pos.x,
        originY: pos.y,
      };
      event.currentTarget.setPointerCapture(event.pointerId);
    },
    [canEdit, positions],
  );

  const handlePointerMove = useCallback((event: PointerEvent<HTMLDivElement>, agentId: string) => {
    const drag = dragStateRef.current;
    if (!drag || drag.agentId !== agentId) return;
    const dx = event.clientX - drag.startClientX;
    const dy = event.clientY - drag.startClientY;
    if (Math.abs(dx) < 2 && Math.abs(dy) < 2) return;
    const nextX = Math.max(12, Math.min(CANVAS_WIDTH - NODE_WIDTH - 12, Math.round(drag.originX + dx)));
    const nextY = Math.max(12, Math.min(CANVAS_HEIGHT - NODE_HEIGHT - 12, Math.round(drag.originY + dy)));
    setPositions((prev) => ({ ...prev, [agentId]: { x: nextX, y: nextY } }));
    setDirty(true);
  }, []);

  const handlePointerUp = useCallback((event: PointerEvent<HTMLDivElement>, agentId: string) => {
    if (dragStateRef.current?.agentId === agentId) {
      dragStateRef.current = null;
      if (event.currentTarget.hasPointerCapture(event.pointerId)) {
        event.currentTarget.releasePointerCapture(event.pointerId);
      }
    }
  }, []);

  const handleSetSupervisor = useCallback(
    (childId: string, parentId: string) => {
      if (!parentId) {
        setReportsTo((prev) => {
          const next = { ...prev };
          delete next[childId];
          return next;
        });
        setDirty(true);
        return;
      }
      if (createsCycle(reportsTo, childId, parentId)) {
        toast.error(t('office.org_cycle_error', 'Cannot create a circular reporting loop.'));
        return;
      }
      setReportsTo((prev) => ({ ...prev, [childId]: parentId }));
      setDirty(true);
    },
    [reportsTo, t],
  );

  const handleMoveAgentRoom = useCallback((agentId: string, nextRoom: RoomId) => {
    setRoomByAgent((prev) => ({ ...prev, [agentId]: nextRoom }));
    setDirty(true);
  }, []);

  const handlePromoteDirector = useCallback((agentId: string, room: RoomId) => {
    setDirectorByRoom((prev) => ({ ...prev, [room]: agentId }));
    setDirty(true);
  }, []);

  const handleAutoLayout = useCallback(() => {
    setPositions(defaultTreeLayout(snapshot));
    setDirty(true);
  }, [snapshot]);

  const handleCreateAgent = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = newName.trim();
    if (!trimmed) return;
    setCreating(true);
    try {
      const created = await createOfficeAgent({
        name: trimmed,
        department_id: newRoom,
        supervisor_id: newSupervisor || directorByRoom[newRoom] || '',
        persona: newPersona.trim(),
      });
      setNewName('');
      setNewPersona('');
      setCreateOpen(false);
      toast.success(t('office.org_agent_created', 'Agent "{{name}}" created and added to the hierarchy.', { name: created.name }));
      onSaved();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('office.org_create_error', 'Could not create agent.'));
    } finally {
      setCreating(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const departments: OfficeDepartmentOverridePayload[] = snapshot.departments.map((d) => {
        const roomId = d.department.id;
        const assigned = allAgents.map((a) => a.agent_id).filter((aid) => roomByAgent[aid] === roomId);
        const currentDir = directorByRoom[roomId];
        const directorId = assigned.includes(currentDir) ? currentDir : (assigned[0] || d.department.director_id);
        const memberIds = assigned.filter((aid) => aid !== directorId);
        return {
          id: roomId,
          director_id: directorId,
          member_ids: memberIds,
        };
      });
      await updateOfficeOrg({
        departments,
        reports_to: reportsTo,
        node_positions: positions,
      });
      setDirty(false);
      setLinkingParentId('');
      toast.success(t('office.org_saved', 'Hierarchy and team assignments saved.'));
      onSaved();
    } catch (err) {
      toast.error(err instanceof Error ? err.message : t('office.org_save_error', 'Could not save hierarchy.'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className="gnosi-office-panel" aria-label={t('office.view_hierarchy', 'Hierarchy')}>
      <div className="gnosi-office-header">
        <div>
          <h2 className="gnosi-office-panel-title">{t('office.org_title', 'Interactive Agent Hierarchy')}</h2>
          <p className="gnosi-office-subtitle">
            {linkingParentId
              ? t('office.org_linking_hint', 'Click another agent card to assign them under {{parent}}, or click Cancel.', {
                  parent: allAgents.find((a) => a.agent_id === linkingParentId)?.name || linkingParentId,
                })
              : t(
                  'office.org_subtitle',
                  'Drag agents to arrange the org chart, link supervisors, or reassign rooms. Saving syncs governed AgentTeams.',
                )}
          </p>
        </div>

        {canEdit ? (
          <div className="gnosi-office-header-actions">
            {linkingParentId ? (
              <button
                type="button"
                className="gnosi-office-chip"
                onClick={() => setLinkingParentId('')}
              >
                {t('common.cancel', 'Cancel')}
              </button>
            ) : null}
            <button
              type="button"
              className="gnosi-office-chip"
              onClick={() => {
                setCreateOpen((prev) => !prev);
                if (!newSupervisor) setNewSupervisor(directorByRoom[newRoom] || '');
              }}
            >
              <UserPlus size={13} aria-hidden="true" />{' '}
              {t('office.org_new_agent', 'New agent')}
            </button>
            <button type="button" className="gnosi-office-chip" onClick={handleAutoLayout}>
              <RotateCcw size={13} aria-hidden="true" />{' '}
              {t('office.org_auto_layout', 'Auto-arrange')}
            </button>
            <button
              type="button"
              className="btn-gnosi btn-gnosi-primary"
              disabled={!dirty || saving}
              onClick={() => { void handleSave(); }}
            >
              <Save size={14} aria-hidden="true" />
              <span>{saving ? t('common.loading', 'Loading...') : t('office.org_save', 'Save hierarchy')}</span>
            </button>
          </div>
        ) : null}
      </div>

      {canEdit && createOpen ? (
        <form
          className="gnosi-office-list-item"
          style={{ flexDirection: 'column', alignItems: 'stretch', gap: '0.6rem' }}
          onSubmit={(e) => { void handleCreateAgent(e); }}
        >
          <strong style={{ fontSize: '0.88rem' }}>{t('office.org_create_title', 'Add a new agent to the office')}</strong>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: '0.5rem' }}>
            <input
              type="text"
              className="gnosi-input"
              required
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder={t('office.org_agent_name_placeholder', 'Agent name (e.g. Data analyst)')}
            />
            <select
              className="gnosi-input"
              value={newRoom}
              onChange={(e) => {
                const room = e.target.value as RoomId;
                setNewRoom(room);
                setNewSupervisor(directorByRoom[room] || '');
              }}
            >
              {snapshot.departments.map((d) => (
                <option key={d.department.id} value={d.department.id}>
                  {translateRoomName(d.department.id, d.department.name, t)}
                </option>
              ))}
            </select>
            <select
              className="gnosi-input"
              value={newSupervisor}
              onChange={(e) => setNewSupervisor(e.target.value)}
            >
              <option value="">{t('office.org_no_supervisor', 'Top level (no supervisor)')}</option>
              {allAgents.map((other) => (
                <option key={other.agent_id} value={other.agent_id}>
                  ↳ {other.name}
                </option>
              ))}
            </select>
          </div>
          <textarea
            className="gnosi-office-textarea"
            style={{ minHeight: '52px' }}
            value={newPersona}
            onChange={(e) => setNewPersona(e.target.value)}
            placeholder={t('office.org_agent_persona_placeholder', 'Short role & instructions (you can refine skills and model in Settings -> AI anytime)...')}
          />
          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '0.45rem' }}>
            <button type="button" className="gnosi-office-chip" onClick={() => setCreateOpen(false)}>
              {t('common.cancel', 'Cancel')}
            </button>
            <button type="submit" className="btn-gnosi btn-gnosi-primary" disabled={!newName.trim() || creating}>
              <UserPlus size={14} aria-hidden="true" />
              <span>{creating ? t('common.loading', 'Loading...') : t('office.org_create_submit', 'Create agent')}</span>
            </button>
          </div>
        </form>
      ) : null}

      <div className="gnosi-office-org-scroll">
        <div
          ref={canvasRef}
          className="gnosi-office-org-canvas"
          style={{ width: `${CANVAS_WIDTH}px`, height: `${CANVAS_HEIGHT}px` }}
        >
          <svg
            className="gnosi-office-org-svg"
            width={CANVAS_WIDTH}
            height={CANVAS_HEIGHT}
            aria-hidden="true"
          >
            <defs>
              <marker
                id="gnosi-org-arrow"
                viewBox="0 0 10 10"
                refX="8"
                refY="5"
                markerWidth="6"
                markerHeight="6"
                orient="auto-start-reverse"
              >
                <path d="M 0 1 L 10 5 L 0 9 z" fill="var(--accent-color, #3b82f6)" />
              </marker>
            </defs>
            {Object.entries(reportsTo).map(([childId, parentId]) => {
              const parentPos = positions[parentId];
              const childPos = positions[childId];
              if (!parentPos || !childPos) return null;
              const startX = parentPos.x + NODE_WIDTH / 2;
              const startY = parentPos.y + NODE_HEIGHT;
              const endX = childPos.x + NODE_WIDTH / 2;
              const endY = childPos.y;
              const midY = (startY + endY) / 2;
              const d = `M ${startX} ${startY} C ${startX} ${midY}, ${endX} ${midY}, ${endX} ${endY}`;
              return (
                <path
                  key={`${parentId}->${childId}`}
                  d={d}
                  fill="none"
                  stroke="var(--accent-color, #3b82f6)"
                  strokeWidth={2}
                  strokeOpacity={0.72}
                  markerEnd="url(#gnosi-org-arrow)"
                />
              );
            })}
          </svg>

          {allAgents.map((agent) => {
            const pos = positions[agent.agent_id] ?? { x: 32, y: 32 };
            const assignedRoom = roomByAgent[agent.agent_id] ?? agent.department_id;
            const isRoomDirector = directorByRoom[assignedRoom] === agent.agent_id;
            const supervisorId = reportsTo[agent.agent_id] ?? '';
            const isLinkingSource = linkingParentId === agent.agent_id;

            return (
              <div
                key={agent.agent_id}
                className="gnosi-office-org-node"
                data-selected={agent.agent_id === selectedAgentId}
                data-linking={isLinkingSource}
                style={{
                  left: `${pos.x}px`,
                  top: `${pos.y}px`,
                  width: `${NODE_WIDTH}px`,
                }}
                onPointerDown={(e) => handlePointerDown(e, agent.agent_id)}
                onPointerMove={(e) => handlePointerMove(e, agent.agent_id)}
                onPointerUp={(e) => handlePointerUp(e, agent.agent_id)}
                onClick={() => {
                  if (linkingParentId && linkingParentId !== agent.agent_id) {
                    handleSetSupervisor(agent.agent_id, linkingParentId);
                    setLinkingParentId('');
                    return;
                  }
                  onSelectAgent(agent);
                }}
              >
                <div className="gnosi-office-org-node-top">
                  <span className="gnosi-office-org-node-name">
                    {isRoomDirector && <Crown size={13} aria-hidden="true" />}
                    <span>{agent.name}</span>
                  </span>
                  <span className="gnosi-office-status-pill" data-status={agent.status}>
                    {statusLabel(agent.status, t)}
                  </span>
                </div>

                <div className="gnosi-office-org-node-meta">
                  {providerBadgeLabel(agent.provider)}
                  {agent.model ? ` · ${agent.model}` : ''}
                </div>

                {canEdit ? (
                  <div className="gnosi-office-org-node-controls">
                    <select
                      className="gnosi-office-org-select"
                      aria-label={t('office.org_room_label', 'Department for {{name}}', { name: agent.name })}
                      value={assignedRoom}
                      onChange={(e) => handleMoveAgentRoom(agent.agent_id, e.target.value as RoomId)}
                    >
                      {snapshot.departments.map((d) => (
                        <option key={d.department.id} value={d.department.id}>
                          {translateRoomName(d.department.id, d.department.name, t)}
                        </option>
                      ))}
                    </select>

                    <select
                      className="gnosi-office-org-select"
                      aria-label={t('office.org_reports_to_label', 'Supervisor for {{name}}', { name: agent.name })}
                      value={supervisorId}
                      onChange={(e) => handleSetSupervisor(agent.agent_id, e.target.value)}
                    >
                      <option value="">{t('office.org_no_supervisor', 'Top level (no supervisor)')}</option>
                      {allAgents
                        .filter((other) => other.agent_id !== agent.agent_id)
                        .map((other) => (
                          <option key={other.agent_id} value={other.agent_id}>
                            ↳ {other.name}
                          </option>
                        ))}
                    </select>
                  </div>
                ) : null}

                <div className="gnosi-office-org-node-actions">
                  {canEdit ? (
                    <>
                      <button
                        type="button"
                        className="gnosi-office-chip"
                        onClick={(e) => {
                          e.stopPropagation();
                          setLinkingParentId(isLinkingSource ? '' : agent.agent_id);
                        }}
                        title={t('office.org_add_subordinate', 'Connect subordinate')}
                      >
                        <Link2 size={11} aria-hidden="true" />
                      </button>
                      {!isRoomDirector ? (
                        <button
                          type="button"
                          className="gnosi-office-chip"
                          onClick={(e) => {
                            e.stopPropagation();
                            handlePromoteDirector(agent.agent_id, assignedRoom);
                          }}
                          title={t('office.org_make_director', 'Make room director')}
                        >
                          <Crown size={11} aria-hidden="true" />
                        </button>
                      ) : null}
                    </>
                  ) : null}
                  <button
                    type="button"
                    className="gnosi-office-chip"
                    onClick={(e) => {
                      e.stopPropagation();
                      onOpenAgentSettings(agent.agent_id);
                    }}
                    title={t('office.configure_agent', 'Configure')}
                  >
                    <Settings size={11} aria-hidden="true" />
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
