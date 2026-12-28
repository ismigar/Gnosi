import { bulkUpdateIntegrations } from '../../../shared/api/integrations';
import { emitConfigChanged } from '../../../shared/platform/configEvents';
import { saveIdentity } from '../../../shared/api/identity';
import { updateConfiguration } from '../../../shared/api/configuration';
import { updateNewsletterAccount } from '../../../shared/api/reader';
import { useEffect, useEffectEvent, useLayoutEffect, useRef } from 'react';
import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import type { SettingsState } from './stateTypes';
import type { useSettingsMailEffects } from './useSettingsMailEffects';

type Input = SettingsState & ReturnType<typeof useSettingsMailEffects>;

// Several documents can belong to a single edit. A rejected request must
// not let a retry overtake another request from the same batch.
async function finishWrites(promises: readonly Promise<unknown>[]) {
  const writes = await Promise.allSettled(promises);
  const failure = writes.find(result => result.status === 'rejected');
  if (failure) throw failure.reason;
}

function settingsSnapshot(draft: Input['draft'], integrations: Input['integrations']) {
  const { agents, active_agent_id, providers } = draft.ai;
  return JSON.stringify({
    settings: draft.settings, paths: draft.paths, graph: draft.graph,
    ai: { agents, active_agent_id, providers }, integrations, identity: draft.identity,
  });
}

export function useSettingsPersistence(state: Input) {
  const { autoSaveTimeoutRef, confirmConfig, draft, editingAccountId, identityAutoSaveRef, integrations, isModelComparisonOpen, isOpen, isSaving, lastSavedDataRef, lastSavedNewsletterAccountRef, mailFieldsRef, newsletterAccount, newsletterAccountLoaded, newsletterPasswordDirty, onClose, panelRef, pickerOpen, setAccountEditorTarget, setAddAccountType, setAgentEditorTarget, setEditingAccountId, setEditingAgent, setEditingSnippetId, setEditingTableColor, setIsAddingTable, setIsSaving, setSavingStatus, setSnippetEditorTarget, setTableColorEditorTarget } = state;
  const childModalOpen = pickerOpen || confirmConfig.isOpen || isModelComparisonOpen;

  // A native command may start a flush while another input is still editable.
  // Never dismiss a newer revision in response to an earlier write.
  const revision = useRef(0);
  // A partial save leaves the remote documents in an unknown state. Even
  // reverting to the previous snapshot then requires a complete write.
  const incompleteWrite = useRef(false);
  useLayoutEffect(() => { revision.current += 1; }, [draft, integrations, newsletterAccount, newsletterPasswordDirty]);

  const attempted = useRef(-1);
  // A baseline is valid only after all editable documents were loaded.
  useLayoutEffect(() => {
    if (!state.hydrated || lastSavedDataRef.current !== null) return;
    lastSavedDataRef.current = settingsSnapshot(draft, integrations);
    incompleteWrite.current = false;
  }, [draft, integrations, lastSavedDataRef, state.hydrated]);

  const handleClose = async (reason?: 'navigate' | 'autosave') => {
    if (reason && isSaving) return false;
    if (!state.hydrated) {
      if (!reason) onClose();
      return !reason || state.hydrationFailed;
    }
    const flushing = revision.current;
    const automatic = reason === 'autosave';
    attempted.current = flushing;
    let failed = false;
    try {
      // 1. We cancel the auto-save timeouts to prevent them from firing again in duplicate
      clearTimeout(autoSaveTimeoutRef.current);
      if (!automatic) clearTimeout(identityAutoSaveRef.current);

      // 2. We determine whether there are pending changes in the mail identity
      let updatedIntegrations = { ...integrations };
      let hasIdentityChanges = false;
      if (editingAccountId && !automatic) {
        const fields = mailFieldsRef.current;
        const currentList = integrations.mail_accounts || [];
        const accountIndex = currentList.findIndex(a => a.id === fields.editingAccountId);
        const a = currentList[accountIndex];
        if (a) {
          if (
            a.display_name !== fields.display_name ||
            a.subject_prefix !== fields.subject_prefix ||
            a.signature !== fields.signature ||
            a.certificate !== fields.certificate ||
            JSON.stringify(a.aliases) !== JSON.stringify(fields.aliases)
          ) {
            const newList = currentList.map(acc => acc.id !== fields.editingAccountId ? acc : {
              ...acc,
              display_name: fields.display_name,
              subject_prefix: fields.subject_prefix,
              signature: fields.signature,
              certificate: fields.certificate,
              aliases: fields.aliases,
            });
            updatedIntegrations = { ...integrations, mail_accounts: newList };
            hasIdentityChanges = true;
          }
        }
      }

      // 3. We determine whether there are pending changes in the general settings or integrations
      const currentData = settingsSnapshot(draft, updatedIntegrations);
      const hasConfigChanges = lastSavedDataRef.current !== null
        && (incompleteWrite.current || lastSavedDataRef.current !== currentData);

      // Canvis newsletter POP3
      let hasNewsletterChanges = false;
      if (newsletterAccountLoaded) {
        const currentNewsletter = JSON.stringify({ ...newsletterAccount, _passwordDirty: newsletterPasswordDirty });
        hasNewsletterChanges = lastSavedNewsletterAccountRef.current !== currentNewsletter;
      }

      // 4. Flush pending changes before leaving.
      if (hasIdentityChanges || hasConfigChanges || hasNewsletterChanges) {
        setSavingStatus('saving');
        setIsSaving(true);
        try {
          const promises = [];

          // Save general config, integrations, and identity
          if (hasConfigChanges || hasIdentityChanges) {
            promises.push(
              updateConfiguration({
                settings: draft.settings,
                paths: draft.paths,
                graph: draft.graph,
                ai: {
                  agents: draft.ai.agents,
                  active_agent_id: draft.ai.active_agent_id,
                  providers: draft.ai.providers
                }
              }).then(() => { emitConfigChanged(); }),
              bulkUpdateIntegrations(updatedIntegrations),
              saveIdentity(draft.identity)
            );
          }

          // Save newsletter
          if (hasNewsletterChanges) {
            const next = { ...newsletterAccount, mail_port: parseInt(String(newsletterAccount.mail_port), 10) || 110 };
            if (!newsletterPasswordDirty) delete next.password;
            promises.push(
              updateNewsletterAccount(next)
            );
          }

          await finishWrites(promises);
          if (hasConfigChanges || hasIdentityChanges) {
            lastSavedDataRef.current = currentData;
            incompleteWrite.current = false;
          }
          if (hasNewsletterChanges) {
            // The account update is authoritative. Never reload an old
            // response over newer input, or persist the password placeholder.
            const saved = { ...newsletterAccount, password: newsletterAccount.password ? '••••••••' : '' };
            lastSavedNewsletterAccountRef.current = JSON.stringify({ ...saved, _passwordDirty: false });
            if (newsletterPasswordDirty && revision.current === flushing) {
              state.setNewsletterAccount(saved);
              state.setNewsletterPasswordDirty(false);
            }
          }
          if (reason === 'navigate' && revision.current !== flushing) {
            setSavingStatus('error');
            return false;
          }
          setSavingStatus('saved');
          if (automatic) setTimeout(() => { setSavingStatus(status => status === 'saved' ? 'idle' : status); }, 3000);
        } catch (err) {
          failed = true;
          if (hasConfigChanges || hasIdentityChanges) incompleteWrite.current = true;
          if (hasNewsletterChanges) lastSavedNewsletterAccountRef.current = null;
          console.error("Error saving settings:", err);
          setSavingStatus('error');
        } finally {
          setIsSaving(false);
        }
      }
    } catch (globalErr) {
      failed = true;
      setSavingStatus('error');
      console.error("Critical global error in handleClose:", globalErr);
    }
    if (reason) return !failed;
    // Inline editors are scoped to an open Settings session. Leaving
    // one selected after closing makes its row look active when the
    // modal is opened again, even though its portal target is gone.
    setEditingAgent(null);
    setAgentEditorTarget(null);
    setEditingAccountId(null);
    setAccountEditorTarget(null);
    setEditingTableColor(null);
    setTableColorEditorTarget(null);
    setEditingSnippetId(null);
    setSnippetEditorTarget(null);
    setAddAccountType(null);
    setIsAddingTable(false);
    onClose();
    return true;
  };

  useModalKeyboard({
    isOpen,
    onClose: handleClose,
    containerRef: panelRef,
    trapFocus: !childModalOpen,
  });

  // Use one queue for both automatic and on-navigation writes. While an
  // earlier request is pending, a new revision waits to avoid publishing
  // out of order. An error is retried on the next edit or navigation.
  const saveCurrent = useEffectEvent(() => { void handleClose('autosave'); });
  useEffect(() => {
    if (!isOpen || !state.hydrated || isSaving || attempted.current === revision.current) return;
    autoSaveTimeoutRef.current = setTimeout(() => { saveCurrent(); }, 800);
    return () => { clearTimeout(autoSaveTimeoutRef.current); };
  }, [autoSaveTimeoutRef, draft, integrations, isOpen, isSaving, newsletterAccount, newsletterPasswordDirty, state.hydrated]);
  return { childModalOpen, handleClose };
}
