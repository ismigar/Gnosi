import { MemoryRouter, useLocation } from 'react-router-dom';
import { useLayoutEffect } from 'react';
import { TestApiProvider } from '../../../../../tests/TestApiProvider';
import { queryClient } from '../../../../shared/api/query-client';
import { AgentsPanel } from '../AgentsPanel';
import { GlobalSettingsView } from '../GlobalSettingsView';
import { ModelBudget } from '../ModelBudget';
import { captureSettingsController } from './settingsControllerHarnessState';
import type { GlobalSettingsModalProps } from '../types';
import { useGlobalSettingsController } from '../useGlobalSettingsController';

function LocationProbe() { const location = useLocation(); return <output data-testid="location">{location.pathname + location.search}</output>; }
export function Harness(props: GlobalSettingsModalProps & { showView?: boolean; showAgents?: boolean; showBudget?: boolean }) {
  const controller = useGlobalSettingsController(props);
  useLayoutEffect(() => { captureSettingsController(controller); });
  if (props.showAgents) return <AgentsPanel context={controller} />;
  if (props.showBudget) return <ModelBudget context={controller} />;
  return props.showView ? <TestApiProvider client={queryClient}>
    <MemoryRouter><GlobalSettingsView context={controller} /><LocationProbe /></MemoryRouter>
  </TestApiProvider> : null;
}
