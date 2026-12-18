import { popupReminders } from '../../../../shared/dates/calendarReminders';
import { toast } from '../../../../shared/notifications/toast';
import type { TFunction } from 'i18next';
import { createCalendarEvent, deleteCalendarEvent, updateCalendarEvent } from '../../../../shared/api/calendar';
import { createVaultPage, deleteVaultPage, patchVaultPage } from '../../../../shared/api/vaults';
import { buildOccurrenceKey, truncateRruleBefore } from '../../../../shared/dates/calendarUtils';
import type { EventFormProps } from './calendarTypes';
import type { EventFieldState } from './useEventFields';
import { googleTravelPatch } from './eventTravelTime';
import { calendarEntry } from './calendarBoundary';
import { buildExternalEventTimes, buildExternalEventData, buildLocalMetadata, recurrenceText } from './eventFormModel';
export function eventSaveActions(props: EventFormProps, state: EventFieldState, t: TFunction) {
 const {mode, eventData, calendars, onSaved, onClose} = props;
 const { fields, lastSavedDataRef, createdIdRef, isCreatingRef, googleRef, etagRef, resourceUrlRef, setSaving, setSaveError, setCreatedId, setIsRecurrenceModifyOpen } = state;
 const {title, allDay, startDate, endDate, startTime, endTime, calendarId, location, locationLat, locationLon, reminder, reminderMinutes, remindersChanged, recurrence, selectedDays, endType, endCount, untilDate, description, attendees, travelTime, travelTimeAfter} = fields;
    const handleSubmit = async (e: {preventDefault: () => void} | null = null, silent = true, snapshot: string | null = null, isSeries = false, isInstanceOnly = false, isFollowing = false) => {
        if (e) e.preventDefault();
        if (!title.trim() || !startDate || eventData?.metadata.readonly || calendars.find(calendar => calendar.id === calendarId)?.provider === 'microsoft') return;

        // Prevents a second creation (POST) while the first one is still in flight
        if (!eventData?.id && !createdIdRef.current && isCreatingRef.current) return;

        // If it's a manual save (not silent) of a recurring event and we haven't chosen yet
        const isRecurrent = !!(eventData?.metadata.rrule || eventData?.metadata.recurrence);
        if (!silent && isRecurrent && !isSeries && !isInstanceOnly && !isFollowing) {
            setIsRecurrenceModifyOpen(true);
            return;
        }

        setSaving(true);
        setSaveError(false);

        const { start: externalStart, end: externalEnd } = buildExternalEventTimes(
            fields, eventData?.metadata.date || googleRef.current?.start,
            eventData?.metadata.end_date || googleRef.current?.end,
        );

        // ─── Editing a Google event that ALREADY EXISTS (reopened in edit mode) → PATCH to Google ───
        const existGm = eventData?.metadata || {};
        const preserveText = existGm._provider === 'caldav' || (mode !== 'edit' && (googleRef.current?.provider || calendars.find(c => c.id === calendarId)?.provider) === 'caldav');
        const providerText = { summary: preserveText ? title : title.trim(),
            location: preserveText ? location : location.trim(), description: preserveText ? description : description.trim() };
        const isExistingGoogle = mode === 'edit' && eventData?.id && (existGm._provider === 'google' || existGm._account) && !existGm._vault_path;
        if (isExistingGoogle) {
            const formSnap = snapshot || JSON.stringify({
                title, allDay, startDate, endDate, startTime, endTime,
                calendarId, location, locationLat, locationLon, reminder, reminderMinutes, remindersChanged, recurrence, selectedDays,
                endType, endCount, untilDate, description, attendees, travelTime, travelTimeAfter
            });
            try {
                const saved = await updateCalendarEvent({
                    calendarId: existGm._calendar_id || 'primary',
                    email: existGm._account || '',
                    eventId: eventData.id,
                    event: {
                        ...providerText,
                        provider: existGm._provider,
                        start: externalStart,
                        end: externalEnd,
                        calendar_id: existGm._calendar_id || 'primary',
                        attendees,
                        ...(remindersChanged && reminderMinutes !== undefined ? { reminders: popupReminders(reminderMinutes) } : {}),
                        ...((!existGm._provider || existGm._provider === 'google') ? googleTravelPatch(fields, true) : {}),
                        ...(existGm._provider === 'caldav' ? { etag: etagRef.current, resource_url: resourceUrlRef.current } : {}),
                    },
                });
                etagRef.current = saved.etag || etagRef.current;
                resourceUrlRef.current = saved.resource_url || resourceUrlRef.current;
                lastSavedDataRef.current = formSnap;
                if (!silent) toast.success(t('calendar.event_updated', "Appointment updated!"));
                // Optimistic update (without refetch) so as not to reload the whole calendar on
                // every keystroke: we pass the updated event so only this one is refreshed.
                onSaved?.({
                    id: eventData.id,
                    title: providerText.summary,
                    content: providerText.description,
                    metadata: {
                        ...existGm,
                        _etag: etagRef.current, _resource_url: resourceUrlRef.current,
                        date: externalStart,
                        end_date: externalEnd,
                        all_day: allDay,
                        location: providerText.location,
                        description: providerText.description,
                        reminder_minutes: reminderMinutes,
                        attendees,
                        ...((!existGm._provider || existGm._provider === 'google') && existGm._event_type !== 'birthday' ? {travel_time: travelTime, travel_time_after: travelTimeAfter} : {}),
                    },
                });
                if (!silent) onClose?.();
            } catch {
                /* Preserve the existing best-effort cleanup behavior. */
                setSaveError(true);
                if (!silent) toast.error(t('calendar.event_save_error', "Error sending the appointment."));
                if (silent && snapshot) lastSavedDataRef.current = snapshot;
            } finally {
                setSaving(false);
            }
            return;
        }

        // ─── Google Calendar: actually create/edit the event in Google (not in the Vault) ───
        const selCal = calendars.find(c => c.id === calendarId);
        const isGoogleCal = !!(selCal && selCal.kind === 'external' && selCal.google_calendar_id && selCal.account);
        if (isGoogleCal && mode !== 'edit') {
            const formSnap = snapshot || JSON.stringify({
                title, allDay, startDate, endDate, startTime, endTime,
                calendarId, location, locationLat, locationLon, reminder, reminderMinutes, remindersChanged, recurrence, selectedDays,
                endType, endCount, untilDate, description, attendees, travelTime, travelTimeAfter
            });
            try {
                if (googleRef.current?.id) {
                    // Updates the event we already created in Google during this session
                    const saved = await updateCalendarEvent({
                        calendarId: googleRef.current.calendar_id,
                        email: googleRef.current.account,
                        eventId: googleRef.current.id,
                        event: {
                            ...providerText,
                            provider: googleRef.current.provider,
                            start: externalStart,
                            end: externalEnd,
                            calendar_id: googleRef.current.calendar_id,
                            attendees,
                            ...(reminderMinutes !== undefined ? { reminders: popupReminders(reminderMinutes) } : {}),
                            ...(googleRef.current.provider === 'google' ? googleTravelPatch(fields, true) : {}),
                            ...(googleRef.current.provider === 'caldav' ? { etag: etagRef.current, resource_url: resourceUrlRef.current } : {}),
                        },
                    });
                    etagRef.current = saved.etag || etagRef.current;
                    resourceUrlRef.current = saved.resource_url || resourceUrlRef.current;
                    googleRef.current.start = externalStart || undefined;
                    googleRef.current.end = externalEnd || undefined;
                } else if (!isCreatingRef.current) {
                    // Creates the new event in Google (we store the id to avoid duplicating it)
                    isCreatingRef.current = true;
                    const created = await createCalendarEvent({
                        calendarId: selCal.google_calendar_id || 'primary',
                        email: selCal.account || '',
                        event: { ...buildExternalEventData(fields), ...((!selCal.provider || selCal.provider === 'google') ? { ...googleTravelPatch(fields), gnosi_travel_blocks: true } : {}), ...(selCal.provider === 'caldav' ? providerText : {}), provider: selCal.provider },
                    });
                    if (created.id) {
                        etagRef.current = created.etag || null;
                        resourceUrlRef.current = created.resource_url || null;
                        googleRef.current = { id: created.id, account: selCal.account || '', calendar_id: selCal.google_calendar_id || 'primary',
                            provider: selCal.provider || 'google',
                            start: created.start?.dateTime || created.start?.date || undefined,
                            end: created.end?.dateTime || created.end?.date || undefined };
                        setCreatedId(created.id);
                        if (created.travel_blocks_pending === true) {
                            toast.error(t('calendar.travel_blocks_pending', 'Appointment saved, but travel blocks could not be synchronized. Reopen and save the appointment to retry.'));
                        }
                        // If the appointment already existed in the Vault (calendar change Tasks→Google),
                        // delete it so it doesn't remain duplicated.
                        if (createdIdRef.current) {
                            try { await deleteVaultPage(createdIdRef.current); }
                            catch { /* Preserve the existing best-effort cleanup behavior. */ }
                            createdIdRef.current = null;
                        }
                    }
                }
                lastSavedDataRef.current = formSnap;
                if (!silent) toast.success(t('calendar.event_created', "Appointment created!"));
                onSaved?.();
                if (!silent) onClose?.();
            } catch {
                /* Preserve the existing best-effort cleanup behavior. */
                setSaveError(true);
                if (!silent) toast.error(t('calendar.event_save_error', "Error sending the appointment."));
                if (silent && snapshot) lastSavedDataRef.current = snapshot;
            } finally {
                setSaving(false);
                isCreatingRef.current = false;
            }
            return;
        }

        const {metadata, removeMetaKeys} = buildLocalMetadata(fields, props);

        try {
            if (mode === 'edit' && eventData?.id) {
                if (isInstanceOnly) {
                    // 1. Add EXDATE to the master
                    const instanceDate = eventData.metadata.date;
                    const occurrenceKey = buildOccurrenceKey(instanceDate, null, eventData.metadata.all_day, eventData.metadata);

                    const existingExdates = Array.isArray(eventData.metadata.exdates)
                        ? eventData.metadata.exdates
                        : (typeof eventData.metadata.exdates === 'string'
                            ? eventData.metadata.exdates.split(',').filter(Boolean)
                            : []);

                    await patchVaultPage(eventData.id, {
                        metadata: {
                            exdates: [...new Set([...existingExdates, occurrenceKey])],
                        }
                    });

                    // 2. Creates a new single appointment
                    const newMetadata = { ...metadata, rrule: null, exdates: [] };
                    const response = await createVaultPage({
                        title: title.trim(),
                        content: description.trim() || '',
                        metadata: newMetadata,
                    });
                    onSaved?.(calendarEntry(response));
                    onClose?.();
                    toast.success(t('calendar.instance_updated'));
                } else if (isFollowing) {
                    // 1. Truncate the old master's rrule
                    const newRruleOldMaster = truncateRruleBefore(recurrenceText(eventData.metadata.rrule), eventData.metadata.date || '');
                    await patchVaultPage(eventData.id, {
                        metadata: { rrule: newRruleOldMaster }
                    });

                    // 2. Create a new master that starts on the new date
                    const newMetadata: Record<string, unknown> = {
                        ...(eventData.metadata),
                        ...metadata,
                        exdates: [],
                    };
                    delete newMetadata.id;
                    if (removeMetaKeys.includes('travel_time')) delete newMetadata.travel_time;
                    if (removeMetaKeys.includes('travel_time_after')) delete newMetadata.travel_time_after;
                    if (removeMetaKeys.includes('reminder')) delete newMetadata.reminder;

                    const response = await createVaultPage({
                        title: title.trim(),
                        content: description.trim() || '',
                        metadata: newMetadata,
                    });
                    onSaved?.(calendarEntry(response));
                    onClose?.();
                    toast.success(t('calendar.series_split_updated'));
                } else {
                    // Normal patch (or the whole series)
                    const response = await patchVaultPage(eventData.id, {
                        title: title.trim(),
                        content: description.trim() || undefined,
                        metadata,
                        ...(removeMetaKeys.length ? { remove_metadata_keys: removeMetaKeys } : {}),
                    });

                    if (!silent) toast.success(t('calendar.event_updated', "Appointment updated!"));
                    onSaved?.(calendarEntry(response));
                    if (!silent) onClose?.();
                }
            } else if (createdIdRef.current) {
                // Appointment already created in this same session: PATCH (we continue editing it)
                const response = await patchVaultPage(createdIdRef.current, {
                    title: title.trim(),
                    content: description.trim() || undefined,
                    metadata,
                    ...(removeMetaKeys.length ? { remove_metadata_keys: removeMetaKeys } : {}),
                });
                if (!silent) toast.success(t('calendar.event_updated', "Appointment updated!"));
                onSaved?.(calendarEntry(response));
                if (!silent) onClose?.();
            } else {
                // First creation: POST. Stores the id so subsequent autosaves do a
                // PATCH (not duplicate) and the UI switches to "edit" mode.
                isCreatingRef.current = true;
                const response = await createVaultPage({
                    title: title.trim(),
                    content: description.trim() || '',
                    metadata,
                });
                createdIdRef.current = response.id || null;
                setCreatedId(createdIdRef.current);
                // If the appointment already existed in Google (calendar change Google→table),
                // delete it from Google so it doesn't remain duplicated.
                if (googleRef.current?.id) {
                    try {
                        await deleteCalendarEvent({
                            calendarId: googleRef.current.calendar_id,
                            email: googleRef.current.account,
                            eventId: googleRef.current.id,
                            provider: googleRef.current.provider,
                            ...(etagRef.current ? { etag: etagRef.current } : {}),
                            ...(resourceUrlRef.current ? { resourceUrl: resourceUrlRef.current } : {}),
                        });
                    } catch { /* Preserve the existing best-effort cleanup behavior. */ }
                    googleRef.current = null;
                }
                if (!silent) toast.success(t('calendar.event_created', "Appointment created!"));
                onSaved?.(calendarEntry(response));
                if (!silent) onClose?.();
            }

            lastSavedDataRef.current = snapshot || JSON.stringify({
                title, allDay, startDate, endDate, startTime, endTime,
                calendarId, location, locationLat, locationLon, reminder, reminderMinutes, remindersChanged, recurrence, selectedDays,
                endType, endCount, untilDate, description, attendees, travelTime, travelTimeAfter
            });
        } catch {
            /* Preserve the existing best-effort cleanup behavior. */
            setSaveError(true);
            if (!silent) toast.error(t('calendar.event_save_error', "Error sending the appointment."));
            if (silent && snapshot) lastSavedDataRef.current = snapshot;
        } finally {
            setSaving(false);
            setIsRecurrenceModifyOpen(false);
            isCreatingRef.current = false;
        }
    };


 return handleSubmit;
}
export type SaveEvent = ReturnType<typeof eventSaveActions>;
