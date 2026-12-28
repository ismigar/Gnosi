import { useState } from 'react';
import { Calendar, Check, Clock } from 'lucide-react';
import { useTranslation } from 'react-i18next';


export interface SchedulerProps {
  readonly onCancel: () => unknown;
  readonly onSchedule: (scheduledAt: Date) => unknown;
}


interface QuickScheduleOption {
  readonly hour?: number;
  readonly hours?: number;
  readonly label: string;
  readonly key: string;
  readonly tomorrow?: boolean;
}


function toLocalDateString(date: Date): string {
  const pad = (value: number): string => String(value).padStart(2, '0');
  return `${String(date.getFullYear())}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}


const QUICK_OPTIONS: readonly QuickScheduleOption[] = [
  { hours: 1, key: 'social.schedule_hour', label: '+1 hour' },
  { hours: 3, key: 'social.schedule_three_hours', label: '+3 hours' },
  { hour: 9, key: 'social.schedule_morning', label: 'Tomorrow 9:00', tomorrow: true },
  { hour: 18, key: 'social.schedule_evening', label: 'Tomorrow 18:00', tomorrow: true },
];


export default function Scheduler({ onCancel, onSchedule }: SchedulerProps) {
  const { t } = useTranslation();
  const [date, setDate] = useState('');
  const [time, setTime] = useState('');
  const today = toLocalDateString(new Date());

  const handleSchedule = (): void => {
    if (date && time) onSchedule(new Date(`${date}T${time}`));
  };

  const applyQuickOption = (option: QuickScheduleOption): void => {
    const now = new Date();
    const scheduled = option.tomorrow
      ? new Date(now)
      : new Date(now.getTime() + (option.hours ?? 0) * 60 * 60 * 1000);
    if (option.tomorrow) {
      scheduled.setDate(scheduled.getDate() + 1);
      scheduled.setHours(option.hour ?? 0, 0, 0, 0);
    }
    setDate(toLocalDateString(scheduled));
    setTime(scheduled.toTimeString().slice(0, 5));
  };

  return (
    <div className="bg-[var(--bg-secondary)] p-3 sm:p-5 rounded-xl border border-[var(--border-primary)] mt-3">
      <h4 className="text-sm font-semibold mb-3 text-[var(--text-primary)] flex items-center gap-2">
        <Calendar className="text-[var(--gnosi-link)]" size={16} />
        <span>{t('social.scheduler_title', 'Schedule Post')}</span>
      </h4>
      <div className="flex flex-wrap gap-2 mb-4">
        {QUICK_OPTIONS.map((option) => (
          <button
            className="px-3 py-1.5 text-xs font-medium rounded-lg bg-[var(--bg-primary)] text-[var(--text-secondary)] hover:bg-[var(--sidebar-item-active)] hover:text-[var(--gnosi-link)] transition-all border border-[var(--border-primary)] hover:border-[var(--gnosi-link)]"
            key={option.key}
            onClick={() => {
              applyQuickOption(option);
            }}
          >
            {t(option.key, option.label)}
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-3 mb-4">
        <div className="min-w-0 flex-[1_1_8rem]">
          <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5 ml-1">
            {t('common.date', 'Date')}
          </label>
          <input
            className="w-full px-3 py-2 rounded-lg border border-[var(--border-primary)] bg-[var(--bg-primary)] text-[var(--text-primary)] text-sm focus:ring-2 focus:ring-[var(--gnosi-link)] focus:border-[var(--gnosi-link)] focus:outline-none transition-all"
            min={today}
            onChange={(event) => {
              setDate(event.target.value);
            }}
            type="date"
            value={date}
          />
        </div>
        <div className="min-w-0 flex-[1_1_8rem]">
          <label className="block text-xs font-medium text-[var(--text-secondary)] mb-1.5 ml-1">
            {t('common.time', 'Time')}
          </label>
          <input
            className="w-full px-3 py-2 rounded-lg border border-[var(--border-primary)] bg-[var(--bg-primary)] text-[var(--text-primary)] text-sm focus:ring-2 focus:ring-[var(--gnosi-link)] focus:border-[var(--gnosi-link)] focus:outline-none transition-all"
            onChange={(event) => {
              setTime(event.target.value);
            }}
            type="time"
            value={time}
          />
        </div>
      </div>
      {date && time && (
        <div className="text-xs text-[var(--text-secondary)] mb-4 p-3 bg-[var(--sidebar-item-active)] border border-[var(--border-primary)] rounded-lg flex items-center gap-2">
          <Clock className="text-[var(--gnosi-link)]" size={14} />
          <span>
            {t('social.scheduler_will_publish', 'It will publish on:')}{' '}
            <strong className="text-[var(--text-primary)]">
              {new Date(`${date}T${time}`).toLocaleString()}
            </strong>
          </span>
        </div>
      )}
      <div className="flex flex-wrap justify-end gap-2 text-sm">
        <button
          className="px-4 py-2 text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-tertiary)] rounded-lg transition-colors flex items-center gap-1"
          onClick={onCancel}
        >
          {t('common.cancel', 'Cancel')}
        </button>
        <button
          className="px-4 py-2 bg-[var(--gnosi-action-bg)] hover:brightness-95 disabled:bg-[var(--bg-tertiary)] disabled:text-[var(--text-secondary)] disabled:brightness-100 text-white rounded-lg font-medium transition-all flex items-center gap-1.5 transform active:scale-95"
          disabled={!date || !time}
          onClick={handleSchedule}
        >
          <Check size={16} />
          {t('social.scheduler_confirm', 'Confirm')}
        </button>
      </div>
    </div>
  );
}
