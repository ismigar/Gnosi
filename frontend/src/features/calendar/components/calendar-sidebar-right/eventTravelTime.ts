import type { EventFields } from './calendarTypes';

/** Google stores travel on the calendar owner's copy, not in the appointment interval. */
export function googleTravelPatch(fields: Pick<EventFields, 'travelTime' | 'travelTimeAfter'>, includeClears = false): Record<string, unknown> {
    const properties: Record<string, string | null> = {};
    if (fields.travelTime || includeClears) properties.gnosiTravelBeforeMinutes = fields.travelTime || null;
    if (fields.travelTimeAfter || includeClears) properties.gnosiTravelAfterMinutes = fields.travelTimeAfter || null;
    return Object.keys(properties).length ? {extendedProperties: {private: properties}} : {};
}
