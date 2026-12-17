// @vitest-environment jsdom
import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, describe, expect, it, vi } from 'vitest';
import type { ResourceProcessingJob } from '../../../../shared/api/resource-processing';
import { ProcessResourceResult } from './ProcessResourceResult';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (_key: string, options?: string | { readonly defaultValue?: string }) => (
            typeof options === 'string' ? options : options?.defaultValue ?? _key
        ),
    }),
}));

describe('ProcessResourceResult', () => {
    let container: HTMLDivElement | null = null;
    let root: Root | null = null;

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
            root?.render(<ProcessResourceResult historical={historical} job={job} />);
        });
        return container;
    };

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
