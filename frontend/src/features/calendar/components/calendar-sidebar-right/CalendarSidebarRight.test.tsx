import { act, type ReactNode } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';
import { CalendarSidebarRight } from '../CalendarSidebarRight';
import { EventForm } from './EventForm';
import { createVaultPage, patchVaultPage, deleteVaultPage } from '../../../../shared/api/vaults';
import { createCalendarEvent, updateCalendarEvent, deleteCalendarEvent, geocodeCalendarLocation, searchCalendarAttendees } from '../../../../shared/api/calendar';
import { fetchBookingAvailability, fetchBookingLinks } from '../../../../shared/api/booking';
import { toast } from '../../../../shared/notifications/toast';
import { CALENDARS, LOCAL_EVENT, mutation } from './calendarTestFixtures';
import type { EventFormProps } from './calendarTypes';

vi.mock('react-i18next', () => {
    const t = (key: string, fallback?: unknown) => typeof fallback === 'string' ? fallback : key;
    return {useTranslation: () => ({t, i18n: { language: 'en' }})};
});
vi.mock('../../../../shared/notifications/toast', () => ({toast: {error: vi.fn(), success: vi.fn()}}));
vi.mock('../../../../shared/api/vaults', () => ({createVaultPage: vi.fn(), patchVaultPage: vi.fn(), deleteVaultPage: vi.fn()}));
vi.mock('../../../../shared/api/calendar', () => ({createCalendarEvent: vi.fn(), updateCalendarEvent: vi.fn(), deleteCalendarEvent: vi.fn(), fetchCalendarFreeBusy: vi.fn(), geocodeCalendarLocation: vi.fn(), searchCalendarAttendees: vi.fn()}));
vi.mock('../../../../shared/api/booking', () => ({fetchBookingAvailability: vi.fn(), fetchBookingLinks: vi.fn()}));
let container: HTMLDivElement;
let root: Root;
beforeAll(() => { (globalThis as typeof globalThis & {IS_REACT_ACT_ENVIRONMENT?: boolean}).IS_REACT_ACT_ENVIRONMENT = true; });
beforeEach(() => {
    vi.useFakeTimers();
    container = document.createElement('div'); document.body.append(container); root = createRoot(container);
    vi.mocked(createVaultPage).mockResolvedValue(mutation());
    vi.mocked(patchVaultPage).mockResolvedValue(mutation());
    vi.mocked(createCalendarEvent).mockResolvedValue({id: 'created-external'});
    vi.mocked(updateCalendarEvent).mockResolvedValue({status: 'success'});
    vi.mocked(deleteCalendarEvent).mockResolvedValue({status: 'success'});
    vi.mocked(fetchBookingLinks).mockResolvedValue([]);
});
afterEach(async () => { await act(async () => { root.unmount(); await Promise.resolve(); }); container.remove(); vi.clearAllMocks(); vi.useRealTimers(); });
async function render(node: ReactNode) { await act(async () => { root.render(node); await Promise.resolve(); }); await tick(160); }
async function tick(ms: number) { await act(async () => { await vi.advanceTimersByTimeAsync(ms); }); }
function element<T extends Element>(selector: string, kind: {new(): T}): T {
    const found = container.querySelector(selector); if (!(found instanceof kind)) throw new Error('Missing ' + selector); return found;
}
async function change(selector: string, value: string) {
    const input = element(selector, HTMLInputElement);
    await act(async () => {
        Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, value);
        input.dispatchEvent(new Event('input', {bubbles: true})); await Promise.resolve();
    });
}
async function select(index: number, value: string) {
    const select = container.querySelectorAll('select')[index]; if (!select) throw new Error('Missing select');
    await act(async () => { select.value = value; select.dispatchEvent(new Event('change', {bubbles: true})); await Promise.resolve(); });
}
async function click(label: string, scope: ParentNode = container) {
    const button = [...scope.querySelectorAll('button')].reverse().find(b => b.textContent.trim() === label || b.getAttribute('aria-label') === label || b.firstElementChild?.textContent.trim() === label);
    if (!button) throw new Error('Missing button: ' + label);
    await act(async () => { button.click(); await vi.dynamicImportSettled(); });
}
function form(props: Partial<EventFormProps> = {}) {
    return <EventForm mode="create" eventData={null} initialDate="2026-09-02" calendars={CALENDARS} {...props} />;
}

describe('calendar sidebar behavior', () => {
    it('opens the deferred event form without saving and returns to shortcuts on close', async () => {
        const onClosePanel = vi.fn();
        await render(<CalendarSidebarRight searchQuery="" onSearchChange={vi.fn()} calendars={CALENDARS}
            eventPanel={{mode: 'edit', data: LOCAL_EVENT, date: '2026-09-02'}} onClosePanel={onClosePanel} />);
        await act(async () => { await vi.dynamicImportSettled(); });
        expect(element('input[required][type=text]', HTMLInputElement).value).toBe('Local appointment');
        await tick(600);
        expect(createVaultPage).not.toHaveBeenCalled();
        expect(patchVaultPage).not.toHaveBeenCalled();
        await click('Close panel');
        expect(onClosePanel).toHaveBeenCalledOnce();
        await render(<CalendarSidebarRight searchQuery="" onSearchChange={vi.fn()} calendars={CALENDARS} />);
        expect(container.textContent).toContain('Useful shortcuts');
        expect(container.querySelector('input[required]')).toBeNull();
    });
    it('does not create empty drafts; autosaves once then patches and flushes on close', async () => {
        const onClose = vi.fn();
        await render(form({onClose}));
        await tick(600);
        expect(createVaultPage).not.toHaveBeenCalled();
        await change('input[required][type=text]', 'New local');
        await tick(460);
        expect(createVaultPage).toHaveBeenCalledOnce();
        expect(createVaultPage).toHaveBeenCalledWith(expect.objectContaining<Record<string, unknown>>({title: 'New local', metadata: expect.objectContaining<Record<string, unknown>>({source: 'Gnosi', table_id: 'table-calendar'})}));
        await change('input[required][type=text]', 'Changed locally');
        await click('Close panel');
        expect(patchVaultPage).toHaveBeenCalledWith('local-event', expect.objectContaining<Record<string, unknown>>({title: 'Changed locally'}));
        expect(onClose).toHaveBeenCalledOnce();
    });
    it.each(['google', 'caldav'])('creates and updates %s through the shared provider-neutral adapter', async (provider) => {
        await render(form({defaultCalendarId: provider}));
        await change('input[required][type=text]', 'External meeting'); await tick(460);
        expect(createCalendarEvent).toHaveBeenCalledWith(expect.objectContaining<Record<string, unknown>>({email: provider + '@example.test', calendarId: 'primary', event: expect.objectContaining<Record<string, unknown>>({summary: 'External meeting', end: {date: '2026-09-03'}})}));
        expect(createVaultPage).not.toHaveBeenCalled();
        await change('input[required][type=text]', 'Updated external'); await tick(460);
        expect(updateCalendarEvent).toHaveBeenCalledWith(expect.objectContaining<Record<string, unknown>>({eventId: 'created-external', email: provider + '@example.test', event: expect.objectContaining<Record<string, unknown>>({provider})}));
        expect(createCalendarEvent).toHaveBeenCalledOnce();
        await click('Delete');
        const confirmation = document.querySelector('[role="dialog"][aria-describedby]');
        if (!confirmation) throw new Error('Missing delete confirmation dialog');
        await click('Delete', confirmation);
        expect(deleteCalendarEvent).toHaveBeenCalledWith(expect.objectContaining<Record<string, unknown>>({
            eventId: 'created-external', email: provider + '@example.test', calendarId: 'primary', provider,
        }));
    });
    it('applies two configurable defaults to new appointments and saves several edits to one event', async () => {
        await render(form({ defaultCalendarId: 'google', defaultReminders: [120, 10] }));
        const reminderGroup = () => element('fieldset[aria-label="Reminders"]', HTMLFieldSetElement);
        const offsets = () => [...reminderGroup().querySelectorAll('select')].map(input => input.value);
        expect(offsets()).toEqual(['120', '10']);
        await change('input[required][type=text]', 'Meeting with reminders');
        await tick(460);
        expect(createCalendarEvent).toHaveBeenCalledTimes(1);
        expect(vi.mocked(createCalendarEvent).mock.calls[0]?.[0].event.reminders).toEqual({
            useDefault: false, overrides: [{ method: 'popup', minutes: 120 }, { method: 'popup', minutes: 10 }],
        });
        await click('Add reminder', reminderGroup());
        await tick(460);
        expect(offsets()).toEqual(['120', '30', '10']);
        expect(vi.mocked(updateCalendarEvent).mock.lastCall?.[0].event.reminders).toEqual({
            useDefault: false,
            overrides: [{ method: 'popup', minutes: 120 }, { method: 'popup', minutes: 30 }, { method: 'popup', minutes: 10 }],
        });
        await click('Remove reminder', reminderGroup());
        await tick(460);
        expect(offsets()).toEqual(['120', '30']);
        expect(createCalendarEvent).toHaveBeenCalledTimes(1);
    });
    it('leaves provider reminders alone when an existing appointment title changes', async () => {
        await render(form({ mode: 'edit', eventData: { ...LOCAL_EVENT, isExternal: true, metadata: {
            ...LOCAL_EVENT.metadata, _provider: 'google', _account: 'google@example.test', _calendar_id: 'primary',
            reminder_minutes: [45],
        } } }));
        await change('input[required][type=text]', 'Title only');
        await tick(460);
        const request = vi.mocked(updateCalendarEvent).mock.lastCall?.[0];
        expect(request).toBeDefined();
        expect(request?.event).not.toHaveProperty('reminders');
    });
    it('saves travel before and after independently, without changing the Google appointment dates', async () => {
        await render(form({defaultCalendarId: 'google'}));
        async function travelSelect(label: string, value?: string) {
            const id = [...container.querySelectorAll('label')].find(item => item.textContent === label)?.htmlFor;
            const input = [...container.querySelectorAll('select')].find(item => item.id === id);
            if (!input) throw new Error('Missing travel select: ' + label);
            if (value !== undefined) await act(async () => {
                input.value = value;
                input.dispatchEvent(new Event('change', {bubbles: true}));
                await Promise.resolve();
            });
            return input.value;
        }
        await travelSelect('Travel before', '30');
        await travelSelect('Travel after', '45');
        await change('input[required][type=text]', 'Travel test');
        await tick(460);
        expect(createCalendarEvent).toHaveBeenCalledOnce();
        expect(vi.mocked(createCalendarEvent).mock.calls[0]?.[0].event).toMatchObject({
            start: {date: '2026-09-02'}, end: {date: '2026-09-03'},
            gnosi_travel_blocks: true,
            extendedProperties: {private: {gnosiTravelBeforeMinutes: '30', gnosiTravelAfterMinutes: '45'}},
        });

        await travelSelect('Travel after', '');
        await tick(460);
        expect(vi.mocked(updateCalendarEvent).mock.calls[0]?.[0].event).toMatchObject({
            start: '2026-09-02', end: '2026-09-03',
            extendedProperties: {private: {gnosiTravelBeforeMinutes: '30', gnosiTravelAfterMinutes: null}},
        });
        expect(createCalendarEvent).toHaveBeenCalledOnce();
    });
    it('initializes editing without saving and preserves recurrence controls', async () => {
        await render(form({mode: 'edit', eventData: {...LOCAL_EVENT, metadata: {...LOCAL_EVENT.metadata, rrule: 'FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4'}}}));
        await tick(600); expect(patchVaultPage).not.toHaveBeenCalled();
        expect([...container.querySelectorAll('select')].find(input => [...input.options].some(option => option.value === 'WEEKLY'))?.value).toBe('WEEKLY');
        expect(element('input[type=number]', HTMLInputElement).value).toBe('4');
        await change('input[required][type=text]', 'Recurrent edited'); await tick(460);
        expect(patchVaultPage).toHaveBeenCalledWith('local-event', expect.objectContaining<Record<string, unknown>>({metadata: expect.objectContaining<Record<string, unknown>>({rrule: 'FREQ=WEEKLY;BYDAY=MO,WE;COUNT=4'})}));
    });
    it('edits CalDAV with exclusive end preserved and no vault request', async () => {
        await render(form({mode: 'edit', eventData: {...LOCAL_EVENT, id: 'caldav-existing', metadata: {...LOCAL_EVENT.metadata, end_date: '2026-09-04', _end_exclusive: true, _provider: 'caldav', _account: 'caldav@example.test', _calendar_id: 'work', rrule: ['RRULE:FREQ=DAILY']}}}));
        expect(element('input[type=date][min]', HTMLInputElement).value).toBe('2026-09-03');
        await change('input[required][type=text]', 'CalDAV edit'); await tick(460);
        expect(updateCalendarEvent).toHaveBeenCalledWith(expect.objectContaining<Record<string, unknown>>({email: 'caldav@example.test', calendarId: 'work', event: expect.objectContaining<Record<string, unknown>>({provider: 'caldav', end: '2026-09-04'})}));
        expect(patchVaultPage).not.toHaveBeenCalled();
    });
    it('surfaces a failed silent save without a retry loop', async () => {
        vi.mocked(createVaultPage).mockRejectedValueOnce(new Error('offline'));
        await render(form()); await change('input[required][type=text]', 'Offline appointment'); await tick(460);
        expect(container.textContent).toContain('Error desant');
        await tick(2000); expect(createVaultPage).toHaveBeenCalledOnce();
    });
    it('keeps read-only RSVP and does not autosave view edits', async () => {
        const onRsvp = vi.fn();
        await render(form({mode: 'view', onRsvp, eventData: {...LOCAL_EVENT, metadata: {...LOCAL_EVENT.metadata, readonly: true, _account: 'caldav@example.test', attendees: [{email: 'self@example.test', name: 'Me', self: true, rsvp: 'tentative'}]}}}));
        await click('✓ Accept'); expect(onRsvp).toHaveBeenCalledWith('accepted');
        await change('input[required][type=text]', 'Unsaved display'); await tick(600);
        expect(updateCalendarEvent).not.toHaveBeenCalled(); expect(patchVaultPage).not.toHaveBeenCalled();
    });
    it('keeps recurrence instance deletion as an EXDATE patch', async () => {
        await render(form({mode: 'edit', eventData: {...LOCAL_EVENT, metadata: {...LOCAL_EVENT.metadata, rrule: 'FREQ=DAILY'}}}));
        await click('Delete');
        const confirmation = document.querySelector('[role="dialog"][aria-describedby]');
        if (!confirmation) throw new Error('Missing delete confirmation dialog');
        await click('Delete', confirmation);
        const recurrence = document.querySelector('[role="dialog"][aria-label="Delete recurring event"]');
        if (!recurrence) throw new Error('Missing recurring event deletion dialog');
        expect(recurrence.textContent).toContain('This is a recurring event.');
        await click('Only this instance', recurrence);
        expect(patchVaultPage).toHaveBeenCalledWith('local-event', {metadata: {exdates: ['2026-09-02']}});
        expect(deleteVaultPage).not.toHaveBeenCalled();
    });
    it('changes calendars without leaving duplicate local drafts', async () => {
        await render(form()); await change('input[required][type=text]', 'Move draft'); await tick(460);
        await select(0, 'caldav'); await tick(460);
        expect(createCalendarEvent).toHaveBeenCalledOnce(); expect(deleteVaultPage).toHaveBeenCalledWith('local-event');
    });
    it('supports attendee suggestions and location keyboard selection', async () => {
        vi.mocked(searchCalendarAttendees).mockResolvedValue([{email: 'guest@example.test', name: 'Guest'}]);
        vi.mocked(geocodeCalendarLocation).mockResolvedValue([{label: 'Library', lat: 41, lon: 2}]);
        await render(form());
        await change('input[placeholder="Add by email or name..."]', 'gu'); await tick(310); await click('Guestguest@example.test');
        expect(container.textContent).toContain('Guest');
        await change('input[autocomplete=off]', 'Lib'); await tick(360);
        const input = element('input[autocomplete=off]', HTMLInputElement);
        await act(async () => { input.dispatchEvent(new KeyboardEvent('keydown', {key: 'ArrowDown', bubbles: true})); await Promise.resolve(); });
        await act(async () => { input.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true})); await Promise.resolve(); });
        expect(input.value).toBe('Library');
        expect(container.querySelector('a[href*="openstreetmap.org"]')).not.toBeNull();
    });
    it('shows search results, switches to availability and excludes busy slots', async () => {
        vi.mocked(fetchBookingAvailability).mockResolvedValue({timezone: 'UTC', date: '2026-09-02', slots: [{start: '2026-09-02T10:00:00Z', end: '2026-09-02T10:30:00Z'}]});
        const onEventEdit = vi.fn();
        await render(<CalendarSidebarRight searchQuery="Local" onSearchChange={vi.fn()} onEventEdit={onEventEdit} allNotes={[LOCAL_EVENT]} calendars={CALENDARS} />);
        await click('Local appointment2026-09-02'); expect(onEventEdit).toHaveBeenCalledWith('local-event');
        await click('Availability'); await change('input[type=date]', '2026-09-02'); await click('Check availability');
        expect(fetchBookingAvailability).toHaveBeenCalledWith('2026-09-02', expect.objectContaining<Record<string, unknown>>({calendars: expect.arrayContaining([
            {provider: 'vault', account: '', calendar_id: 'gnosi'},
            {provider: 'google', account: 'google@example.test', calendar_id: 'primary'},
            {provider: 'caldav', account: 'caldav@example.test', calendar_id: 'primary'},
        ])}));
        expect(container.textContent).toContain('10:00');
        expect(container.textContent).not.toContain('09:30');
        expect(toast.error).not.toHaveBeenCalled();
    });
});
