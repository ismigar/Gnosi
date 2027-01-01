import { SettingsLink } from '../../../shared/routing/SettingsLink';
import { vaultPath } from '../../../shared/routing/vaultRouting';
import { useVisitState } from '../../../shared/routing/visits';
import { useContext, useEffect, useEffectEvent, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Activity, ArrowLeft, Brain } from 'lucide-react';
import { MemorySettings } from '../../agent-learning';
import { AgentsPanel } from './AgentsPanel';
import { Bot } from 'lucide-react';
import { Clock3 } from 'lucide-react';
import { AIConsumptionDashboard } from '../AIConsumptionDashboard';
import { ModelConsumption } from './ModelConsumption';
import { Section } from '../../../shared/ui/settings/SettingsPrimitives';
import { SettingsSectionTabs } from '../../../shared/ui/settings/SettingsSectionTabs';
import { SkillsSettingsPanel } from '../AI/AIResourcesSettings';
import { Sliders } from 'lucide-react';
import { ToolsSettingsPanel } from '../AI/AIResourcesSettings';
import { Zap } from 'lucide-react';
import type { SettingsController } from './useGlobalSettingsController';
import { SpeechSettings } from '../../../shared/speech/SpeechSettings';

type Props = { context: SettingsController; focusedProfileId?: string };

export function AiPanel({ context, focusedProfileId }: Props) {
  const { aiResources, aiSection, draft, setAiSection, setDraft, setIsModelComparisonOpen, handleClose, t } = context;
  const navigate = useNavigate();
  const open = useContext(SettingsLink);
  const [selectedSkill, setSelectedSkill] = useVisitState('settings.skill', '');
  const [returnToProfile, setReturnToProfile] = useState(false);
  const openActivity = (tab = 'schedulers') => {
    const path = tab === 'history' ? '/dashboard?tab=history' : context.activityPath;
    if (open) open(path);
    else void handleClose().then(() => navigate(path));
  };
  const openOfficeHierarchy = () => {
    const path = `${vaultPath('office')}?view=hierarchy`;
    if (open) open(path);
    else void handleClose().then(() => navigate(path));
  };
  const redirect = useEffectEvent(openActivity);
  useEffect(() => {
    if (aiSection === 'automations' || aiSection === 'operations') {
      redirect(aiSection === 'operations' ? 'history' : 'schedulers');
    }
  }, [aiSection]);
  return (<>
    {!focusedProfileId && <SettingsSectionTabs
      ariaLabel={t('settings.ai.resources.sections_label')}
      activeId={aiSection}
      items={[
        { id: 'agents', icon: Bot, label: t('settings.ai.assistant.title') },
        { id: 'memory', icon: Brain, label: t('learning.memory_title') },
        { id: 'voice', icon: Activity, label: t('speech.title') },
        { id: 'skills', icon: Zap, label: t('settings.ai.resources.skills_tab') },
        { id: 'tools', icon: Sliders, label: t('settings.ai.resources.tools_tab') },
        { id: 'models', icon: Activity, label: t('settings.ai.resources.models_tab') },
        { id: 'consumption', icon: Activity, label: t('settings.ai.consumption.tab') },
      ]}
      onChange={sectionId => {
        setReturnToProfile(false);
        setAiSection(sectionId);
      }}
    />}

    {aiSection === 'models' && <div className="ai-comparison-launcher">
      <div>
        <strong>{t('model_comparison.launch_title')}</strong>
        <span>{t('model_comparison.launch_description')}</span>
      </div>
      <button type="button" className="btn-gnosi btn-gnosi-primary" onClick={() => { setIsModelComparisonOpen(true); }}>
        <Activity size={18} />
        {t('model_comparison.open')}
      </button>
    </div>}

    <ModelConsumption context={context} />

    {aiSection === 'consumption' && <AIConsumptionDashboard context={context} />}
    {aiSection === 'voice' && <Section title={t('speech.title')} icon={Activity}><SpeechSettings editable={['admin', 'owner'].includes(context.role)} /></Section>}

    {aiSection === 'models' && <div style={{ height: '30px' }} />}

    <div hidden={aiSection !== 'agents'}>
      <AgentsPanel focusedProfileId={focusedProfileId} context={context} onOpenActivity={() => { openActivity(); }} onOpenOfficeHierarchy={openOfficeHierarchy} onSelectSkill={id => { setReturnToProfile(true); setSelectedSkill(id); setAiSection('skills'); }} />
    </div>

    {aiSection === 'skills' && returnToProfile && <button
      type="button"
      className="btn-gnosi btn-gnosi-secondary"
      onClick={() => { setReturnToProfile(false); setAiSection('agents'); }}
    ><ArrowLeft size={16} />{t('settings.ai.resources.back_to_profile')}</button>}

    {aiSection === 'skills' && (
      <Section title={t('settings.ai.resources.skills_title')} icon={Zap}>
        <SkillsSettingsPanel
          resources={aiResources}
          key={selectedSkill}
          selectedSkillId={selectedSkill}
          canEdit={['admin', 'owner'].includes(context.role)}
          agents={draft.ai.agents}
          principalAgentId={draft.ai.active_agent_id}
          onAgentsChanged={agents => {
            setDraft(prev => ({
              ...prev,
              ai: { ...prev.ai, agents },
            }));
          }}
        />
      </Section>
    )}

    {aiSection === 'memory' && <Section title={t('learning.memory_title')} icon={Brain}><MemorySettings agents={draft.ai.agents} skills={aiResources.skills} principalAgentId={draft.ai.active_agent_id} canEdit={['editor', 'admin', 'owner'].includes(context.role)} /></Section>}

    {aiSection === 'tools' && (
      <Section title={t('settings.ai.resources.tools_title')} icon={Sliders}>
        <ToolsSettingsPanel resources={aiResources} onSelectSkill={id => { setSelectedSkill(id); setAiSection('skills'); }} />
      </Section>
    )}

    {aiSection !== 'agents' && <button data-settings-activity type="button" className="btn-gnosi btn-gnosi-secondary" onClick={() => { openActivity(); }}><Clock3 size={16} />{t('activity.open_activity')}</button>}
  </>);
}
