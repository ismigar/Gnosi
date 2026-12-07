import { importLiteratureWorks } from '../../../shared/api/literature';
import { currentRequestContext } from '../../../shared/api/request-context';
import { assertLiteraturePdfScope, LiteraturePdfError, reportedPdfUrl } from './literaturePdf';
import { attachSavedLiteraturePdf } from './savedLiteraturePdf';
import type { LiteratureWorkView } from './literatureTypes';

interface NotebookHandoff {
  resourceIds: string[];
  ranImport: boolean;
  failedPdfs: number;
}

/** Preserve existing resources; persist provider PDFs before opening the notebook. */
export async function notebookResourceIds(
  works: readonly LiteratureWorkView[], searchId?: string,
): Promise<NotebookHandoff> {
  const scope = currentRequestContext();
  const linked = (work: LiteratureWorkView) => work.in_resources === true && work.resource_id ? work.resource_id : null;
  const byWork = new Map(works.flatMap((work) => {
    const id = linked(work);
    return id ? [[work.id, id] as const] : [];
  }));
  const pending = works.filter((work) => !linked(work));
  const result = pending.length ? await importLiteratureWorks([...pending]) : undefined;
  assertLiteraturePdfScope(scope);
  for (const row of [...(result?.imported ?? []), ...(result?.existing ?? [])]) {
    if (row.work_id && row.resource_id) byWork.set(row.work_id, row.resource_id);
  }
  let failedPdfs = 0;
  const prepared = new Set<string>();
  if (searchId) {
    for (const work of works) {
      const resourceId = byWork.get(work.id);
      if (!resourceId || prepared.has(resourceId) || !reportedPdfUrl(work)) continue;
      assertLiteraturePdfScope(scope);
      try {
        await attachSavedLiteraturePdf(searchId, { ...work, resource_id: resourceId, in_resources: true });
        prepared.add(resourceId);
      } catch (error) {
        if (error instanceof LiteraturePdfError && error.code === 'context') throw error;
        failedPdfs += 1;
      }
    }
  }
  assertLiteraturePdfScope(scope);
  return {
    resourceIds: [...new Set([...byWork.values(), ...(result?.resource_ids ?? [])])],
    ranImport: pending.length > 0,
    failedPdfs,
  };
}
