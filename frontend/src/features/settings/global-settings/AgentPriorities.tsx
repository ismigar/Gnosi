import { ArrowDown, ArrowUp, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { AgentProviderRouteField } from './AgentProviderRouteField';
import { compatibleAlternatives, MAX_ALTERNATIVES, modelRouteKey, type AgentModelRoute } from './agentModelStrategy';
import { compatibleOrder, priorityPatch, priorityRoutes, routeLabel } from './modelPriorities';
import type { AgentDraft, SettingsModel } from './types';

interface Props {
  agent: AgentDraft;
  registry: SettingsModel[];
  onChange: (patch: ReturnType<typeof priorityPatch>) => void;
}

export function AgentPriorities({ agent, registry, onChange }: Props) {
  const { t } = useTranslation();
  const routes = priorityRoutes(agent);
  const enabled = registry.filter(row => row.enabled && row.provider && row.model_id);
  const primary = routes[0];
  const alternatives = primary?.provider && primary.model && enabled.some(row => row.provider === primary.provider && row.model_id === primary.model)
    ? compatibleAlternatives(primary.provider, primary.model, enabled) : [];
  const multiple = routes.length > 1;
  const change = (next: AgentModelRoute[]) => { onChange(priorityPatch(agent, next)); };
  const unused = (models: SettingsModel[], index: number) => models
    .map(row => ({ provider: row.provider, model: row.model_id }))
    .filter(option => !routes.some((item, i) => i !== index && modelRouteKey(item) === modelRouteKey(option)));
  const add = unused(alternatives, routes.length);
  const picker = (index: number, label: string, choices: AgentModelRoute[]) => {
    const current = routes[index];
    const value = current?.provider && current.model ? modelRouteKey(current) : '';
    return <select className="gnosi-select" aria-label={label} value={value}
      style={{ minWidth: 0, flex: '1 1 16rem', width: '100%', textOverflow: 'ellipsis' }}
      onChange={event => {
        const picked = choices.find(item => modelRouteKey(item) === event.target.value);
        if (!picked) return;
        const next = [...routes];
        next[index] = picked;
        change(next);
      }}>
      {!value && <option value="" disabled>{label}</option>}
      {value && current && !choices.some(item => modelRouteKey(item) === value)
        && <option value={value} disabled>{routeLabel(current, registry)}</option>}
      {choices.map(option => <option key={modelRouteKey(option)} value={modelRouteKey(option)}>{routeLabel(option, registry)}</option>)}
    </select>;
  };
  return <div style={{ display: 'grid', gap: 12, marginBlock: 12, minWidth: 0, gridTemplateColumns: 'minmax(0, 1fr)' }}>
    <div className="settings-desc">{t('settings.ai.assistant.priority_help')}</div>
    {routes.map((route, index) => {
      const choices = index ? unused(alternatives, index) : unused(enabled, index)
        .filter(option => compatibleOrder([option, ...routes.slice(1)], enabled));
      const replace = (value: string | null) => {
        const next = [...routes];
        next[index] = { provider: route.provider, model: route.model,
          ...(value ? { openrouter_route: { model: route.model, provider: value } } : {}) };
        change(next);
      };
      const action = (offset: number, name: string, Icon: typeof X) => {
        const next = [...routes];
        next.splice(index, 1);
        if (offset) next.splice(index + offset, 0, route);
        const label = t(name, { position: index + 1 });
        const outside = index + offset < 0 || index + offset >= routes.length;
        const blocked = !outside && !compatibleOrder(next, enabled);
        return <button type="button" className="icon-btn hover-bg-strong" style={{ padding: 8, borderRadius: 10, opacity: outside || blocked ? 0.35 : 1 }}
          title={blocked ? t('settings.ai.model_strategy.alternatives_help', { count: MAX_ALTERNATIVES }) : label}
          aria-label={label} disabled={outside || blocked} onClick={() => { change(next); }}><Icon size={16} /></button>;
      };
      return <div key={modelRouteKey(route)} style={{ minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
          <strong aria-hidden="true">{index + 1}</strong>
          {picker(index, t('settings.ai.assistant.priority', { position: index + 1 }), choices)}
          {multiple && <div style={{ display: 'flex', marginInlineStart: 'auto' }}>
            {action(-1, 'settings.ai.assistant.priority_up', ArrowUp)}
            {action(1, 'settings.ai.assistant.priority_down', ArrowDown)}
            {action(0, 'settings.ai.assistant.priority_remove', X)}
          </div>}
        </div>
        {route.provider === 'openrouter' && <details style={{ marginTop: 8 }} open={Boolean(route.openrouter_route?.provider)}>
          <summary className="settings-desc" style={{ cursor: 'pointer', display: 'list-item' }}>{t('settings.ai.assistant.routing_options')}</summary>
          <AgentProviderRouteField provider={route.provider} value={route.openrouter_route?.provider} onChange={replace} />
        </details>}
      </div>;
    })}
    {routes.length <= MAX_ALTERNATIVES && add.length > 0 && picker(routes.length, t('settings.ai.assistant.priority_add'), add)}
    {!multiple && primary?.model && enabled.length > 0 && !add.length && <div className="settings-desc">{t('settings.ai.model_strategy.no_alternatives')}</div>}
  </div>;
}
