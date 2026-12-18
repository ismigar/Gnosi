import { Plus, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { MAX_APPOINTMENT_REMINDERS, reminderMinutes } from '../../dates/calendarReminders';

const OPTIONS = [0, 5, 10, 15, 30, 45, 60, 90, 120, 180, 360, 720, 1440, 2880, 10080];

export function CalendarReminderFields({ label, value, disabled = false, emptyLabel, onChange }: {
    readonly label: string;
    readonly value: readonly number[];
    readonly disabled?: boolean;
    readonly emptyLabel?: string;
    readonly onChange: (minutes: number[]) => void;
}) {
    const { t, i18n } = useTranslation();
    const format = (minutes: number) => minutes === 0
        ? t('calendar.reminder_at_start', 'At the start')
        : t('calendar.reminder_before', '{{value}} before', {
            value: new Intl.NumberFormat(i18n.resolvedLanguage, { style: 'unit', unitDisplay: 'long',
                unit: minutes % 1440 === 0 ? 'day' : minutes % 60 === 0 ? 'hour' : 'minute' })
                .format(minutes % 1440 === 0 ? minutes / 1440 : minutes % 60 === 0 ? minutes / 60 : minutes),
        });
    const add = [30, 60, 15, 5, 1440, ...OPTIONS].find(minutes => !value.includes(minutes));
    return <fieldset aria-label={label} disabled={disabled} className="space-y-2 min-w-0">
        <legend className="text-sm font-semibold mb-1">{label}</legend>
        {!value.length && <p className="text-xs text-[var(--text-secondary)]">{emptyLabel ?? t('calendar.no_reminders', 'No reminders')}</p>}
        {value.map(minutes => <div key={minutes} className="flex items-center gap-1">
            <select aria-label={format(minutes)} value={minutes} className="gnosi-input min-w-0 flex-1"
                onChange={event => {
                    const next = value.map(old => old === minutes ? Number(event.target.value) : old);
                    onChange(reminderMinutes(next) ?? []);
                }}>
                {[...new Set([...OPTIONS, minutes])].filter(option => option === minutes || !value.includes(option))
                    .sort((a, b) => a - b).map(option => <option key={option} value={option}>{format(option)}</option>)}
            </select>
            {!disabled && <button type="button" className="icon-btn" title={t('calendar.remove_reminder', 'Remove reminder')}
                aria-label={t('calendar.remove_reminder', 'Remove reminder')}
                onClick={() => { onChange(value.filter(item => item !== minutes)); }}><X size={14} /></button>}
        </div>)}
        {!disabled && add !== undefined && value.length < MAX_APPOINTMENT_REMINDERS && <button
            type="button" className="inline-flex items-center gap-1 text-xs text-[var(--gnosi-primary)]"
            onClick={() => { onChange(reminderMinutes([...value, add]) ?? []); }}>
            <Plus size={14} /> {t('calendar.add_reminder', 'Add reminder')}
        </button>}
    </fieldset>;
}
