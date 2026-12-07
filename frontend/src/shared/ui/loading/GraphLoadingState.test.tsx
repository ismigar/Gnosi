import { act, type ReactElement } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';

import { PageLoadingState, ProgressBar } from './ActivityIndicator';
import { GraphLoadingState } from './GraphLoadingState';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string) => fallback || key,
    }),
}));

let mountedRoot: Root | null = null;
let mountedContainer: HTMLDivElement | null = null;

const render = (element: ReactElement): HTMLDivElement => {
    mountedContainer = document.createElement('div');
    document.body.appendChild(mountedContainer);
    mountedRoot = createRoot(mountedContainer);
    act(() => {
        mountedRoot?.render(element);
    });
    return mountedContainer;
};

beforeAll(() => {
    const reactTestGlobal = globalThis as typeof globalThis & {
        IS_REACT_ACT_ENVIRONMENT: boolean;
    };
    reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

afterEach(() => {
    if (mountedRoot) {
        act(() => {
            mountedRoot?.unmount();
        });
    }
    mountedContainer?.remove();
    mountedRoot = null;
    mountedContainer = null;
});

describe('GraphLoadingState', () => {
    it('uses a rotating ring with text when progress is unknown', () => {
        const container = render(<GraphLoadingState />);
        expect(container.querySelector('[role="progressbar"]')).toBeNull();
        expect(container.querySelector('[role="status"]')?.textContent).toBe('Loading…');
        expect(container.querySelector('.gnosi-busy-spinner')?.getAttribute('aria-hidden')).toBe('true');
    });

    it('centers graph and boot loading using the same surface with an optional viewport height', () => {
        const container = render(<>
            <GraphLoadingState />
            <PageLoadingState viewport>Opening Gnosi</PageLoadingState>
        </>);
        const surfaces = container.querySelectorAll('.gnosi-loading-surface');
        expect(surfaces).toHaveLength(2);
        expect(surfaces[1]?.classList.contains('gnosi-loading-surface--viewport')).toBe(true);
    });

    it('does not expose a bar for an unavailable measurement', () => {
        const container = render(<ProgressBar value={Number.NaN} label="Importing" />);
        expect(container.querySelector('[role="progressbar"]')).toBeNull();
        expect(container.querySelector('[role="status"]')?.textContent).toBe('Importing…');
    });

    it('shows measured progress when an actual percentage exists', () => {
        const container = render(<ProgressBar value={70} label="Import progress" />);
        const progressbar = container.querySelector('[role="progressbar"]');
        const progressFill = progressbar?.firstElementChild;
        if (!(progressFill instanceof HTMLElement)) {
            throw new Error('Expected progress fill element');
        }

        expect(progressbar?.getAttribute('aria-valuenow')).toBe('70');
        expect(progressFill.style.width).toBe('70%');
    });
});
