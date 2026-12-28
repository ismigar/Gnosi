import { fetchEditorConfiguration } from '../../../shared/api/configuration';
import { fetchGoogleOAuthStatus } from '../../../shared/api/google-auth';
import { fetchIdentity } from '../../../shared/api/identity';
import { fetchIntegrations } from '../../../shared/api/integrations';
import { fetchVaultDatabases } from '../../../shared/api/vaults';
import { fetchVaultTables } from '../../../shared/api/vaults';
import type { SettingsState } from './stateTypes';
import { hydrateDraft, settingsIntegrations, settingsRegistry } from './settingsDocuments';
import { isJsonRecord } from '../AI/aiResourcesApi';
import { readStorage, writeStorage, themeKey } from './settingsStorage';
import { emitAppEvent } from '../../../shared/platform/app-events';

type Input = SettingsState;

export function useSettingsLoaders(state: Input) {
  const { configLoadedRef, hydrationGenerationRef, identityLoadedRef, integrationsLoadedRef, setDatabases, setDraft, setGoogleAuthConfigured, setIntegrations, setTables } = state;
  const loadIdentity = async (hydrationGeneration: number | null = null) => {
    try {
      const identity = await fetchIdentity();
      if (hydrationGeneration !== null && hydrationGeneration !== hydrationGenerationRef.current) return;
      setDraft(prev => ({ ...prev, identity: { ...prev.identity, ...identity } }));
    } catch (error) {
      console.error("Error loading identity:", error);
      return;
    }
    if (hydrationGeneration === null || hydrationGeneration === hydrationGenerationRef.current) {
      identityLoadedRef.current = true;
    }
  };

  const checkGoogleAuth = async () => {
    try {
      const data = await fetchGoogleOAuthStatus();
      setGoogleAuthConfigured(data.configured);
    } catch (err) { console.error("Error checking Google Auth:", err); }
  };

  const loadConfig = async (hydrationGeneration: number | null = null) => {
    try {
      const cfg = await fetchEditorConfiguration();
      if (hydrationGeneration !== null && hydrationGeneration !== hydrationGenerationRef.current) return;
      setDraft(prev => hydrateDraft(prev, cfg));
      // Sync the backend-persisted theme into the browser persistence channel the
      // theme engine reads, so the saved preference survives a reload.
      if (isJsonRecord(cfg.settings) && typeof cfg.settings.theme === 'string' && cfg.settings.theme && cfg.settings.theme !== readStorage(themeKey)) {
        writeStorage(themeKey, cfg.settings.theme);
        emitAppEvent('db-theme-changed');
      }
    } catch (err) {
      console.error("Error loading config:", err);
      return;
    }
    if (hydrationGeneration === null || hydrationGeneration === hydrationGenerationRef.current) {
      configLoadedRef.current = true;
    }
  };

  const loadIntegrations = async (hydrationGeneration: number | null = null) => {
    try {
      const data = await fetchIntegrations();
      if (hydrationGeneration !== null && hydrationGeneration !== hydrationGenerationRef.current) return;
      setIntegrations(settingsIntegrations(data));
    } catch (err) {
      console.error("Error loading integrations:", err);
      return;
    }
    if (hydrationGeneration === null || hydrationGeneration === hydrationGenerationRef.current) {
      integrationsLoadedRef.current = true;
    }
  };

  const loadTablesAndDatabases = async () => {
    // Vault Tables and Databases — used by the Calendar
    // (table selection) and Databases tabs. They used to be loaded inside
    // loadZoteroData, removed when the Zotero integration was taken out of Settings.
    await Promise.all([
      fetchVaultTables()
        .then(tables => { setTables(settingsRegistry(tables)); })
        .catch((error: unknown) => { console.error("Tables fetch error:", error); }),
      fetchVaultDatabases()
        .then(databases => { setDatabases(settingsRegistry(databases)); })
        .catch((error: unknown) => { console.error("Databases fetch error:", error); }),
    ]);
  };
  return { checkGoogleAuth, loadConfig, loadIdentity, loadIntegrations, loadTablesAndDatabases };
}
