import { settingsPanelLoaders } from '../settingsPanelLoaders';
import type { SettingsController } from '../useGlobalSettingsController';

let current: SettingsController | undefined;
export function snapshot(): SettingsController {
  if (!current) throw new Error('Controller not mounted');
  return current;
}

export function captureSettingsController(value: SettingsController) {
  current = value;
}

export function resetSettingsHarness() {
  current = undefined;
}

export function settingsDialog(): HTMLElement {
  const dialog = document.body.querySelector<HTMLElement>('[role="dialog"][aria-labelledby="settings-modal-title"]');
  if (!dialog) throw new Error('Missing settings dialog');
  return dialog;
}

export async function preloadSettingsPanels() {
  // Preload the editors before fake timers so a slow transform cannot strand an act scope.
  const panels = ['accounts', 'reader', 'graph', 'ai', 'plugins'] as const;
  await Promise.all([
    ...panels.map(panel => settingsPanelLoaders[panel]()),
    import('../../../literature/settings/ResourcesPluginConfig'),
  ]);
}
