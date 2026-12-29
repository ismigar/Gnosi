import { compatibleOrder, priorityPatch, priorityRoutes } from '../global-settings/modelPriorities';
import type { SettingsAgent, SettingsModel } from '../global-settings/types';
import { recommendedModelProfile } from '../../../shared/ai/agentModelRecommendation';
import type { TaskId } from './taskRecommendations';

/** Reassign the primary while preserving compatible explicit priorities. */
export function withBotModel(bot: SettingsAgent, provider: string, model: string, registry: SettingsModel[] = []): SettingsAgent {
    const routes = priorityRoutes(bot);
    const index = routes.findIndex(item => item.provider === provider && item.model === model);
    const primary = routes[index] ?? { provider, model };
    const remaining = routes.filter((_, position) => position !== (index < 0 ? 0 : index));
    const next = index === 0 ? routes : [primary, ...remaining.filter(item => compatibleOrder([primary, item], registry))];
    const updated: SettingsAgent = { ...bot, ...priorityPatch(bot, next) };
    if (!bot.openrouter_route && !primary.openrouter_route) delete updated.openrouter_route;
    if (bot.model_tier) {
        updated.model_tier = '';
        updated.model_tier_fallback = false;
    }
    return updated;
}

export function botTask(bot: SettingsAgent | undefined, principalId: string): TaskId {
    if (!bot) return 'analyse';
    if (bot.managed_by === 'builtin:llm-wiki') return 'book';
    const role = recommendedModelProfile(bot, principalId);
    return role === 'director' ? 'workflow' : role === 'administrative' ? 'extract'
        : role === 'worker' ? 'classify' : role === 'documentalist' ? 'retrieve' : 'analyse';
}
