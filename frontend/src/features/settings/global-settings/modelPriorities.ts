import { modelDisplayName } from '../../../shared/ai/modelDisplayName';
import { compatibleAlternatives, modelRouteKey, readModelStrategy, type AgentModelRoute, type AgentModelStrategy } from './agentModelStrategy';
import { validProviderRoute } from './agentProviderRoute';
import type { AgentDraft, SettingsModel } from './types';

const names: Record<string, string> = { openai: 'OpenAI', openrouter: 'OpenRouter', ollama: 'Ollama',
  anthropic: 'Anthropic', groq: 'Groq', deepseek: 'DeepSeek', mistral: 'Mistral', lmstudio: 'LM Studio' };

export function routeLabel(route: AgentModelRoute, registry: SettingsModel[]) {
  if (!route.provider) return route.model;
  const match = registry.find(row => row.provider === route.provider && row.model_id === route.model);
  const label = modelDisplayName(match) || route.model;
  const ambiguous = registry.some(row => row.enabled && row.provider === route.provider && row.model_id !== route.model
    && modelDisplayName(row) === label);
  return [names[route.provider] ?? route.provider, label, ambiguous ? route.model : ''].filter(Boolean).join(' · ');
}

export function profileStrategy(raw: unknown): AgentModelStrategy {
  const strategy = readModelStrategy(raw);
  return strategy.mode === 'ordered' && strategy.allowed_models.length ? strategy : readModelStrategy(null);
}

export function priorityRoutes(agent: AgentDraft): AgentModelRoute[] {
  const primary: AgentModelRoute = { provider: agent.provider || '', model: agent.model || '' };
  if (primary.provider === 'openrouter' && agent.openrouter_route?.model === primary.model) {
    primary.openrouter_route = agent.openrouter_route;
  }
  return [primary, ...profileStrategy(agent.model_strategy).allowed_models];
}

export function validPriorities(agent: AgentDraft) {
  return priorityRoutes(agent).every(route => validProviderRoute(route.openrouter_route?.provider));
}

export function compatibleOrder([first, ...others]: AgentModelRoute[], registry: SettingsModel[]) {
  if (!first) return false;
  const allowed = new Set(compatibleAlternatives(first.provider, first.model, registry)
    .map(row => modelRouteKey({ provider: row.provider, model: row.model_id })));
  return others.every(route => allowed.has(modelRouteKey(route)));
}

export function priorityPatch(agent: AgentDraft, [first, ...others]: AgentModelRoute[]) {
  if (!first) throw new Error('Missing primary model');
  const same = first.provider === agent.provider && first.model === agent.model;
  const strategy: AgentModelStrategy = { schema_version: 1, mode: others.length ? 'ordered' : 'pinned',
    decision_engine: 'rules', allowed_models: others };
  return { provider: first.provider, model: first.model, model_strategy: strategy,
    openrouter_route: first.openrouter_route ?? null, reasoning_effort: same ? agent.reasoning_effort : null };
}
