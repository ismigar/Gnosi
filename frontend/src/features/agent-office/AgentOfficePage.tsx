import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  BarChart3,
  Building2,
  ClipboardList,
  Crown,
  FileText,
  LayoutGrid,
  Lock,
  MessageSquare,
  Network,
  Send,
  Settings,
} from 'lucide-react';
import { useLocation, useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  extractOfficeArtifacts,
  fetchOfficeSnapshot,
  fetchOfficeUsage,
  fetchRoomProcesses,
  resolveRoomMentions,
  subscribeOfficeEvents,
  type OfficeAgentState,
  type OfficeArtifactRef,
  type OfficeProcessRef,
  type OfficeSnapshot,
  type OfficeUsageReport,
  type RoomDispatchPlan,
  type RoomId,
} from '../../shared/api/agent-office';
import { emitAppEvent } from '../../shared/platform/app-events';
import { vaultPath } from '../../shared/routing/vaultRouting';
import { RefreshButton } from '../../shared/ui/actions/RefreshButton';
import { IsometricRoomStage, providerBadgeLabel, statusLabel } from './IsometricRoomStage';
import { OfficeOrgChart } from './OfficeOrgChart';
import { OfficeUsagePanel } from './OfficeUsagePanel';
import {
  translateAgentRole,
  translateProcessKind,
  translateProcessName,
  translateRoomName,
  translateRoutingMode,
} from './officeI18n';
import './AgentOfficePage.css';

type OfficeViewMode = 'isometric' | 'hierarchy' | 'grid' | 'usage';
type ActiveRoomSelection = 'all' | RoomId;

export default function AgentOfficePage() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const location = useLocation();

  const [snapshot, setSnapshot] = useState<OfficeSnapshot | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [streamConnected, setStreamConnected] = useState(false);

  const [viewMode, setViewMode] = useState<OfficeViewMode>(() => {
    const requested = new URLSearchParams(location.search).get('view');
    if (requested === 'hierarchy' || requested === 'grid' || requested === 'usage') return requested;
    return 'isometric';
  });
  const [activeRoom, setActiveRoom] = useState<ActiveRoomSelection>('all');
  const [selectedAgentId, setSelectedAgentId] = useState('');

  const [usageReport, setUsageReport] = useState<OfficeUsageReport | null>(null);
  const [usageDays, setUsageDays] = useState(30);
  const [usageLoading, setUsageLoading] = useState(false);

  const [roomProcesses, setRoomProcesses] = useState<readonly OfficeProcessRef[]>([]);
  const [mentionInput, setMentionInput] = useState('');
  const [participantsByRoom, setParticipantsByRoom] = useState<Record<string, readonly string[]>>({});
  const [lastDispatch, setLastDispatch] = useState<RoomDispatchPlan | null>(null);
  const [artifacts, setArtifacts] = useState<readonly OfficeArtifactRef[]>([]);
  const [activeArtifact, setActiveArtifact] = useState<OfficeArtifactRef | null>(null);

  const processesRef = useRef<HTMLDivElement | null>(null);

  const loadSnapshot = useCallback(async (signal?: AbortSignal) => {
    setLoading(true);
    try {
      const data = await fetchOfficeSnapshot(signal);
      setSnapshot(data);
      setError('');
    } catch (err) {
      if (!(err instanceof DOMException && err.name === 'AbortError')) {
        setError(err instanceof Error ? err.message : 'Unable to load office state');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  // Subscribe to real-time workspace push stream with automatic reconnect.
  useEffect(() => {
    const controller = new AbortController();
    let reconnectTimer: number | null = null;
    let disposed = false;

    const connect = async () => {
      try {
        await subscribeOfficeEvents((event) => {
          setStreamConnected(true);
          if (event.snapshot) {
            setSnapshot(event.snapshot);
            setLoading(false);
            setError('');
          }
        }, controller.signal);
      } catch {
        setStreamConnected(false);
        if (!disposed) {
          void loadSnapshot(controller.signal);
          reconnectTimer = window.setTimeout(() => {
            if (!disposed) void connect();
          }, 4000);
        }
      }
    };

    void connect();
    return () => {
      disposed = true;
      controller.abort();
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
    };
  }, [loadSnapshot]);

  // Load room processes (built-in workflows + Vault SOP notes) when viewing a specific room.
  useEffect(() => {
    if (activeRoom === 'all') {
      setRoomProcesses([]);
      return;
    }
    const controller = new AbortController();
    void fetchRoomProcesses(activeRoom, controller.signal)
      .then((list) => setRoomProcesses(list))
      .catch(() => setRoomProcesses([]));
    return () => controller.abort();
  }, [activeRoom]);

  // Load usage & ROI report when switching to the Usage tab or changing period.
  useEffect(() => {
    if (viewMode !== 'usage') return;
    const controller = new AbortController();
    setUsageLoading(true);
    void fetchOfficeUsage(usageDays, controller.signal)
      .then((report) => setUsageReport(report))
      .catch(() => {})
      .finally(() => setUsageLoading(false));
    return () => controller.abort();
  }, [viewMode, usageDays]);

  const totalAgentsCount = useMemo(
    () => snapshot?.departments.reduce((sum, item) => sum + item.agents.length, 0) ?? 0,
    [snapshot],
  );

  const currentDepartment = useMemo(
    () => (activeRoom === 'all'
      ? (snapshot?.departments[0] ?? null)
      : (snapshot?.departments.find((item) => item.department.id === activeRoom) ?? snapshot?.departments[0] ?? null)),
    [snapshot, activeRoom],
  );

  const selectedAgent: OfficeAgentState | null = useMemo(() => {
    if (!currentDepartment) return null;
    return (
      currentDepartment.agents.find((a) => a.agent_id === selectedAgentId)
      ?? currentDepartment.agents[0]
      ?? null
    );
  }, [currentDepartment, selectedAgentId]);

  const handleSelectAgent = useCallback((agent: OfficeAgentState) => {
    setSelectedAgentId(agent.agent_id);
  }, []);

  const handleOpenChat = useCallback((options?: { readonly sessionId?: string; readonly agentId?: string }) => {
    const payload: { sessionId?: string; agentId?: string } = {};
    if (options?.sessionId) payload.sessionId = options.sessionId;
    if (options?.agentId) payload.agentId = options.agentId;
    emitAppEvent('gnosi:open-assistant', payload);
  }, []);

  const handleOpenAgentSettings = useCallback((agentId: string) => {
    emitAppEvent('open-settings', {
      tab: 'ai',
      pluginId: 'ai-platform',
      aiSection: 'agents',
      agentId,
    });
  }, []);

  const handleInsertMention = useCallback((token: string) => {
    setMentionInput((prev) => {
      const prefix = prev.trim();
      return prefix ? `${prefix} @${token} ` : `@${token} `;
    });
  }, []);

  const handleDispatchSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const message = mentionInput.trim();
    if (!message || !currentDepartment) return;
    const existing = participantsByRoom[currentDepartment.department.id] ?? [currentDepartment.department.director_id];
    const [plan, foundArtifacts] = await Promise.all([
      resolveRoomMentions(currentDepartment.department.id, message, existing),
      extractOfficeArtifacts(message),
    ]);
    setLastDispatch(plan);
    setParticipantsByRoom((prev) => ({
      ...prev,
      [currentDepartment.department.id]: plan.participants,
    }));
    if (foundArtifacts.length > 0) {
      setArtifacts(foundArtifacts);
      setActiveArtifact(foundArtifacts[0] ?? null);
    }
    setMentionInput('');
    handleOpenChat({ agentId: plan.target_agent_ids[0] || currentDepartment.department.director_id });
  };

  const handleOpenArtifactInVault = useCallback(
    (artifact: OfficeArtifactRef) => {
      setActiveArtifact(artifact);
      if (artifact.kind === 'note') {
        void navigate(vaultPath('knowledge', artifact.path));
      } else if (artifact.kind === 'pdf') {
        void navigate(`${vaultPath('knowledge', 'document')}?path=${encodeURIComponent(artifact.path)}`);
      }
    },
    [navigate],
  );

  return (
    <div className="gnosi-office-page" data-testid="agent-office-page">
      <header className="gnosi-office-header">
        <div className="gnosi-office-title-group">
          <h1 className="gnosi-office-title">
            <Building2 size={22} aria-hidden="true" />
            <span>{t('office.title', 'Agentic Office')}</span>
          </h1>
          <p className="gnosi-office-subtitle">
            {t(
              'office.subtitle',
              'Live workspace rooms, agent hierarchy, processes, and AI spend by department.',
            )}
          </p>
        </div>

        <div className="gnosi-office-header-actions">
          <span className="gnosi-office-live-pill" role="status" aria-live="polite">
            <span className="gnosi-office-live-dot" data-connected={streamConnected} aria-hidden="true" />
            {streamConnected
              ? t('office.stream_live', 'Live')
              : t('office.stream_reconnecting', 'Syncing')}
          </span>

          <div className="gnosi-office-mode-tabs" role="tablist" aria-label={t('office.view_mode', 'Office view')}>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'isometric'}
              className="gnosi-office-tab"
              onClick={() => setViewMode('isometric')}
            >
              <Building2 size={15} aria-hidden="true" />
              <span>{t('office.view_isometric', 'Isometric')}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'hierarchy'}
              className="gnosi-office-tab"
              onClick={() => setViewMode('hierarchy')}
            >
              <Network size={15} aria-hidden="true" />
              <span>{t('office.view_hierarchy', 'Hierarchy')}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'grid'}
              className="gnosi-office-tab"
              onClick={() => setViewMode('grid')}
            >
              <LayoutGrid size={15} aria-hidden="true" />
              <span>{t('office.view_grid', 'Accessible grid')}</span>
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={viewMode === 'usage'}
              className="gnosi-office-tab"
              onClick={() => setViewMode('usage')}
            >
              <BarChart3 size={15} aria-hidden="true" />
              <span>{t('office.view_usage', 'Spend & ROI')}</span>
            </button>
          </div>

          <RefreshButton
            loading={loading}
            onClick={() => {
              void loadSnapshot();
              if (viewMode === 'usage') {
                setUsageLoading(true);
                void fetchOfficeUsage(usageDays)
                  .then((r) => setUsageReport(r))
                  .finally(() => setUsageLoading(false));
              }
            }}
          />
        </div>
      </header>

      {error ? (
        <div className="gnosi-office-panel" role="alert">
          {error}
        </div>
      ) : null}

      {snapshot && viewMode !== 'usage' && viewMode !== 'hierarchy' ? (
        <nav className="gnosi-office-room-tabs" role="tablist" aria-label={t('office.rooms_nav', 'Office rooms')}>
          <button
            type="button"
            role="tab"
            aria-selected={activeRoom === 'all'}
            className="gnosi-office-tab"
            onClick={() => {
              setActiveRoom('all');
              setSelectedAgentId('');
              setLastDispatch(null);
            }}
          >
            <span>{t('office.whole_office', 'Whole office')}</span>
            <span className="gnosi-office-badge" title={t('office.agents_count', '{{count}} agents', { count: totalAgentsCount })}>
              {totalAgentsCount}
            </span>
          </button>
          {snapshot.departments.map((item) => {
            const selected = activeRoom !== 'all' && item.department.id === (currentDepartment?.department.id ?? activeRoom);
            return (
              <button
                key={item.department.id}
                type="button"
                role="tab"
                aria-selected={selected}
                className="gnosi-office-tab"
                onClick={() => {
                  setActiveRoom(item.department.id);
                  setSelectedAgentId('');
                  setLastDispatch(null);
                }}
              >
                <span>{translateRoomName(item.department.id, item.department.name, t)}</span>
                <span className="gnosi-office-badge" title={t('office.agents_count', '{{count}} agents', { count: item.agents.length })}>
                  {item.agents.length}
                </span>
                {item.active_count > 0 ? (
                  <span className="gnosi-office-badge" data-tone="active" title={t('office.status_working', 'Working')}>
                    {item.active_count}
                  </span>
                ) : null}
                {item.waiting_count > 0 ? (
                  <span className="gnosi-office-badge" data-tone="warn" title={t('office.status_waiting', 'Waiting for you')}>
                    {item.waiting_count}
                  </span>
                ) : null}
              </button>
            );
          })}
        </nav>
      ) : null}

      {viewMode === 'usage' ? (
        <OfficeUsagePanel
          report={usageReport}
          days={usageDays}
          onChangeDays={setUsageDays}
          loading={usageLoading}
        />
      ) : null}

      {viewMode === 'hierarchy' && snapshot ? (
        <OfficeOrgChart
          snapshot={snapshot}
          selectedAgentId={selectedAgent?.agent_id ?? ''}
          onSelectAgent={(agent) => {
            setActiveRoom(agent.department_id);
            handleSelectAgent(agent);
          }}
          onOpenAgentSettings={handleOpenAgentSettings}
          onSaved={() => { void loadSnapshot(); }}
        />
      ) : null}

      {viewMode !== 'usage' && viewMode !== 'hierarchy' && currentDepartment && snapshot ? (
        <div className="gnosi-office-layout">
          <div>
            {activeRoom === 'all' && viewMode === 'isometric' ? (
              <section
                className="gnosi-office-floorplan"
                aria-label={t('office.whole_office_aria', 'Whole office floorplan')}
              >
                {snapshot.departments.map((item) => {
                  const roomLabel = translateRoomName(item.department.id, item.department.name, t);
                  return (
                    <article key={item.department.id} className="gnosi-office-room-card">
                      <button
                        type="button"
                        className="gnosi-office-room-thumb"
                        onClick={() => {
                          setActiveRoom(item.department.id);
                          setSelectedAgentId('');
                        }}
                        aria-label={t('office.enter_room', 'Open {{room}}', { room: roomLabel })}
                      >
                        <img src={item.department.room_image} alt={roomLabel} draggable={false} />
                        <span className="gnosi-office-room-thumb-overlay">
                          <span>{roomLabel}</span>
                          <span className="gnosi-office-badge">
                            {item.agents.length}
                          </span>
                        </span>
                      </button>
                      <div className="gnosi-office-room-card-body">
                        <div className="gnosi-office-mini-agents">
                          {item.agents.map((agent) => (
                            <button
                              key={agent.agent_id}
                              type="button"
                              className="gnosi-office-mini-agent"
                              onClick={() => {
                                setActiveRoom(item.department.id);
                                setSelectedAgentId(agent.agent_id);
                              }}
                              title={`${agent.name} — ${statusLabel(agent.status, t)}`}
                            >
                              <span className="gnosi-office-mini-dot" data-status={agent.status} aria-hidden="true" />
                              {agent.is_director && <Crown size={12} aria-hidden="true" />}
                              <span>{agent.name}</span>
                            </button>
                          ))}
                        </div>
                      </div>
                    </article>
                  );
                })}
              </section>
            ) : activeRoom === 'all' && viewMode === 'grid' ? (
              <div className="gnosi-office-sidebar">
                {snapshot.departments.map((item) => (
                  <section key={item.department.id} className="gnosi-office-panel">
                    <h2 className="gnosi-office-panel-title">
                      <span>{translateRoomName(item.department.id, item.department.name, t)}</span>
                      <button
                        type="button"
                        className="gnosi-office-chip"
                        onClick={() => {
                          setActiveRoom(item.department.id);
                          setSelectedAgentId('');
                        }}
                      >
                        {t('office.open_room', 'Open room')}
                      </button>
                    </h2>
                    <div className="gnosi-office-grid">
                      {item.agents.map((agent) => (
                        <div
                          key={agent.agent_id}
                          className="gnosi-office-agent-card"
                          data-selected={agent.agent_id === selectedAgent?.agent_id}
                        >
                          <button
                            type="button"
                            style={{ all: 'unset', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}
                            aria-pressed={agent.agent_id === selectedAgent?.agent_id}
                            onClick={() => {
                              setActiveRoom(item.department.id);
                              setSelectedAgentId(agent.agent_id);
                            }}
                          >
                            <div className="gnosi-office-panel-title">
                              <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                                {agent.is_director && <Crown size={15} aria-hidden="true" />}
                                {agent.private_to_owner && <Lock size={14} aria-hidden="true" />}
                                {agent.name}
                              </span>
                              <span className="gnosi-office-status-pill" data-status={agent.status}>
                                {statusLabel(agent.status, t)}
                              </span>
                            </div>
                            <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                              {translateAgentRole(agent.role, agent.is_director, t)} · {providerBadgeLabel(agent.provider)}
                              {agent.model ? ` (${agent.model})` : ''}
                            </div>
                          </button>
                          <div style={{ display: 'flex', gap: '0.35rem', marginTop: '0.2rem' }}>
                            <button
                              type="button"
                              className="gnosi-office-chip"
                              onClick={() => handleOpenChat({ agentId: agent.agent_id })}
                            >
                              {t('office.open_chat', 'Open chat')}
                            </button>
                            <button
                              type="button"
                              className="gnosi-office-chip"
                              onClick={() => handleOpenAgentSettings(agent.agent_id)}
                            >
                              <Settings size={12} aria-hidden="true" />{' '}
                              {t('office.configure_agent', 'Configure')}
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </section>
                ))}
              </div>
            ) : viewMode === 'isometric' ? (
              <IsometricRoomStage
                summary={currentDepartment}
                currency={snapshot.currency}
                selectedAgentId={selectedAgent?.agent_id ?? ''}
                onSelectAgent={handleSelectAgent}
                onOpenProcesses={() => processesRef.current?.scrollIntoView({ behavior: 'smooth' })}
              />
            ) : (
              <section
                className="gnosi-office-grid"
                aria-label={t('office.grid_aria', 'Department agents directory')}
              >
                {currentDepartment.agents.map((agent) => (
                  <div
                    key={agent.agent_id}
                    className="gnosi-office-agent-card"
                    data-selected={agent.agent_id === selectedAgent?.agent_id}
                  >
                    <button
                      type="button"
                      style={{ all: 'unset', cursor: 'pointer', display: 'flex', flexDirection: 'column', gap: '0.45rem' }}
                      aria-pressed={agent.agent_id === selectedAgent?.agent_id}
                      onClick={() => handleSelectAgent(agent)}
                    >
                      <div className="gnosi-office-panel-title">
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}>
                          {agent.is_director && <Crown size={15} aria-hidden="true" />}
                          {agent.private_to_owner && <Lock size={14} aria-hidden="true" />}
                          {agent.name}
                        </span>
                        <span className="gnosi-office-status-pill" data-status={agent.status}>
                          {statusLabel(agent.status, t)}
                        </span>
                      </div>
                      <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)' }}>
                        {translateAgentRole(agent.role, agent.is_director, t)} · {providerBadgeLabel(agent.provider)}
                        {agent.model ? ` (${agent.model})` : ''}
                      </div>
                      {agent.private_to_owner ? (
                        <div style={{ fontSize: '0.8rem' }}>{t('office.private_task_summary', 'Working on a private task')}</div>
                      ) : agent.summary ? (
                        <div style={{ fontSize: '0.8rem' }}>{agent.summary}</div>
                      ) : null}
                    </button>
                    <div style={{ display: 'flex', gap: '0.35rem', marginTop: '0.2rem' }}>
                      <button
                        type="button"
                        className="gnosi-office-chip"
                        onClick={() => handleOpenChat({ agentId: agent.agent_id })}
                      >
                        {t('office.open_chat', 'Open chat')}
                      </button>
                      <button
                        type="button"
                        className="gnosi-office-chip"
                        onClick={() => handleOpenAgentSettings(agent.agent_id)}
                      >
                        <Settings size={12} aria-hidden="true" />{' '}
                        {t('office.configure_agent', 'Configure')}
                      </button>
                    </div>
                  </div>
                ))}
              </section>
            )}
          </div>

          <aside className="gnosi-office-sidebar" aria-label={t('office.inspector_aria', 'Room inspector')}>
            {/* Attention Inbox ("Needs You") */}
            <section className="gnosi-office-panel">
              <h2 className="gnosi-office-panel-title">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                  <AlertTriangle size={16} aria-hidden="true" />
                  {t('office.needs_you_title', 'Needs your attention')}
                </span>
                <span className="gnosi-office-badge" data-tone={snapshot?.attention_items.length ? 'warn' : undefined}>
                  {snapshot?.attention_items.length ?? 0}
                </span>
              </h2>
              {snapshot && snapshot.attention_items.length > 0 ? (
                <div className="gnosi-office-list">
                  {snapshot.attention_items.map((item) => (
                    <div key={item.id} className="gnosi-office-list-item">
                      <div>
                        <strong>{item.title}</strong>
                        {item.summary ? (
                          <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>{item.summary}</div>
                        ) : null}
                      </div>
                      {item.can_act ? (
                        <button
                          type="button"
                          className="gnosi-office-chip"
                          onClick={() => handleOpenChat({
                            sessionId: item.session_id || undefined,
                            agentId: item.agent_id || undefined,
                          })}
                        >
                          {t('office.review_action', 'Review')}
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              ) : (
                <div style={{ fontSize: '0.82rem', color: 'var(--text-secondary)' }}>
                  {t('office.needs_you_empty', 'All agents are running smoothly. No pending approvals.')}
                </div>
              )}
            </section>

            {/* Selected Agent & Room @mention Session */}
            <section className="gnosi-office-panel">
              <h2 className="gnosi-office-panel-title">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                  <MessageSquare size={16} aria-hidden="true" />
                  {t('office.room_session_title', 'Room session')}
                </span>
                {selectedAgent ? (
                  <div style={{ display: 'inline-flex', gap: '0.35rem' }}>
                    <button
                      type="button"
                      className="gnosi-office-chip"
                      onClick={() => handleOpenAgentSettings(selectedAgent.agent_id)}
                      title={t('office.configure_agent', 'Configure')}
                    >
                      <Settings size={12} aria-hidden="true" />{' '}
                      {t('office.configure_agent', 'Configure')}
                    </button>
                    <button
                      type="button"
                      className="gnosi-office-chip"
                      onClick={() => handleOpenChat({ agentId: selectedAgent.agent_id })}
                    >
                      {t('office.open_chat', 'Open chat')}
                    </button>
                  </div>
                ) : null}
              </h2>

              {selectedAgent ? (
                <div className="gnosi-office-list-item">
                  <div>
                    <strong>{selectedAgent.name}</strong>
                    <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                      {translateAgentRole(selectedAgent.role, selectedAgent.is_director, t)}{' '}
                      · {providerBadgeLabel(selectedAgent.provider)}
                      {selectedAgent.model ? ` · ${selectedAgent.model}` : ''}
                    </div>
                  </div>
                  <span className="gnosi-office-status-pill" data-status={selectedAgent.status}>
                    {statusLabel(selectedAgent.status, t)}
                  </span>
                </div>
              ) : null}

              <form className="gnosi-office-mention-form" onSubmit={(e) => { void handleDispatchSubmit(e); }}>
                <div className="gnosi-office-mention-chips">
                  {currentDepartment.agents.map((agent) => (
                    <button
                      key={agent.agent_id}
                      type="button"
                      className="gnosi-office-chip"
                      onClick={() => handleInsertMention(agent.agent_id)}
                    >
                      @{agent.name}
                    </button>
                  ))}
                  <button
                    type="button"
                    className="gnosi-office-chip"
                    onClick={() => handleInsertMention('sala')}
                  >
                    @sala
                  </button>
                </div>

                <textarea
                  className="gnosi-office-textarea"
                  value={mentionInput}
                  onChange={(e) => setMentionInput(e.target.value)}
                  placeholder={t(
                    'office.mention_placeholder',
                    'Assign a task (defaults to Director; use @agent or @sala)...',
                  )}
                />

                <button type="submit" className="btn-gnosi btn-gnosi-primary" disabled={!mentionInput.trim()}>
                  <Send size={14} aria-hidden="true" />
                  <span>{t('office.send_to_room', 'Dispatch to room')}</span>
                </button>
              </form>

              {lastDispatch ? (
                <div style={{ fontSize: '0.76rem', color: 'var(--text-secondary)' }}>
                  {t('office.dispatch_routed', 'Routed ({{mode}}) to: {{targets}}', {
                    mode: translateRoutingMode(lastDispatch.routing_mode, t),
                    targets: lastDispatch.target_agent_ids.join(', '),
                  })}
                </div>
              ) : null}
            </section>

            {/* Room Processes & SOPs */}
            <section className="gnosi-office-panel" ref={processesRef}>
              <h2 className="gnosi-office-panel-title">
                <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                  <ClipboardList size={16} aria-hidden="true" />
                  {t('office.processes_title', 'Room processes & SOPs')}
                </span>
                <button
                  type="button"
                  className="gnosi-office-chip"
                  onClick={() => emitAppEvent('open-settings', { tab: 'ai', pluginId: 'ai-platform', aiSection: 'skills' })}
                >
                  <Settings size={12} aria-hidden="true" />{' '}
                  {t('office.open_skills_settings', 'Skills')}
                </button>
              </h2>
              <div className="gnosi-office-list">
                {(roomProcesses.length > 0 ? roomProcesses : currentDepartment.department.processes).map((proc) => (
                  <div key={proc.id} className="gnosi-office-list-item">
                    <div>
                      <strong>{translateProcessName(proc.id, proc.name, t)}</strong>
                      <div style={{ fontSize: '0.74rem', color: 'var(--text-secondary)' }}>
                        {translateProcessKind(proc.kind, t)} {proc.vault_path ? `· ${proc.vault_path}` : ''}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="gnosi-office-chip"
                      onClick={() => {
                        if (proc.vault_path) {
                          handleOpenArtifactInVault({ kind: 'note', path: proc.vault_path, title: proc.name });
                        } else {
                          handleOpenChat({ agentId: selectedAgent?.agent_id || currentDepartment.department.director_id });
                        }
                      }}
                    >
                      {proc.vault_path ? t('office.open_sop', 'Open SOP') : t('office.run_process', 'Run')}
                    </button>
                  </div>
                ))}
              </div>
            </section>

            {/* Embedded Artifact Viewer */}
            {artifacts.length > 0 ? (
              <section className="gnosi-office-panel">
                <h2 className="gnosi-office-panel-title">
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.4rem' }}>
                    <FileText size={16} aria-hidden="true" />
                    {t('office.artifacts_title', 'In-office documents & media')}
                  </span>
                </h2>
                <div className="gnosi-office-list">
                  {artifacts.map((art) => (
                    <div key={`${art.kind}:${art.path}`} className="gnosi-office-list-item">
                      <span>
                        <strong>{art.title}</strong> ({art.kind})
                      </span>
                      <button
                        type="button"
                        className="gnosi-office-chip"
                        onClick={() => handleOpenArtifactInVault(art)}
                      >
                        {t('office.open_in_office', 'Open')}
                      </button>
                    </div>
                  ))}
                </div>
                {activeArtifact && (activeArtifact.kind === 'image' || activeArtifact.kind === 'video') ? (
                  <div style={{ marginTop: '0.5rem' }}>
                    {activeArtifact.kind === 'image' ? (
                      <img
                        src={`/api/vault/asset?path=${encodeURIComponent(activeArtifact.path)}`}
                        alt={activeArtifact.title}
                        style={{ width: '100%', borderRadius: '0.5rem' }}
                      />
                    ) : (
                      <video
                        src={`/api/vault/asset?path=${encodeURIComponent(activeArtifact.path)}`}
                        controls
                        style={{ width: '100%', borderRadius: '0.5rem' }}
                      />
                    )}
                  </div>
                ) : null}
              </section>
            ) : null}
          </aside>
        </div>
      ) : null}
    </div>
  );
}
