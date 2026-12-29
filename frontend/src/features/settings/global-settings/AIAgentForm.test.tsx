import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';
import { AIAgentForm } from './AIAgentForm';
import type { AgentDraft, SettingsModel } from './types';
import { fetchAiCatalog, fetchAiModelReasoning } from '../../../shared/api/ai';

vi.mock('../AIModelComparisonModal', () => ({ default: (props: { initialBotId: string; onAssignModel: (id: string, provider: string, model: string) => void }) => <div data-testid="model-comparison" data-bot={props.initialBotId}>{['alpha||small', 'beta||large', 'ollama||local'].map(route => <button key={route} onClick={() => { const [provider, model] = route.split('||'); props.onAssignModel(props.initialBotId, provider || '', model || ''); }}>{route}</button>)}</div> }));
vi.mock('../../../shared/editor/InstructionRichEditor', () => ({ default: () => null }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock('./AgentIconSelect', () => ({ AgentIconSelect: () => null }));
vi.mock('../../agent-context/AgentContextSources', () => ({ default: () => null }));
vi.mock('../AI/AIResourcesSettings', () => ({ AgentSkillsField: () => null }));
vi.mock('../AI/modelReliability', () => ({ MODEL_FAULT_REASONS: {}, findModelFault: () => null, useModelReliability: () => [] }));
vi.mock('../../../shared/api/ai', () => ({ fetchAiModelReasoning: vi.fn(), fetchAiCatalog: vi.fn().mockResolvedValue({ config: { providers: {} } }), setAiProviderCredentials: vi.fn(), setAiProviderStatus: vi.fn() }));

const registry = [
  { provider: 'alpha', model_id: 'small', enabled: true, tags: ['tools'] },
  { provider: 'beta', model_id: 'large', enabled: true, tags: ['tools', 'code'] },
  { provider: 'beta', model_id: 'incompatible', enabled: true, tags: [] },
  { provider: 'beta', model_id: 'disabled', enabled: false, tags: ['tools'] },
  { provider: 'ollama', model_id: 'local', enabled: true, tags: ['tools'] },
] as SettingsModel[];
const agent: AgentDraft = { id: 'principal', name: 'Assistant', provider: 'alpha', model: 'small',
  persona: 'Keep these instructions', context: 'Reference context', skill_ids: ['research'] };
const onSave = vi.fn<(agent: AgentDraft) => Promise<void>>();
let host: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.clearAllMocks();
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  host = document.createElement('div'); document.body.append(host); root = createRoot(host);
  onSave.mockResolvedValue();
  vi.mocked(fetchAiModelReasoning).mockResolvedValue({ supported_efforts: ['none', 'low', 'medium', 'high', 'xhigh', 'max'], default_effort: 'medium', source: 'openrouter' });
  vi.mocked(fetchAiCatalog).mockResolvedValue({ catalog: { providers: [] }, config: { providers: {} } });
});
afterEach(() => { act(() => { root.unmount(); }); host.remove(); vi.unstubAllGlobals(); });

function Harness({ draft = agent, models = registry, purpose = 'profile' }: { draft?: AgentDraft; models?: SettingsModel[]; purpose?: 'principal' | 'profile' }) {
  return <AIAgentForm agent={draft} purpose={purpose} aiRegistry={models} skills={[]} tools={[]} onSave={onSave} onChange={value => { void onSave(value); }} />;
}
function render(draft = agent, models = registry) {
  act(() => { root.render(<Harness draft={draft} models={models} />); });
}
function select(label: string, value: string) {
  if (label === 'profile_model') {
    const open = [...host.querySelectorAll('button')].find(button => button.textContent === 'model_comparison.choose_bot_model');
    act(() => { open?.click(); });
    expect(host.querySelector('[data-testid="model-comparison"]')?.getAttribute('data-bot')).toBe('principal');
    const choice = [...host.querySelectorAll('button')].find(button => button.textContent === value);
    act(() => { choice?.click(); });
    return;
  }
  const element = host.querySelector<HTMLSelectElement>(`select[aria-label="settings.ai.assistant.${label}"]`);
  if (!element) throw new Error(`Missing select: ${label}`);
  act(() => { element.value = value; element.dispatchEvent(new Event('change', { bubbles: true })); });
}
async function click(text: string) {
  const button = [...host.querySelectorAll('button')].find(item => item.textContent === text);
  if (!button) throw new Error(`Missing button: ${text}`);
  await act(async () => { button.click(); await Promise.resolve(); });
}

it('keeps legacy agents fixed and retains their instructions and capabilities on save', () => {
  render();
  expect(host.querySelector<HTMLSelectElement>('select[aria-label="settings.ai.assistant.priority"]')?.value).toBe('alpha:small');
  expect(host.querySelector('[role="switch"]')).toBeNull();
  select('profile_model', 'alpha||small');
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ ...agent,
    model_strategy: { schema_version: 1, mode: 'pinned', decision_engine: 'rules', allowed_models: [] } }));
});

it('removes legacy model alternatives and saves exactly one selected LLM', () => {
  render({ ...agent, model_strategy: { schema_version: 1, mode: 'adaptive', decision_engine: 'jev', allowed_models: [{ provider: 'beta', model: 'large' }] } });
  expect(host.querySelector('select[aria-label="settings.ai.assistant.reasoning_effort"]')).toBeNull();
  select('profile_model', 'ollama||local');
  expect(onSave.mock.calls[0]?.[0]).toMatchObject({ provider: 'ollama', model: 'local', model_strategy: { schema_version: 1, mode: 'pinned', decision_engine: 'rules', allowed_models: [] } });
});

it('does not save on mount or show a save button for existing profiles', () => {
  render();
  expect(onSave).not.toHaveBeenCalled();
  expect(host.querySelector('button[aria-pressed]')).not.toBeNull();
  expect(Array.from(host.querySelectorAll('button')).some(button => button.textContent === 'save')).toBe(false);
});

it.each(['principal', 'profile'] as const)('distinguishes %s setup from an existing profile edit', async purpose => {
  const newProfile = { ...agent, id: undefined };
  act(() => { root.render(<Harness draft={newProfile} purpose={purpose} />); });
  expect(host.querySelector('h3')?.textContent).toBe(purpose === 'principal'
    ? 'settings.ai.assistant.setup' : 'settings.ai.assistant.new_profile');
  expect(host.textContent).toContain('settings.ai.assistant.profile_name');
  expect(host.textContent).not.toContain('settings.ai.new_agent_title');
  await click(purpose === 'principal' ? 'settings.ai.assistant.configure_action' : 'settings.ai.assistant.create_profile');
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ name: agent.name, model: agent.model }));
});

it('localizes a shipped profile name without persisting the translation on other edits', () => {
  render({ ...agent, name: 'Mail', managed_by: 'builtin:mail' });
  expect(host.querySelector<HTMLInputElement>('input')?.value).toBe('settings.ai.assistant.builtin_profiles.mail');
  select('profile_model', 'beta||large');
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ name: 'Mail' }));
});

function enterCommand(value: string) {
  const input = host.querySelector<HTMLInputElement>('input[aria-label="agent_commands.label"]');
  if (!input) throw new Error('Missing command field');
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
}

it('saves and removes a command without changing the agent model, instructions or skills', () => {
  render({ ...agent, command: '/old' });
  expect(host.querySelector<HTMLInputElement>('input[aria-label="agent_commands.label"]')?.value).toBe('/old');
  enterCommand('/TRADUCTOR');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ ...agent, command: '/traductor' }));
  enterCommand('');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ ...agent, command: '' }));
});

it('does not persist invalid or duplicate commands', () => {
  act(() => { root.render(<AIAgentForm agent={agent} otherCommands={['/other']} aiRegistry={registry} skills={[]} tools={[]} onSave={onSave} onChange={value => { void onSave(value); }} />); });
  enterCommand('/bad command');
  expect(host.textContent).toContain('agent_commands.agent_command_invalid');
  enterCommand('/OTHER');
  expect(host.textContent).toContain('agent_commands.agent_command_duplicate');
  expect(onSave).not.toHaveBeenCalled();
});

const luna = { ...agent, provider: 'openrouter', model: 'openai/gpt-6-luna' };
const sol = { ...agent, provider: 'openai', model: 'gpt-6.2-sol' };
const reasoningModels = [...registry, ...[luna, sol].map(({ provider, model }) => ({
  provider, model_id: model, enabled: true,
}))] as SettingsModel[];

it('offers only provider-supported efforts and autosaves medium without changing the model', async () => {
  await act(async () => { render(luna, reasoningModels); await Promise.resolve(); });
  const field = host.querySelector<HTMLSelectElement>('select[aria-label="settings.ai.assistant.reasoning_effort"]');
  expect([...(field?.options ?? [])].map(option => option.value)).toEqual(['', 'none', 'low', 'medium', 'high', 'xhigh', 'max']);
  expect(onSave).not.toHaveBeenCalled();
  select('reasoning_effort', 'medium');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ ...luna, reasoning_effort: 'medium' }));
  select('reasoning_effort', '');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ reasoning_effort: null }));
});

it('restores saved effort and clears it when choosing a different model', async () => {
  await act(async () => { render({ ...luna, reasoning_effort: 'medium' }, reasoningModels); await Promise.resolve(); });
  expect(host.querySelector<HTMLSelectElement>('select[aria-label="settings.ai.assistant.reasoning_effort"]')?.value).toBe('medium');
  select('profile_model', 'beta||large');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ provider: 'beta', model: 'large', reasoning_effort: null }));
  expect(host.querySelector('select[aria-label="settings.ai.assistant.reasoning_effort"]')).toBeNull();
});

it('loads direct OpenAI efforts and saves high on the selected Sol profile', async () => {
  vi.mocked(fetchAiModelReasoning).mockResolvedValue({
    supported_efforts: ['low', 'medium', 'high', 'xhigh', 'max'], default_effort: null, source: 'verified_snapshot',
  });
  await act(async () => { render(sol, reasoningModels); await Promise.resolve(); });
  expect(fetchAiModelReasoning).toHaveBeenCalledWith(sol.provider, sol.model, expect.any(AbortSignal));
  select('reasoning_effort', 'high');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ ...sol, reasoning_effort: 'high' }));
});

it('does not invent choices for a model without effort metadata', async () => {
  vi.mocked(fetchAiModelReasoning).mockResolvedValue({ supported_efforts: [], default_effort: null, source: 'openrouter' });
  await act(async () => { render(luna, reasoningModels); await Promise.resolve(); });
  expect(host.querySelector('select[aria-label="settings.ai.assistant.reasoning_effort"]')).toBeNull();
});

it('saves reasoning when creating an assistant', async () => {
  await act(async () => { render({ ...luna, id: undefined }, reasoningModels); await Promise.resolve(); });
  select('reasoning_effort', 'medium');
  expect(onSave).not.toHaveBeenCalled();
  await click('settings.ai.assistant.create_profile');
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ provider: luna.provider, model: luna.model, reasoning_effort: 'medium' }));
});

it('ignores a late metadata response after the user changes model', async () => {
  let resolve!: (value: Awaited<ReturnType<typeof fetchAiModelReasoning>>) => void;
  vi.mocked(fetchAiModelReasoning).mockReturnValue(new Promise(done => { resolve = done; }));
  render(luna, reasoningModels);
  select('profile_model', 'beta||large');
  await act(async () => { resolve({ supported_efforts: ['medium'], default_effort: 'medium', source: 'openrouter' }); await Promise.resolve(); });
  expect(host.querySelector('select[aria-label="settings.ai.assistant.reasoning_effort"]')).toBeNull();
});

function enterUpstream(value: string) {
  const input = host.querySelector<HTMLInputElement>('input[aria-label="settings.ai.assistant.upstream_provider"]');
  if (!input) throw new Error('Missing upstream provider field');
  act(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
}

it('saves and clears a fixed upstream tied to the current model while preserving the bot', async () => {
  await act(async () => { render(luna, reasoningModels); await Promise.resolve(); });
  enterUpstream('deepinfra');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ ...luna,
    openrouter_route: { model: luna.model, provider: 'deepinfra' } }));
  enterUpstream('');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ openrouter_route: null }));
});

it('does not autosave an invalid provider identifier', async () => {
  await act(async () => { render(luna, reasoningModels); await Promise.resolve(); });
  enterUpstream('https://invalid.example');
  expect(onSave).not.toHaveBeenCalled();
  expect(host.querySelector('[role="alert"]')?.textContent).toBe('settings.ai.assistant.upstream_provider_invalid');
});

it('keeps a saved upstream model-specific and clears it on a new model selection', async () => {
  await act(async () => { render({ ...luna, openrouter_route: { model: luna.model, provider: 'deepinfra' } }, reasoningModels); await Promise.resolve(); });
  expect(host.querySelector<HTMLInputElement>('input[aria-label="settings.ai.assistant.upstream_provider"]')?.value).toBe('deepinfra');
  select('profile_model', 'beta||large');
  expect(onSave).toHaveBeenLastCalledWith(expect.objectContaining({ provider: 'beta', model: 'large', openrouter_route: null }));
  expect(host.querySelector('input[aria-label="settings.ai.assistant.upstream_provider"]')).toBeNull();
});

it('shows automatic routing for a stale choice saved for another model', async () => {
  await act(async () => { render({ ...luna, openrouter_route: { model: 'another', provider: 'deepinfra' } }, reasoningModels); await Promise.resolve(); });
  expect(host.querySelector<HTMLInputElement>('input[aria-label="settings.ai.assistant.upstream_provider"]')?.value).toBe('');
  expect(onSave).not.toHaveBeenCalled();
});

it('persists the selected upstream when creating a bot', async () => {
  await act(async () => { render({ ...luna, id: undefined }, reasoningModels); await Promise.resolve(); });
  enterUpstream('deepinfra');
  expect(onSave).not.toHaveBeenCalled();
  await click('settings.ai.assistant.create_profile');
  expect(onSave).toHaveBeenCalledWith(expect.objectContaining({ openrouter_route: { model: luna.model, provider: 'deepinfra' } }));
});

it('orders provider/model pairs, keeps OpenRouter pins attached and reloads a plugin profile', async () => {
  const models = [
    { provider: 'openrouter', model_id: 'openai/luna', alias: 'Luna', enabled: true, tags: ['tools'] },
    { provider: 'openai', model_id: 'luna', alias: 'Luna', enabled: true, tags: ['tools'] },
    ...registry,
  ] as SettingsModel[];
  const translation = { ...agent, id: 'translator', managed_by: 'builtin:translation',
    provider: 'openrouter', model: 'openai/luna', openrouter_route: { model: 'openai/luna', provider: 'openai' } };
  await act(async () => { render(translation, models); await Promise.resolve(); });
  const rows = () => [...host.querySelectorAll<HTMLSelectElement>('select[aria-label="settings.ai.assistant.priority"]')];
  const add = host.querySelector<HTMLSelectElement>('select[aria-label="settings.ai.assistant.priority_add"]');
  expect(rows()[0]?.selectedOptions[0]?.textContent).toBe('OpenRouter · Luna');
  expect(add?.textContent).toContain('OpenAI · Luna');
  expect([...add?.options ?? []].map(option => option.value)).toEqual(['', 'openai:luna', 'alpha:small', 'beta:large']);
  select('priority_add', 'openai:luna');
  select('priority_add', 'alpha:small');
  expect(rows().map(row => row.value)).toEqual(['openrouter:openai/luna', 'openai:luna', 'alpha:small']);
  await act(async () => { host.querySelector<HTMLButtonElement>('button[aria-label="settings.ai.assistant.priority_down"]')?.click(); await Promise.resolve(); });
  const saved = onSave.mock.calls.at(-1)?.[0];
  expect(saved).toMatchObject({ provider: 'openai', model: 'luna', openrouter_route: null, managed_by: 'builtin:translation',
    model_strategy: { mode: 'ordered', allowed_models: [
      { provider: 'openrouter', model: 'openai/luna', openrouter_route: translation.openrouter_route },
      { provider: 'alpha', model: 'small' },
    ] } });
  act(() => { root.render(null); });
  await act(async () => { render(saved, models); await Promise.resolve(); });
  expect(rows().map(row => row.value)).toEqual(['openai:luna', 'openrouter:openai/luna', 'alpha:small']);
  enterCommand('/translate');
  expect(onSave.mock.calls.at(-1)?.[0].model_strategy).toEqual(saved?.model_strategy);
  await click('settings.ai.model_tier_standard');
  expect(rows()).toHaveLength(0);
  await click('settings.ai.model_tier_pinned');
  expect(rows()).toHaveLength(3);
  const removeLast = () => { [...host.querySelectorAll<HTMLButtonElement>('button[aria-label="settings.ai.assistant.priority_remove"]')].at(-1)?.click(); };
  act(removeLast);
  act(removeLast);
  expect(onSave.mock.calls.at(-1)?.[0].model_strategy).toMatchObject({ mode: 'pinned', allowed_models: [] });
});

it('creates an agent with explicit priorities and allows changing the provider directly', async () => {
  render({ ...agent, id: undefined });
  select('priority', 'beta:large');
  select('priority_add', 'alpha:small');
  expect(onSave).not.toHaveBeenCalled();
  await click('settings.ai.assistant.create_profile');
  expect(onSave.mock.calls[0]?.[0]).toMatchObject({ provider: 'beta', model: 'large',
    model_strategy: { mode: 'ordered', allowed_models: [{ provider: 'alpha', model: 'small' }] } });
});
