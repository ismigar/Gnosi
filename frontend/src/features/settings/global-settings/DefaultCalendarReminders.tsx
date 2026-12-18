import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { updateIntegration } from '../../../shared/api/integrations';
import { defaultAppointmentReminders } from '../../../shared/dates/calendarReminders';
import { toast } from '../../../shared/notifications/toast';
import { CalendarReminderFields } from '../../../shared/ui/settings/CalendarReminderFields';
import type { SettingsController } from './useGlobalSettingsController';

export function DefaultCalendarReminders({ integrations, setIntegrations }: Pick<SettingsController, 'integrations' | 'setIntegrations'>) {
    const { t } = useTranslation();
    const queryClient = useQueryClient();
    const [saving, setSaving] = useState(false);
    const save = async (minutes: number[]) => {
        setSaving(true);
        try {
            await updateIntegration('default_calendar_reminders', { minutes });
            setIntegrations(previous => ({ ...previous, default_calendar_reminders: { minutes } }));
            await queryClient.invalidateQueries({ predicate: query =>
                query.queryKey[0] === 'calendar' && query.queryKey[2] === 'local-sources' });
        } catch {
            toast.error(t('common.status.error_saving', 'Could not save'));
        } finally { setSaving(false); }
    };

    return <div className="mt-4">
        <CalendarReminderFields label={t('calendar.default_reminders', 'Default appointment reminders')}
            value={defaultAppointmentReminders(integrations.default_calendar_reminders)}
            disabled={saving} onChange={minutes => { void save(minutes); }} />
        <p className="text-xs text-[var(--text-tertiary)] mt-2">
            {t('calendar.default_reminders_hint', 'These only apply to new appointments. You can change them for each appointment.')}
        </p>
    </div>;
}
