import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { getActiveVaultId } from '../../../shared/api/vault-context';
import {
    defineStorageKey, jsonStorageCodec, readStorage, removeStorage, writeStorage,
} from '../../../shared/platform/browser-storage';
import { readWorkspaces, saveWorkspaceTab, type SavedWorkspace } from '../navigation/workspacesModel';
import type { DashboardController } from './useDashboardController';

export function requestScopeKey(scope: RequestContext): string {
    return JSON.stringify([scope.userId, scope.userEmail, scope.vaultId, scope.workspaceId]);
}

function sessionKey(scope: string) {
    return defineStorageKey('gnosi.knowledge.session.v1.' + scope,
        jsonStorageCodec((value): value is unknown[] => Array.isArray(value)));
}

export function lastWorkspace() {
    const vaultId = getActiveVaultId();
    const scope = requestScopeKey({ ...currentRequestContext(), vaultId });
    const [saved] = readWorkspaces(readStorage(sessionKey(scope)), vaultId);
    return saved?.vaultId === vaultId && saved.tabs.length ? saved : undefined;
}

/** A session contains tab descriptors only. Editors always reload their own content. */
export function useLastWorkspace(d: DashboardController, scope: string,
    restore: (workspace: SavedWorkspace, automatic: boolean) => Promise<void>) {
    const owner = useRef(scope);
    const populated = useRef(false);
    const ready = !d.loading && !d.isRegistryLoading;
    const waitingForRoute = Boolean(d.nestedPath && !d.activeTabId && !d.activeTableId);
    const [initialized, setInitialized] = useState(false);
    const start = useEffectEvent(async () => {
        if (!d.nestedPath && (d.tabs.length || d.activeTableId || d.viewMode !== 'editor')) return;
        const saved = lastWorkspace();
        if (saved) await restore(saved, true);
    });
    useEffect(() => {
        if (!ready || waitingForRoute || owner.current !== scope || initialized) return;
        let cancelled = false;
        void start().finally(() => { if (!cancelled) setInitialized(true); });
        return () => { cancelled = true; };
    }, [initialized, ready, scope, waitingForRoute]);

    const { tabs, activeTabId, activeTableId, activeViewId, viewMode, splitTabIds, splitTableIds, paneSizes } = d;
    useEffect(() => {
        if (!initialized || owner.current !== scope) return;
        const key = sessionKey(scope);
        if (!tabs.length) {
            // Startup and failed loads must never erase the session. Explicitly
            // closing the final tab after a populated render must clear it.
            if (populated.current) removeStorage(key);
            populated.current = false;
            return;
        }
        populated.current = true;
        const active = tabs.find(tab => tab.id === activeTabId) ?? tabs[0];
        if (!active) return;
        const workspace: SavedWorkspace = {
            version: 2, id: 'last', name: '', vaultId: getActiveVaultId(),
            // A citation's initial destination must not override the reader's last page.
            tabs: tabs.map(tab => saveWorkspaceTab({ ...tab, location: null }, '')),
            layout: {
                activeTabId: active.id, activeTableId: active.isTable ? active.tableId ?? activeTableId : null,
                activeViewId: active.isTable ? activeViewId : null,
                viewMode: active.isDrawing ? 'drawing' : 'editor', splitTabIds, splitTableIds, paneSizes,
            },
        };
        writeStorage(key, [workspace]);
    }, [initialized, scope, tabs, activeTabId, activeTableId, activeViewId, viewMode, splitTabIds, splitTableIds, paneSizes]);
}
