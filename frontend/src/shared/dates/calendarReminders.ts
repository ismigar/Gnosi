export const DEFAULT_APPOINTMENT_REMINDERS = [120, 10] as const;
export const MAX_APPOINTMENT_REMINDERS = 5;
export const MAX_REMINDER_MINUTES = 40_320;

export function reminderMinutes(value: unknown): number[] | undefined {
    if (!Array.isArray(value)) return undefined;
    const valid = value.filter((item: unknown): item is number => typeof item === 'number'
        && Number.isInteger(item) && item >= 0 && item <= MAX_REMINDER_MINUTES);
    return [...new Set(valid)].sort((a, b) => b - a).slice(0, MAX_APPOINTMENT_REMINDERS);
}

export function defaultAppointmentReminders(config: unknown): number[] {
    const value = typeof config === 'object' && config !== null && 'minutes' in config ? config.minutes : undefined;
    return reminderMinutes(value) ?? [...DEFAULT_APPOINTMENT_REMINDERS];
}

export function popupReminders(minutes: readonly number[]) {
    return { useDefault: false, overrides: minutes.map(value => ({ method: 'popup', minutes: value })) };
}
