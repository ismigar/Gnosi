import { Navigation } from 'lucide-react';
import { CalendarReminderFields } from '../../../../shared/ui/settings/CalendarReminderFields';
import type { EventFormController } from './useEventForm';
export function EventDetails({controller}: {controller: EventFormController}) {
 const {reminderMinutes, setReminderMinutes, travelTime, setTravelTime, t, inputClass, labelClass, TRAVEL_TIME_OPTIONS} = controller;
 return <>
                <CalendarReminderFields
                    label={t('calendar.reminders_label', 'Reminders')}
                    disabled={controller.isViewMode}
                    value={reminderMinutes ?? []}
                    emptyLabel={controller.eventData?.metadata._provider === 'google' && reminderMinutes === undefined
                        ? t('calendar.use_provider_reminders', 'Uses calendar reminders') : undefined}
                    onChange={setReminderMinutes}
                />

                {/* Travel time */}
                <div>
                    <label className={labelClass}>
                        <Navigation size={10} />
                        {t('calendar.travel_time', "Travel time")}
                    </label>
                    <select disabled={controller.isViewMode} value={travelTime} onChange={(e) => { setTravelTime(e.target.value); }} className={inputClass}>
                        {TRAVEL_TIME_OPTIONS.map(opt => (
                            <option key={opt.value} value={opt.value}>{opt.label}</option>
                        ))}
                    </select>
                </div>

</>;
}
