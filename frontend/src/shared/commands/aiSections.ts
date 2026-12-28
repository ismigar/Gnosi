export const AI_SECTIONS = {
  models: 'navigation.models',
  consumption: 'settings.ai.consumption.title',
  agents: 'settings.ai.assistant.title',
  memory: 'learning.memory_title',
  voice: 'speech.title',
  skills: 'settings.ai.resources.skills_tab',
  tools: 'settings.ai.resources.tools_tab',
} as const;

export function aiLabel(section: string) {
  return Object.hasOwn(AI_SECTIONS, section) ? AI_SECTIONS[section as keyof typeof AI_SECTIONS] : 'settings.tabs.ai';
}
