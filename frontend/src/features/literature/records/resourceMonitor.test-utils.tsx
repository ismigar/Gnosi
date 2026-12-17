/* eslint-disable react-refresh/only-export-components */
import React, { act } from 'react';
import { beforeEach, vi } from 'vitest';
import { defineStorageKey, listStorageKeyNames, removeStorage, stringStorageCodec } from '../../../shared/platform/browser-storage';
import { fetchReadingQueue } from '../../../shared/api/reading-queue';
import { findResumableResourceProcessing } from '../../../shared/api/resource-processing';
import { ProcessResourceModal } from './ProcessResourceModal';
import { container } from './resourceProcessing.test-utils';

vi.mock('../../../shared/i18n/useLocaleSettings', () => ({ useLocaleSettings: () => ({ numberLocale: 'en-US' }) }));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));


vi.mock('../../../shared/notifications/toast', () => ({
    toast: Object.assign(vi.fn(), { error: vi.fn(), success: vi.fn() }),
}));


vi.mock('../../../shared/api/reading-queue', () => ({ fetchReadingQueue: vi.fn(), changeReadingQueue: vi.fn() }));

vi.mock('../../../shared/api/resource-processing', () => ({
    estimateResourceProcessing: vi.fn(),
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

beforeEach(() => {
    for (const name of listStorageKeyNames('local', 'gnosi-resource-processing-dismissed:')) {
        removeStorage(defineStorageKey(name, stringStorageCodec));
    }
    vi.mocked(fetchReadingQueue).mockResolvedValue({ concurrency: 1, limit_usd: null, spent_usd: 0, paused: false, items: [] });
    vi.mocked(findResumableResourceProcessing).mockResolvedValue(null);
});

import { ResourceProcessingMonitor } from './process-resource/ResourceProcessingMonitor';

export function ProcessingScreen({ visible = true }: { readonly visible?: boolean }) {
    const [open, setOpen] = React.useState(true);
    return <>
        <button type="button">Keep working</button>
        {visible && open && <ProcessResourceModal isOpen noteId="note-1" sourceTableId="resources"
            title="A long book" onClose={() => { setOpen(false); }} />}
        <ResourceProcessingMonitor />
    </>;
}

export function closeDialog(): void {
    const close = document.body.querySelector<HTMLButtonElement>('[role="dialog"] button[aria-label="Close"]');
    if (!close) throw new Error('Missing resource processing close button');
    act(() => { close.click(); });
}

export function expandMonitor(): void {
    if (container.querySelector('.resource-processing-popover')) return;
    const donut = container.querySelector<HTMLButtonElement>('.resource-processing-donut');
    if (!donut) throw new Error('Missing resource processing donut trigger');
    act(() => { donut.click(); });
}
