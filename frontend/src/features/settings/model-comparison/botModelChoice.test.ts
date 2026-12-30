import { expect, it } from 'vitest';
import { botTask, withBotModel } from './botModelChoice';
import type { SettingsAgent, SettingsModel } from '../global-settings/types';

it('changes only model selection and resets reasoning on a different route', () => {
    const bot: SettingsAgent = { id: 'knowledge', name: 'Knowledge', provider: 'old', model: 'one', reasoning_effort: 'low',
        persona: 'Read faithfully', skill_ids: ['reading'], context: 'Preserve quotes', enabled: false,
        model_strategy: { schema_version: 1, mode: 'adaptive', decision_engine: 'rules', allowed_models: [] } };
    const next = withBotModel(bot, 'new', 'two');
    expect(next).toEqual({ ...bot, provider: 'new', model: 'two', reasoning_effort: null,
        model_strategy: { schema_version: 1, mode: 'pinned', decision_engine: 'rules', allowed_models: [] } });
    expect(bot.model).toBe('one');
    expect(withBotModel(bot, 'old', 'one').reasoning_effort).toBe('low');
});

it('uses book reading for Knowledge and sequential workflows for the principal', () => {
    expect(botTask({ id: 'wiki', managed_by: 'builtin:llm-wiki' }, 'principal')).toBe('book');
    expect(botTask({ id: 'principal' }, 'principal')).toBe('workflow');
    expect(botTask({ id: 'mail', managed_by: 'builtin:mail' }, 'principal')).toBe('extract');
});

it('promotes the next configured route when a confirmed deactivation removes the primary', async () => {
    const { detachBotModels } = await import('./detachBotModels');
    const pin = { model: 'openai/luna', provider: 'openai' };
    const bot: SettingsAgent = { id: 'translator', provider: 'openai', model: 'luna',
        model_strategy: { schema_version: 1, mode: 'ordered', decision_engine: 'rules',
            allowed_models: [{ provider: 'openrouter', model: 'openai/luna', openrouter_route: pin }] } };
    expect(detachBotModels(bot, [{ provider: 'openai', model: 'luna' }])).toMatchObject({
        provider: 'openrouter', model: 'openai/luna', openrouter_route: pin,
        model_strategy: { mode: 'pinned', allowed_models: [] },
    });
});

it('drops incompatible alternatives when deactivation promotes a vision model', async () => {
    const { detachBotModels } = await import('./detachBotModels');
    const bot: SettingsAgent = { id: 'translator', provider: 'openai', model: 'first',
        model_strategy: { schema_version: 1, mode: 'ordered', decision_engine: 'rules',
            allowed_models: ['second', 'third', 'last'].map(model => ({ provider: 'openai', model })) } };
    const rows = ['second', 'third', 'last'].map(model_id => ({
        provider: 'openai', model_id, enabled: true, tags: model_id === 'third' ? ['tools'] : ['tools', 'vision'],
    })) as SettingsModel[];
    expect(detachBotModels(bot, [{ provider: 'openai', model: 'first' }], rows)).toMatchObject({
        model: 'second', model_strategy: { mode: 'ordered', allowed_models: [{ provider: 'openai', model: 'last' }] },
    });
});
