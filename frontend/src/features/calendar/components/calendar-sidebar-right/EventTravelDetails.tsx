import { useId } from 'react';
import { Navigation } from 'lucide-react';
import type { EventFormController } from './useEventForm';

export function EventTravelDetails({controller}: {controller: EventFormController}) {
    const firstId = useId();
    const {travelTime, setTravelTime, travelTimeAfter, setTravelTimeAfter, calendars, calendarId,
        eventData, t, inputClass, labelClass, TRAVEL_TIME_OPTIONS, isViewMode, recurrence, allDay} = controller;
    const provider = eventData?.metadata._provider || calendars.find(calendar => calendar.id === calendarId)?.provider;
    if ((provider && provider !== 'google' && provider !== 'vault') || eventData?.metadata._event_type === 'birthday') return null;
    return <div className="grid grid-cols-2 gap-2">
        {[
            {id: firstId, label: t('calendar.travel_time_before', 'Travel before'), value: travelTime, setValue: setTravelTime},
            {id: firstId + '-after', label: t('calendar.travel_time_after', 'Travel after'), value: travelTimeAfter, setValue: setTravelTimeAfter},
        ].map(({id, label, value, setValue}) => <div key={id}>
            <label htmlFor={id} className={labelClass}><Navigation size={10} />{label}</label>
            <select id={id} disabled={isViewMode} value={value} onChange={(e) => { setValue(e.target.value); }} className={inputClass}>
                {TRAVEL_TIME_OPTIONS.map(opt => <option key={opt.value} value={opt.value}>{opt.label}</option>)}
            </select>
        </div>)}
        {provider === 'google' && (allDay || recurrence) && (travelTime || travelTimeAfter) &&
            <p className="col-span-2 text-xs text-[var(--text-secondary)]">
                {t('calendar.travel_blocks_timed_only', 'Google travel blocks are only available for non-repeating appointments with a start and end time.')}
            </p>}
    </div>;
}
