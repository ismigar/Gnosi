import { act, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import ContactsPage from './ContactsPage';

const records = [
  { id: 'a', source: 'first@test.org', name: 'Ada', email: 'ADA@test.org', company: 'Engines', emails: [{ label: 'home', value: 'ADA@test.org' }], type: 'b2b' },
  { id: 'c', source: 'first@test.org', name: 'Ada', email: 'ada@test.org', company: 'Original C', type: 'b2b' },
  { id: 'b', source: 'second@test.org', name: 'Ada', email: 'ada@test.org', company: 'Machines', emails: [{ label: 'work', value: 'ada@test.org' }], phone: '123456789', type: 'b2b' },
];
vi.mock('../../shared/plugins/usePlugins', () => ({ usePlugins: () => ({ isEnabled: () => true }) }));
vi.mock('../mail', async importOriginal => ({
  ...await importOriginal<typeof import('../mail')>(),
  ContactMailComposer: ({ to, close }: { to: string; close: () => void }) =>
    <button className="composer" onClick={close}>{to}</button>,
}));
vi.mock('../../shared/routing/visits', () => ({ useVisitBlocker: vi.fn(), useVisitState: (_key: string, value: unknown) => useState(value) }));
vi.mock('../../shared/ui/layout/AppHeader', () => ({ AppHeader: () => null }));
vi.mock('../../shared/platform/close-active-surface', () => ({ useCloseActiveSurface: vi.fn() }));
vi.mock('../../shared/api/useIntegrationsData', () => ({ useIntegrations: () => ({}) }));
vi.mock('../../shared/api/useContactsData', () => ({
  useContacts: () => ({ data: records }),
  useCreateContact: vi.fn(), useDeleteContact: vi.fn(), useUpdateContact: vi.fn(),
}));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ i18n: { language: 'en' }, t: (_key: string, fallback: string) => fallback }) }));

it('shows one row, both sources and companies, and edits only the chosen original', () => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  const host = document.createElement('div');
  const root = createRoot(host);
  try {
    act(() => { root.render(<ContactsPage />); });
    const rows = [...host.querySelectorAll<HTMLButtonElement>('.contacts-master button')].filter(row => row.textContent.includes('Ada'));
    expect(rows).toHaveLength(1);
    act(() => { rows[0]?.click(); });
    const link = host.querySelector<HTMLAnchorElement>('a[href^="mailto:"]');
    expect(host.querySelector('a[href="tel:123456789"] svg')).toBeTruthy();
    act(() => { link?.click(); });
    const composer = host.querySelector<HTMLButtonElement>('.contacts-detail-pane .composer');
    expect(composer?.textContent).toBe('ADA@test.org');
    act(() => { composer?.click(); });
    const detail = host.querySelector('.contact-detail');
    if (!detail) throw new Error('Missing detail');
    for (const value of ['first@test.org', 'second@test.org', 'Engines', 'Machines', '123456789']) {
      expect(detail.textContent).toContain(value);
    }
    expect(detail.querySelectorAll('a[href^="mailto:"]')).toHaveLength(1);
    expect(detail.querySelector('section')?.textContent).toContain('Home');
    expect(detail.querySelector('section')?.textContent).toContain('Work');
    expect(detail.querySelectorAll('strong')).toHaveLength(2);
    expect(detail.textContent).toContain('Different labels');
    expect(detail.textContent).toContain('Different values');
    expect(detail.textContent).toContain('Card 2');
    const edits = [...detail.querySelectorAll('button')].filter(button => button.textContent.includes('Edit'));
    act(() => edits[1]?.click());
    expect(host.querySelector<HTMLSelectElement>('select[name=source]')?.value).toBe('first@test.org');
    expect(host.querySelector<HTMLInputElement>('input[name=company]')?.value).toBe('Original C');
    expect([...host.querySelectorAll('input')].some(input => input.value === '123456789')).toBe(false);
  } finally {
    act(() => { root.unmount(); });
    vi.unstubAllGlobals();
  }
});
