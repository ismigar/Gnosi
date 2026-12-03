import { profileDisplayName } from '../../ai/assistantProfiles';
import { ProfileSettingsNavigation } from './ProfileSettingsNavigation';
import { useContext, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { UserRoundCog } from 'lucide-react';
import { fetchConfiguration } from '../../api/configuration';
import { useActiveVaultId } from '../../hooks/useActiveVaultId';
import { emitAppEvent } from '../../platform/app-events';
import { useConfigChanged } from '../../platform/configEvents';

function isRecord(value: unknown): value is Record<string, unknown> {
    return value !== null && typeof value === 'object' && !Array.isArray(value);
}

const operationPlugins: Readonly<Record<string, string>> = {
    writing: 'ai-platform', tables: 'ai-platform', capture: 'ai-platform', learning: 'ai-platform',
    reader: 'feeds-reader', podcast: 'feeds-reader', notebook: 'grounded-notebooks',
    literature: 'resources', mail: 'mail', social: 'social-publishing', meeting: 'calendar',
    translation: 'translation', knowledge: 'llm-wiki', 'reading-review': 'llm-wiki',
};

/** Show the profile that actually executes this feature. */
export function PrincipalAgentReference({ operation, profileId, compact = false }: {
    readonly operation: string;
    readonly profileId?: string;
    readonly compact?: boolean;
}) {
    const { t } = useTranslation();
    const vaultId = useActiveVaultId();
    const openSettings = useContext(ProfileSettingsNavigation);
    const [configRevision, setConfigRevision] = useState(0);
    useConfigChanged(() => { setConfigRevision(revision => revision + 1); });
    const scope = JSON.stringify([vaultId, operation, profileId, configRevision]);
    const [result, setResult] = useState<{
        scope: string;
        profile?: { id: string; name: string; managed_by?: string };
        error?: string;
    }>();
    const { profile, error } = result?.scope === scope ? result : {};
    useEffect(() => {
        let active = true;
        void fetchConfiguration().then(config => {
            if (!active) return;
            const ai = config.ai;
            if (!isRecord(ai)) return;
            const profiles: unknown[] = Array.isArray(ai.agents) ? ai.agents : [];
            const plugin = operationPlugins[operation];
            const binding = isRecord(ai.operation_bindings) ? ai.operation_bindings[operation] : undefined;
            const assignedId = profileId || (isRecord(binding) && typeof binding.agent_id === 'string' ? binding.agent_id : undefined)
                || (operation === 'reading-review' ? 'builtin.llm-wiki.reviewer' : undefined);
            const principal = profiles.find(profile => isRecord(profile) && (assignedId
                ? profile.id === assignedId
                : plugin ? profile.managed_by === `builtin:${plugin}` : profile.id === ai.active_agent_id));
            setResult({ scope, profile: isRecord(principal) && typeof principal.id === 'string' ? {
                id: principal.id, name: typeof principal.name === 'string' ? principal.name : principal.id,
                managed_by: typeof principal.managed_by === 'string' ? principal.managed_by : undefined,
            } : undefined });
        }).catch((failure: unknown) => { if (active) setResult({ scope, error: String(failure) }); });
        return () => { active = false; };
    }, [scope, operation, profileId]);
    const name = profile ? profileDisplayName(profile, t) : '';
    const configure = () => {
        if (!profile) return;
        if (openSettings) openSettings('agents', profile.id);
        else emitAppEvent('open-settings', { tab: 'ai', agentId: profile.id });
    };
    if (compact) {
        const label = name ? t('settings.ai.assistant.configure_profile', { name }) : t('agent_execution.configure');
        return <button type="button" className="gnosi-icon-button" aria-label={label} title={label}
            aria-disabled={!profile} onClick={configure}><UserRoundCog size={17} aria-hidden="true" /></button>;
    }
    return <div className="settings-desc">
        <p>{t('agent_execution.principal')}: {name || '—'}</p>
        {error && <p role="alert">{error}</p>}
        <button type="button" className="btn-gnosi btn-gnosi-secondary" disabled={!profile}
            onClick={configure}>{t('agent_execution.configure')}</button>
    </div>;
}
