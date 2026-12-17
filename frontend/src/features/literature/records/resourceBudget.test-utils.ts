import type { ReactElement } from 'react';
import { vi } from 'vitest';
import { render } from './resourceProcessing.test-utils';

vi.mock('../../../shared/i18n/useLocaleSettings', () => ({ useLocaleSettings: () => ({ numberLocale: 'en-US' }) }));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));


vi.mock('../../../shared/notifications/toast', () => ({
    toast: { error: vi.fn(), success: vi.fn() },
}));


vi.mock('../../../shared/api/reading-queue', () => ({
    fetchReadingQueue: () => Promise.resolve({ concurrency: 1, limit_usd: null, spent_usd: 0, paused: false, items: [] }),
}));

vi.mock('../../../shared/api/resource-processing', () => ({
    estimateResourceProcessing: vi.fn(),
    extendResourceProcessingBudget: vi.fn(),
    findResumableResourceProcessing: vi.fn(),
    fetchResourceProcessingStatus: vi.fn(),
    publishSavedResourceProcessing: vi.fn(),
    startResourceProcessing: vi.fn(),
}));


vi.mock('react-i18next', () => {
    const t = (
        key: string,
        fallbackOrOptions?: string | Readonly<Record<string, unknown>>,
    ): string => {
        const fallback = typeof fallbackOrOptions === 'string'
            ? fallbackOrOptions
            : typeof fallbackOrOptions?.defaultValue === 'string'
                ? fallbackOrOptions.defaultValue
                : key;
        return Object.entries(typeof fallbackOrOptions === 'object' ? fallbackOrOptions : {})
            .reduce((text, [name, value]) => (
                typeof value === 'number' || typeof value === 'string'
                    ? text.replace(`{{${name}}}`, String(value)) : text
            ), fallback);
    };
    return { useTranslation: () => ({ t }) };
});

export async function renderDialog(element: ReactElement): Promise<HTMLElement> {
    await render(element);
    const dialog = document.body.querySelector<HTMLElement>('[role="dialog"]');
    if (!dialog) throw new Error('Missing resource processing dialog');
    return dialog;
}


export function buttonWithText(dialog: HTMLElement, label: string): HTMLButtonElement {
    const button = [...dialog.querySelectorAll('button')]
        .find((candidate) => candidate.textContent.includes(label));
    if (!button) throw new Error(`Missing button: ${label}`);
    return button;
}
