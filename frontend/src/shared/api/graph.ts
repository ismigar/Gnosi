import type { components } from '../../generated/openapi';
import { apiClient } from './client';
import { unwrapApiResult } from './errors';
import { currentRequestContext, requestContextHeaders } from './request-context';
import { getActiveVaultId } from './vault-context';


export type VaultGraphData = components['schemas']['GraphResponse'];
export type VaultGraphNode = components['schemas']['GraphNodeResponse'];
export type VaultGraphEdge = components['schemas']['GraphEdgeResponse'];
export function graphScopeKey(vaultId = getActiveVaultId()) {
  const { workspaceId, userId, userEmail } = currentRequestContext();
  return [vaultId, workspaceId, userId, userEmail] as const;
}

export function graphQueryKey(vaultId = getActiveVaultId()) {
  return ['graph', ...graphScopeKey(vaultId)] as const;
}


export async function fetchVaultGraph(
  signal?: AbortSignal,
): Promise<VaultGraphData> {
  return unwrapApiResult<VaultGraphData, unknown>(
    await apiClient.GET('/api/graph', { signal, headers: requestContextHeaders(currentRequestContext()) }),
  );
}
