import { act, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { expect, it, vi } from 'vitest';
import { updateIntegration } from '../../../shared/api/integrations';
import { DefaultCalendarReminders } from './DefaultCalendarReminders';
import type { SettingsIntegrations } from './types';

vi.mock('react-i18next', () => ({ useTranslation: () => ({
    t: (_key: string, fallback: string) => fallback,
    i18n: { resolvedLanguage: 'en' },
}) }));
vi.mock('../../../shared/api/integrations', () => ({ updateIntegration: vi.fn() }));

it('changes only the new-appointment defaults and can persist an intentionally empty list', async () => {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
    const client = new QueryClient();
    const calendarQuery = ['calendar', 'vault', 'local-sources', 'test'];
    client.setQueryData(calendarQuery, {});
    const container = document.createElement('div');
    document.body.append(container);
    const root = createRoot(container);
    function Settings() {
        const [integrations, setIntegrations] = useState<SettingsIntegrations>({ default_calendar: 'Main' });
        return <><output>{integrations.default_calendar}</output>
            <DefaultCalendarReminders integrations={integrations} setIntegrations={setIntegrations} /></>;
    }
    const currentOffsets = () => [...container.querySelectorAll('select')].map(select => select.value);
    try {
        act(() => { root.render(<QueryClientProvider client={client}><Settings /></QueryClientProvider>); });
        expect(currentOffsets()).toEqual(['120', '10']);
        for (const remaining of [['10'], []]) {
            const remove = container.querySelector<HTMLButtonElement>('button[aria-label="Remove reminder"]');
            expect(remove).not.toBeNull();
            await act(async () => { remove?.click(); await Promise.resolve(); });
            expect(currentOffsets()).toEqual(remaining);
            expect(updateIntegration).toHaveBeenLastCalledWith('default_calendar_reminders', { minutes: remaining.map(Number) });
        }
        expect(container.querySelector('output')?.textContent).toBe('Main');
        expect(client.getQueryState(calendarQuery)?.isInvalidated).toBe(true);
    } finally {
        act(() => { root.unmount(); });
        container.remove();
        client.clear();
        vi.unstubAllGlobals();
    }
});
