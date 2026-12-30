// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it } from 'vitest';
import { createInstance } from 'i18next';
import { I18nextProvider } from 'react-i18next';
import ca from '../../../../shared/i18n/locales/ca/translation.json';
import en from '../../../../shared/i18n/locales/en/translation.json';
import es from '../../../../shared/i18n/locales/es/translation.json';
import fr from '../../../../shared/i18n/locales/fr/translation.json';
import type { ResourceProcessingJob } from '../../../../shared/api/resource-processing';
import { ProcessResourceResult } from './ProcessResourceResult';

const catalogs = { ca, en, es, fr };

describe('ProcessResourceResult', () => {
    let container: HTMLDivElement | null = null;
    let root: Root | null = null;

    let i18n: ReturnType<typeof createInstance>;

    beforeEach(async () => {
        i18n = createInstance();
        await i18n.init({
            lng: 'en', fallbackLng: false,
            resources: Object.fromEntries(Object.entries(catalogs).map(([lang, translation]) => [lang, { translation }])),
        });
    });

    afterEach(() => {
        if (root) {
            act(() => { root?.unmount(); });
            root = null;
        }
        container?.remove();
        container = null;
    });

    const renderResult = (job: ResourceProcessingJob | null, historical = false) => {
        (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
        container = document.createElement('div');
        document.body.appendChild(container);
        root = createRoot(container);
        act(() => {
            root?.render(
                <I18nextProvider i18n={i18n}>
                    <ProcessResourceResult historical={historical} job={job} />
                </I18nextProvider>,
            );
        });
        return container;
    };

    it.each(['ca', 'en', 'es', 'fr'] as const)('renders the stored replacement warning in %s and keeps other diagnostics', async lang => {
        await i18n.changeLanguage(lang);
        const warning = 'Replacement incomplete. Existing notes were retained for review.';
        const el = renderResult({
            job_id: 'replacement', phase: 'done', running: false, progress: 100,
            warnings: [warning, 'Source 17 · check manually', warning],
        });
        expect(el.textContent).toContain(catalogs[lang].llm_wiki.replacement_incomplete);
        expect(el.textContent).not.toContain(warning);
        expect(el.textContent).toContain('Source 17 · check manually');
        expect(el.querySelectorAll('ol li')).toHaveLength(2);
    });

    it('renders compact summary metrics and collapses long created-note lists in a native details disclosure', () => {
        const created = Array.from({ length: 12 }, (_, index) => `Note title ${String(index + 1)}`);
        const el = renderResult({
            created,
            job_id: 'job-long',
            omitted_notes: 0,
            pending_notes: 12,
            phase: 'done',
            progress: 100,
            published_with_warnings: true,
            running: false,
            updated: ['Updated note A'],
            warnings: ['Obs 1'],
        });

        const metrics = Array.from(el.querySelectorAll('dl > div')).map(node => ({
            label: node.querySelector('dt')?.textContent,
            value: node.querySelector('dd')?.textContent,
        }));
        expect(metrics).toEqual([
            { label: 'Created', value: '12' },
            { label: 'Enriched', value: '1' },
            { label: 'Notes pending verification', value: '12' },
            { label: 'Notes not published', value: '0' },
        ]);

        const detailsList = Array.from(el.querySelectorAll('details'));
        expect(detailsList).toHaveLength(1);
        const createdDetails = detailsList[0];
        expect(createdDetails?.open).toBe(false);
        expect(createdDetails?.querySelector('summary')?.textContent).toContain('Created');
        expect(createdDetails?.querySelector('summary')?.textContent).toContain('12');

        const createdItems = Array.from(createdDetails?.querySelectorAll('ol > li') ?? []);
        expect(createdItems).toHaveLength(12);
        expect(createdItems[0]?.textContent).toContain('Note title 1');
        expect(createdItems[11]?.textContent).toContain('Note title 12');

        // Short lists (<= 5) stay expanded without extra disclosure nesting
        expect(el.textContent).toContain('Updated note A');
        expect(el.textContent).toContain('Obs 1');
        expect(el.textContent).not.toContain('Note title 1, Note title 2');
    });

    it('wraps historical results in a disclosure and omits the resume hint', () => {
        const el = renderResult({
            created: ['Single note'],
            job_id: 'job-hist',
            omitted_notes: 0,
            pending_notes: 1,
            phase: 'done',
            progress: 100,
            published_with_warnings: true,
            running: false,
            updated: [],
            warnings: [],
        }, true);

        const outer = el.querySelector('details');
        expect(outer).not.toBeNull();
        expect(outer?.querySelector('summary')?.textContent).toContain('Previous publication and warnings at that time');
        expect(el.textContent).not.toContain('Resume the remaining verification');
    });
});
