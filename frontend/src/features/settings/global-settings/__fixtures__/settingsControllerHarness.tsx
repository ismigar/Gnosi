import { MemoryRouter, useLocation } from 'react-router-dom';
import { useLayoutEffect } from 'react';
import { TestApiProvider } from '../../../../../tests/TestApiProvider';
import { queryClient } from '../../../../shared/api/query-client';
import { AgentsPanel } from '../AgentsPanel';
import { GlobalSettingsView } from '../GlobalSettingsView';
import { ModelBudget } from '../ModelBudget';
import { settingsPanelLoaders } from '../settingsPanelLoaders';
import type { GlobalSettingsModalProps } from '../types';
import { useGlobalSettingsController, type SettingsController } from '../useGlobalSettingsController';

let current: SettingsController | undefined;
export function snapshot(): SettingsController {
  if (!current) throw new Error('Controller not mounted');
  return current;
}
function LocationProbe() { const location = useLocation(); return <output data-testid="location">{location.pathname + location.search}</output>; }
export function Harness(props: GlobalSettingsModalProps & { showView?: boolean; showAgents?: boolean; showBudget?: boolean }) {
  const controller = useGlobalSettingsController(props);
  useLayoutEffect(() => { current = controller; });
  if (props.showAgents) return <AgentsPanel context={controller} />;
  if (props.showBudget) return <ModelBudget context={controller} />;
  return props.showView ? <TestApiProvider client={queryClient}>
    <MemoryRouter><GlobalSettingsView context={controller} /><LocationProbe /></MemoryRouter>
  </TestApiProvider> : null;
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
