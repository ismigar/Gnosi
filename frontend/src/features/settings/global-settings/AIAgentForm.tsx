import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import { detachBotModels } from '../model-comparison/detachBotModels';
import AIModelComparisonModal from '../AIModelComparisonModal';
import { modelDisplayName } from '../../../shared/ai/modelDisplayName';
import { profileDisplayName } from '../../../shared/ai/assistantProfiles';
import type { AgentDraft, SettingsAgent, SettingsModel } from './types';
import type { NormalizedSkill, NormalizedTool } from '../AI/aiSettingsUtils';
import { Activity } from 'lucide-react';
import AgentContextSources from '../../agent-context/AgentContextSources';
import { AgentIconSelect } from './AgentIconSelect';
import { AgentSkillsField } from '../AI/AIResourcesSettings';
import { FormGroup, GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';

import { MODEL_FAULT_REASONS } from '../AI/modelReliability';
import { findModelFault } from '../AI/modelReliability';
import { useEffect, useMemo } from 'react';
import { fetchAiModelReasoning, type AiModelReasoning } from '../../../shared/api/ai';
import { useModelReliability } from '../AI/modelReliability';
import { useState } from 'react';
import { AgentBehaviorInspection } from '../AI/AgentBehaviorInspection';
import { InstructionMarkdownEditor } from '../../../shared/editor/InstructionMarkdownEditor';
import { useTranslation } from 'react-i18next';
import { AgentProviderRouteField } from './AgentProviderRouteField';
import { validProviderRoute } from './agentProviderRoute';

export function AIAgentForm({ agent, otherCommands = [], purpose = 'profile', onSave, onChange, aiRegistry, skills, tools, onSelectSkill, onModelsDetached, bots = [], principalId, onAssignOtherBot }: { agent: AgentDraft; otherCommands?: string[]; purpose?: 'principal' | 'profile'; onChange?: (agent: AgentDraft) => void; bots?: readonly SettingsAgent[]; principalId?: string; onAssignOtherBot?: (id: string, provider: string, model: string) => void; onModelsDetached?: (routes: readonly { provider: string; model: string }[]) => void; onSelectSkill?: (id: string) => void; onSave: (agent: AgentDraft) => Promise<void>; aiRegistry: SettingsModel[]; skills: NormalizedSkill[]; tools: NormalizedTool[] }) {
  const { t } = useTranslation();
  const [choosingModel, setChoosingModel] = useState(false);
  const [form, setForm] = useState({
    ...agent, command: agent.command || '', name: agent.name || '', provider: agent.provider || '', model: agent.model || '',
    icon: agent.icon === 'Bot' ? 'lucide:Bot:default' : agent.icon || 'lucide:Bot:default', persona: agent.persona || '', out_of_scope: agent.out_of_scope || '', context: agent.context || '',
    context_refs: agent.context_refs || [], skill_ids: agent.skill_ids || [],
    model_tier: agent.model_tier ?? '', model_tier_fallback: Boolean(agent.model_tier_fallback),
  });
  const incomingRoute = JSON.stringify([agent.provider, agent.model, agent.reasoning_effort, agent.openrouter_route]);
  const [modelIdentity, setModelIdentity] = useState(incomingRoute);
  if (modelIdentity !== incomingRoute) {
    setModelIdentity(incomingRoute);
    setForm(previous => ({ ...previous, provider: agent.provider || '', model: agent.model || '', reasoning_effort: agent.reasoning_effort, openrouter_route: agent.openrouter_route }));
  }
  const { name, command, provider, model, icon, persona, out_of_scope: outOfScope, context, context_refs: contextRefs, skill_ids: selectedSkillIds, model_tier: modelTier, model_tier_fallback: modelTierFallback } = form;
  const [section, setSection] = useState('instructions');
  const migration = agent.behavior_migration && typeof agent.behavior_migration === 'object' ? agent.behavior_migration as Record<string, unknown> : undefined;
  const originalInstructions = typeof migration?.original === 'string' ? migration.original : '';
  const availableInstructions = typeof migration?.available_original === 'string' ? migration.available_original : originalInstructions;
  const [nameEdited, setNameEdited] = useState(false);
  const [savingAgent, setSavingAgent] = useState(false);
  const [saveError, setSaveError] = useState(false);

  // Keep provider/model identities independent from their visible aliases. Rows carry
  // {provider, model_id, ...}; we keep first-seen order of providers.
  const grouped = useMemo(() => {
    const map = new Map<string, string[]>();
    for (const row of aiRegistry) {
      if (row.enabled !== true || !row.provider || !row.model_id) continue;
      if (!map.has(row.provider)) map.set(row.provider, []);
      map.get(row.provider)?.push(row.model_id);
    }
    return map;
  }, [aiRegistry]);
  const commandError = (value: string) => {
    const normalized = value.trim().toLowerCase();
    if (normalized && !/^\/[a-z][a-z0-9_-]{0,31}$/.test(normalized)) return 'agent_command_invalid';
    if (normalized && otherCommands.some(item => item.trim().toLowerCase() === normalized)) return 'agent_command_duplicate';
    return '';
  };
  const currentCommandError = commandError(command);
  const update = (patch: Partial<typeof form>) => {
    const next = { ...form, ...patch };
    setForm(next);
    if (agent.id && !commandError(next.command) && next.name.trim()
      && (next.provider !== 'openrouter' || validProviderRoute(next.openrouter_route && next.openrouter_route.model === next.model ? next.openrouter_route.provider : null))) {
      onChange?.({ ...next, model_strategy: { schema_version: 1, mode: 'pinned', decision_engine: 'rules', allowed_models: [] } });
    }
  };
  // Keep reasoning metadata tied to the exact provider/model route.
  const selectedKey = (provider && model) ? `${provider}||${model}` : '';
  const registryEmpty = grouped.size === 0;
  const [reasoning, setReasoning] = useState<{ key: string; options: AiModelReasoning } | null>(null);
  useEffect(() => {
    if (!model || (provider !== 'openai' && provider !== 'openrouter')) return;
    const controller = new AbortController();
    void fetchAiModelReasoning(provider, model, controller.signal).then(options => {
      if (!controller.signal.aborted) setReasoning({ key: selectedKey, options });
    }).catch(() => { /* Existing selections remain intact if discovery is offline. */ });
    return () => { controller.abort(); };
  }, [provider, model, selectedKey]);
  const reasoningOptions = reasoning?.key === selectedKey ? reasoning.options : null;
  const efforts = reasoningOptions?.supported_efforts ?? [];

  // Evidence about the chosen model, recorded from its own past failures.
  // Only reasons the backend attributes to the MODEL land here: a rate limit
  // or an exhausted account says nothing about the model itself.
  const reliability = useModelReliability();
  const modelFault = findModelFault(reliability, provider, model);
  const faultReason = Object.entries(MODEL_FAULT_REASONS).find(([reason]) => reason === modelFault?.top_model_reason)?.[1];

  return (
    <div className={`settings-inline-editor ai-agent-form animate-in ${agent.id ? 'is-attached' : 'is-create'}`}>
      {!agent.id && (
        <h3 className="ai-agent-form-title">{t(purpose === 'principal' ? 'settings.ai.assistant.setup' : 'settings.ai.assistant.new_profile')}</h3>
      )}

      <div style={{ display: 'flex', flexDirection: 'column', gap: '24px' }}>
        <div style={{ display: 'flex', gap: '20px', alignItems: 'flex-end' }}>
          <div style={{ flex: 1 }}>
            <FormGroup label={t('settings.ai.assistant.profile_name')}>
              <input type="text" className="gnosi-input" value={nameEdited ? name : profileDisplayName({ ...agent, name }, t)} onChange={e => { setNameEdited(true); update({ name: e.target.value }); }} placeholder={t('settings.ai.agent_name_placeholder')} />
            </FormGroup>
          </div>
          <div style={{ width: '72px' }}>
            <FormGroup label={t('settings.ai.icon_label')}>
              <AgentIconSelect
                value={icon}
                onChange={icon => { update({ icon }); }}
                label={t('settings.ai.icon_label')}
                searchPlaceholder={t('icon_picker.search_placeholder')}
                noResultsLabel={t('icon_picker.no_icons')}
              />
            </FormGroup>
          </div>
        </div>

        <FormGroup label={t('agent_commands.label')} description={t('agent_commands.help')}>
          <input type="text" className="gnosi-input" aria-label={t('agent_commands.label')} aria-invalid={Boolean(currentCommandError)} value={command}
            placeholder="/traductor" maxLength={33} autoCapitalize="none" spellCheck={false}
            onChange={e => { update({ command: e.target.value.toLowerCase() }); }} />
          {currentCommandError && <p role="alert">{t(`agent_commands.${currentCommandError}`)}</p>}
        </FormGroup>

        <FormGroup label={t('settings.ai.assistant.profile_model')}>
          <button type="button" className="btn-gnosi btn-gnosi-secondary" onClick={() => { setChoosingModel(true); }}>
            {t('model_comparison.choose_bot_model')}
          </button>
          <p>{modelDisplayName(aiRegistry.find(row => row.provider === provider && row.model_id === model)) || model || t('settings.ai.select_model_option')}</p>
          {choosingModel && <AIModelComparisonModal isOpen onClose={() => { setChoosingModel(false); }}
            bots={[...bots.filter(bot => bot.id !== agent.id), { ...form, id: agent.id || 'new-agent', name: form.name || t('settings.ai.assistant.new_profile') }]} skillCatalog={skills} principalId={principalId}
            initialBotId={agent.id || 'new-agent'}
            onAssignModel={(id, nextProvider, nextModel) => { if (id === (agent.id || 'new-agent')) update({ provider: nextProvider, model: nextModel, reasoning_effort: null, openrouter_route: null }); else onAssignOtherBot?.(id, nextProvider, nextModel); setChoosingModel(false); }}
            onModelsDetached={routes => { onModelsDetached?.(routes); update(detachBotModels({ ...form, id: agent.id || 'new-agent' }, routes)); }} />}
          {registryEmpty && (
            <div style={{ fontSize: '0.78rem', color: 'var(--text-tertiary)', marginTop: 6 }}>
              {t('settings.ai.model_registry_empty')}
            </div>
          )}
          {faultReason && (
            <div style={{
              fontSize: '0.78rem', marginTop: 8, padding: '8px 10px',
              borderRadius: 10, background: 'rgba(245, 158, 11, 0.12)',
              color: '#b45309', display: 'flex', gap: 6, alignItems: 'flex-start',
            }}>
              <Activity size={14} style={{ flexShrink: 0, marginTop: 2 }} />
              <span>
                {t('settings.ai.model_fault_warning', {
                  defaultValue: 'Aquest model {{reason}} {{count}} vegades en els últims {{days}} dies.',
                  reason: t(faultReason.key, faultReason.fallback),
                  count: modelFault?.reasons[modelFault.top_model_reason ?? ""],
                  days: modelFault?.window_days,
                })}
              </span>
            </div>
          )}
        </FormGroup>



        <AgentProviderRouteField provider={provider}
          value={form.openrouter_route && form.openrouter_route.model === model ? form.openrouter_route.provider : null}
          onChange={upstream => { update({ openrouter_route: upstream ? { model, provider: upstream } : null }); }} />

        <FormGroup label={t('settings.ai.model_tier_label')} description={t('settings.ai.model_tier_desc')}>
          <div className="flex flex-wrap gap-2" role="group" aria-label={t('settings.ai.model_tier_label')}>
            {(['', 'minimal', 'standard', 'advanced'] as const).map(tier => (
              <button
                type="button"
                key={tier || 'pinned'}
                className={`btn-gnosi ${modelTier === tier ? 'btn-gnosi-primary' : 'btn-gnosi-secondary'}`}
                aria-pressed={modelTier === tier}
                onClick={() => { update({ model_tier: tier, model_tier_fallback: tier ? modelTierFallback : false }); }}
              >
                {t(tier ? `settings.ai.model_tier_${tier}` : 'settings.ai.model_tier_pinned')}
              </button>
            ))}
          </div>
          {modelTier && (
            <div style={{ marginTop: 10 }}>
              <GnosiToggle
                active={modelTierFallback}
                onChange={() => { update({ model_tier_fallback: !modelTierFallback }); }}
                label={t('settings.ai.model_tier_fallback_label')}
              />
            </div>
          )}
        </FormGroup>

        {(efforts.length > 0 || form.reasoning_effort) && <FormGroup
          label={t('settings.ai.assistant.reasoning_effort')}
          description={t('settings.ai.assistant.reasoning_help')}
        >
          <select className="gnosi-select" aria-label={t('settings.ai.assistant.reasoning_effort')}
            value={form.reasoning_effort ?? ''} disabled={!reasoningOptions}
            onChange={e => { update({ reasoning_effort: e.target.value || null }); }}>
            <option value="">{reasoningOptions?.default_effort
              ? t('settings.ai.assistant.reasoning_default_level', { level: t(`settings.ai.assistant.reasoning_levels.${reasoningOptions.default_effort}`) })
              : t('settings.ai.assistant.reasoning_default')}</option>
            {form.reasoning_effort && !efforts.includes(form.reasoning_effort) &&
              <option value={form.reasoning_effort} disabled>{t(`settings.ai.assistant.reasoning_levels.${form.reasoning_effort}`)}</option>}
            {efforts.map(effort => <option key={effort} value={effort}>{t(`settings.ai.assistant.reasoning_levels.${effort}`)}</option>)}
          </select>
        </FormGroup>}

        <nav className="flex flex-wrap gap-2" aria-label={t('agent_behavior.navigation')}>
          {['instructions', 'skills', 'context', 'operations', 'preview'].map(key => <button type="button" key={key} className={`btn-gnosi ${section === key ? 'btn-gnosi-primary' : 'btn-gnosi-secondary'}`} aria-pressed={section === key} onClick={() => { setSection(key); }}>{t(`agent_behavior.${key}`)}</button>)}
        </nav>
        {section === 'instructions' && <div className="settings-form-group">
          <InstructionMarkdownEditor label={t('settings.ai.instructions_label')}
            description={t('settings.ai.instructions_desc')} value={persona} onChange={persona => { update({ persona }); }}
            placeholder={t('settings.ai.instructions_placeholder')} />
          <InstructionMarkdownEditor label={t('settings.ai.out_of_scope_label')}
            description={t('settings.ai.out_of_scope_desc')} value={outOfScope} onChange={out_of_scope => { update({ out_of_scope }); }}
            placeholder={t('settings.ai.out_of_scope_placeholder')} />
          {originalInstructions && <details className="ai-resource-details"><summary>{t('agent_behavior.original')}</summary>
            <pre className="whitespace-pre-wrap">{originalInstructions}</pre>
            <button type="button" className="btn-gnosi-secondary" onClick={() => { update({ persona: originalInstructions }); }}>{t('agent_behavior.restore')}</button>
          </details>}
          {availableInstructions !== originalInstructions && <details className="ai-resource-details"><summary>{t('agent_behavior.update')}</summary>
            <pre className="whitespace-pre-wrap">{availableInstructions}</pre>
            <button type="button" className="btn-gnosi-secondary" onClick={() => { update({ persona: availableInstructions }); }}>{t('agent_behavior.use_update')}</button>
          </details>}
          {typeof migration?.legacy_persona === 'string' && migration.legacy_persona && <details className="ai-resource-details"><summary>{t('agent_behavior.legacy')}</summary><pre className="whitespace-pre-wrap">{migration.legacy_persona}</pre></details>}
        </div>}

        {section === 'context' && <>
        {typeof migration?.legacy_context === 'string' && migration.legacy_context && <details className="ai-resource-details"><summary>{t('agent_behavior.legacy')}</summary><pre className="whitespace-pre-wrap">{migration.legacy_context}</pre></details>}
        <FormGroup label={t('settings.ai.context_label')}
          description={t('settings.ai.context_desc')}>
          <textarea className="gnosi-input" value={context} onChange={e => { update({ context: e.target.value }); }}
            placeholder={t('settings.ai.context_placeholder')} rows={4}
            style={{ width: '100%', resize: 'vertical', fontFamily: 'inherit' }} />
        </FormGroup>

        <FormGroup label={t('settings.ai.context_sources_label')}
          description={t('settings.ai.context_sources_desc')}>
          <AgentContextSources value={contextRefs} onChange={context_refs => { update({ context_refs }); }} />
        </FormGroup>

        </>}
        {section === 'skills' && <FormGroup
          label={t('settings.ai.resources.assigned_skills')}
          description={t('settings.ai.resources.assigned_skills_help')}
        >
          <AgentSkillsField
            agent={{ ...agent, id: agent.id ?? '', provider, model }}
            skills={skills}
            tools={tools}
            registry={aiRegistry}
            selectedIds={selectedSkillIds}
            onChange={skill_ids => { update({ skill_ids }); }}
            onSelectSkill={onSelectSkill}
          />
        </FormGroup>}
        {(section === 'operations' || section === 'preview') && <AgentBehaviorInspection profile={form} operationsOnly={section === 'operations'} />}
      </div>
      {!agent.id && <div style={{ marginTop: '32px', display: 'flex', justifyContent: 'flex-end' }}>
        <button
          className="btn-gnosi btn-gnosi-primary"
          disabled={Boolean(currentCommandError) || !name || !provider || !model || savingAgent
            || (provider === 'openrouter' && form.openrouter_route?.model === model && !validProviderRoute(form.openrouter_route.provider))}
          onClick={() => {
            void (async () => {
              setSavingAgent(true);
              setSaveError(false);
              try {
                await onSave({
                  ...agent,
                  name,
                  command: command.trim(),
                  provider,
                  model,
                  reasoning_effort: form.reasoning_effort ?? null,
                  openrouter_route: provider === 'openrouter' ? form.openrouter_route ?? null : null,
                  icon,
                  persona,
                  out_of_scope: outOfScope,
                  context,
                  context_refs: contextRefs,
                  skill_ids: selectedSkillIds,
                  model_tier: modelTier,
                  model_tier_fallback: modelTier ? modelTierFallback : false,
                  model_strategy: { schema_version: 1, mode: 'pinned', decision_engine: 'rules', allowed_models: [] },
                });
              } catch {
                setSaveError(true);
              } finally {
                setSavingAgent(false);
              }
            })();
          }}
          style={{ padding: '14px 28px', borderRadius: '18px' }}
        >
          {savingAgent && <BusySpinner size={16} />}
          {t(agent.id ? 'settings.ai.assistant.save_changes' : purpose === 'principal' ? 'settings.ai.assistant.configure_action' : 'settings.ai.assistant.create_profile')}
        </button>
      </div>}
      {saveError && <p role="alert">{t('settings.ai.model_strategy.save_error')}</p>}
    </div>
  );
}
