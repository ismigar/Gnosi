import { EventTravelDetails } from './EventTravelDetails';
import { CalendarReminderFields } from '../../../../shared/ui/settings/CalendarReminderFields';
import type { EventFormController } from './useEventForm';
export function EventDetails({controller}: {controller: EventFormController}) {
 const {reminderMinutes, setReminderMinutes, t} = controller;
 return <>
                <CalendarReminderFields
                    label={t('calendar.reminders_label', 'Reminders')}
                    disabled={controller.isViewMode}
                    value={reminderMinutes ?? []}
                    emptyLabel={controller.eventData?.metadata._provider === 'google' && reminderMinutes === undefined
                        ? t('calendar.use_provider_reminders', 'Uses calendar reminders') : undefined}
                    onChange={setReminderMinutes}
                />

                <EventTravelDetails controller={controller} />
</>;
}
