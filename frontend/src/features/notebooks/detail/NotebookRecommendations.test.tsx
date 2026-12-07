import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { GnosiApiError } from '../../../shared/api/errors';
import { importLiteratureWorks, recommendNotebookWorks, type LiteratureRecommendations } from '../../../shared/api/literature';
import ca from '../../../shared/i18n/locales/ca/translation.json';
import en from '../../../shared/i18n/locales/en/translation.json';
import es from '../../../shared/i18n/locales/es/translation.json';
import fr from '../../../shared/i18n/locales/fr/translation.json';
import { NotebookRecommendations } from './NotebookRecommendations';

vi.mock('../../../shared/api/literature', () => ({
  importLiteratureWorks: vi.fn(),
  recommendNotebookWorks: vi.fn(),
}));

const books = { ca, en, es, fr };
const empty: LiteratureRecommendations = { provider: 'fixture', seed_count: 2, works: [] };
let container: HTMLDivElement;
let root: Root;

beforeEach(() => {
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  vi.resetAllMocks();
  container = document.createElement('div');
  root = createRoot(container);
});

afterEach(() => {
  act(() => { root.unmount(); });
  vi.unstubAllGlobals();
});

async function render(locale: keyof typeof books = 'ca') {
  const i18n = createInstance();
  await i18n.init({ lng: locale, fallbackLng: false, resources: { [locale]: { translation: books[locale] } } });
  const onImport = vi.fn<() => Promise<void>>().mockResolvedValue(undefined);
  await act(async () => { root.render(<I18nextProvider i18n={i18n}><NotebookRecommendations notebookId="fixture" onImport={onImport} /></I18nextProvider>); await Promise.resolve(); });
  return onImport;
}

async function clickSearch() {
  const button = container.querySelector('button');
  if (!button) throw new Error('Missing related-paper search button');
  await act(async () => { button.click(); await Promise.resolve(); });
}

it.each(['ca', 'en', 'es', 'fr'] as const)('uses the notebook namespace in %s without fetching on render', async (locale) => {
  await render(locale);
  const labels = books[locale].notebooks;
  expect(container.querySelector('summary')?.textContent).toBe(labels.recommendations_title);
  expect(container.querySelector('p')?.textContent).toBe(labels.recommendations_scope);
  expect(container.querySelector('button')?.textContent).toBe(labels.recommendations_find);
  expect(container.textContent).not.toContain('notebooks.recommendations');
  expect(recommendNotebookWorks).not.toHaveBeenCalled();
});

it('localizes a typed rate limit and only retries when requested', async () => {
  vi.mocked(recommendNotebookWorks)
    .mockRejectedValueOnce(new GnosiApiError(new Response(null, { status: 429, headers: { 'Retry-After': '12' } }), {
      detail: { code: 'notebook_recommendations_rate_limited', retry_after_seconds: 12 },
    }))
    .mockResolvedValueOnce(empty);
  const onImport = await render();
  await clickSearch();
  expect(container.querySelector('[role="alert"]')?.textContent).toContain('Espera 12 segons');
  expect(container.querySelector('button')?.textContent).toBe(ca.notebooks.recommendations_retry);
  expect(container.textContent).not.toContain(ca.notebooks.recommendations_empty);
  expect(recommendNotebookWorks).toHaveBeenCalledTimes(1);
  expect(importLiteratureWorks).not.toHaveBeenCalled();
  expect(onImport).not.toHaveBeenCalled();
  await clickSearch();
  expect(recommendNotebookWorks).toHaveBeenCalledTimes(2);
  expect(container.querySelector('[role="alert"]')).toBeNull();
  expect(container.querySelector('[role="status"]')?.textContent).toBe(ca.notebooks.recommendations_empty);
});

it.each([
  [502, 'The repository rate limit was reached.', ca.notebooks.recommendations_rate_limited],
  [502, 'The provider could not be contacted.', ca.notebooks.recommendations_unavailable],
])('distinguishes upstream failure from an empty result (%s, %s)', async (status, detail, message) => {
  vi.mocked(recommendNotebookWorks).mockRejectedValueOnce(new GnosiApiError(new Response(null, { status }), { detail }));
  await render();
  await clickSearch();
  expect(container.querySelector('[role="alert"]')?.textContent).toBe(message);
  expect(container.textContent).not.toContain(detail);
  expect(container.textContent).not.toContain(ca.notebooks.recommendations_empty);
});
