import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../tests/mount-react';
import { DEFAULT_CONFIG } from './model';
import GenogramView from './GenogramView';

const update = vi.fn();
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock('../../shared/api/genograms', () => ({ genogramRequestContext: () => ({ vaultId: 'test' }) }));
vi.mock('./useGenogram', () => ({ useGenogram: () => ({
  config: DEFAULT_CONFIG, update, reload: vi.fn(), loading: false,
  visible: { people: [], relations: [] },
}) }));

it('keeps zoom available and preserves export options separately from the saved view', () => {
  const { container } = mountTestComponent(<GenogramView view={{ id: 'family' }} eligibleIds={[]} />);
  const click = (label: string) => {
    const button = [...container.querySelectorAll('button')].find(item => (item.getAttribute('aria-label') || item.textContent) === label);
    if (!button) throw new Error(`Missing button: ${label}`);
    act(() => { button.click(); });
  };
  const diagram = container.querySelector('svg[data-bounds]');
  const before = diagram?.getAttribute('viewBox');
  click('bulk_actions.export');
  click('genograms.mosaic');
  click('genograms.zoom_in');
  expect(diagram?.getAttribute('viewBox')).not.toBe(before);
  expect(update).not.toHaveBeenCalled();
  click('views_header.view_settings');
  expect(container.textContent).not.toContain('genograms.paper');
  click('genograms.legend');
  expect(update).toHaveBeenCalledExactlyOnceWith({ legend: false });
  click('bulk_actions.export');
  expect(container.querySelector('[role=switch]')?.getAttribute('aria-checked')).toBe('true');
  expect(container.textContent).not.toContain('genograms.legend');
  expect([...container.querySelectorAll('button')].filter(button => button.textContent === 'genograms.export' && button.disabled)).toHaveLength(3);
});
