import { useEffect, useEffectEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { toast } from '../../../../shared/notifications/toast';
import { saveVaultFolderSchema } from '../../../../shared/api/vault-schema';
import { apiErrorDetail } from '../../../../shared/api/errors';
import { buildPayload } from './schema-payload';
import type { SchemaState } from './useSchemaState';
import type { ResolvedProps } from './props';

const MAX_SCHEMA_SAVE_ERROR_LENGTH = 240;

function schemaSaveErrorMessage(error: unknown, fallback: string): string {
    const message = apiErrorDetail(error, fallback).trim().replace(/\s+/gu, ' ');
    if (message.length <= MAX_SCHEMA_SAVE_ERROR_LENGTH) return message || fallback;
    return `${message.slice(0, MAX_SCHEMA_SAVE_ERROR_LENGTH - 1)}…`;
}

export function useSchemaAutosave(state: SchemaState, props: ResolvedProps, validationError: string | null) {
    const { t } = useTranslation();
    const { isOpen, onSave, onSchemaUpdated, folder } = props;
    const {
        saveErrorRef, initializedRef, isInitializedForSave, pendingSaveRef, activeSaveRef, savedCatalogRefsRef, fields, functionalities, enableSubitems,
        enableTranslation,
    } = state;
    const scheduleSave = useEffectEvent(() => {
        if (!isOpen) return;
        if (!initializedRef.current) return; // first render: no autosave
        if (!isInitializedForSave) return;
        if (validationError) {
            // Invalid state: nothing is sent (the banner above tells the user why).
            // We also drop any pending save: it belongs to an earlier render and
            // flushing it on unmount would silently persist an outdated payload.
            pendingSaveRef.current = null;
            return;
        }
        // Saves the current state. We save it in a ref so we can trigger it
        // also on unmount (flush) if the debounce hasn't fired yet.
        let scheduledSave: Promise<void> | null = null;
        const doSave = () => {
            if (scheduledSave) return scheduledSave;
            if (pendingSaveRef.current === doSave) pendingSaveRef.current = null;
            // Keep scope changes ordered with earlier saves and let option rewrites
            // wait until a catalog has actually been unlinked on the server.
            scheduledSave = (activeSaveRef.current || Promise.resolve()).then(async () => {
                try {
                    const { newSchemaObj, visibleProperties } = buildPayload(fields, enableTranslation);
                    if (onSave) {
                        await onSave(newSchemaObj, { enableSubitems, visibleProperties, enableTranslation, functionalities });
                    } else {
                        await saveVaultFolderSchema(folder, newSchemaObj);
                    }
                    saveErrorRef.current = null;
                    savedCatalogRefsRef.current = Object.fromEntries(fields.map(field => [field.id, field.catalogRef || '']));
                    void onSchemaUpdated?.(newSchemaObj);
                } catch (err) {
                    saveErrorRef.current = err;
                    console.error(err);
                    toast.error(schemaSaveErrorMessage(err, t('schema.error_saving')));
                }
            });
            activeSaveRef.current = scheduledSave;
            return scheduledSave;
        };
        pendingSaveRef.current = doSave;
        const handle = setTimeout(() => { void doSave(); }, 600);
        return () => { clearTimeout(handle); };

    });
    useEffect(() => scheduleSave(), [isOpen, isInitializedForSave, fields, functionalities, enableSubitems, enableTranslation]);

    // Flush the pending save on unmounting the modal (e.g. closing with Esc or the X
    // right after editing, before the debounce's 600ms). Fire-and-forget:
    // the POST completes even if the component is no longer there. Without this,
    // the autosave effect's `clearTimeout` would cancel the last change.
    const registerSaveFlush = useEffectEvent(() => {
        return () => { void pendingSaveRef.current?.(); };
    });
    useEffect(() => registerSaveFlush(), []);
}
