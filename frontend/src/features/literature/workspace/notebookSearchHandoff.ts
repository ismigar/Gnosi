import { importLiteratureWorks } from '../../../shared/api/literature';
import { currentRequestContext } from '../../../shared/api/request-context';
import { assertLiteraturePdfScope, LiteraturePdfError, reportedPdfUrl } from './literaturePdf';
import { attachSavedLiteraturePdf } from './savedLiteraturePdf';
import type { LiteratureWorkView } from './literatureTypes';

interface NotebookHandoff {
  resourceIds: string[];
  ranImport: boolean;
  preparePdfs?: () => Promise<number>;
}

const PDF_WORKERS = 3;

async function attachPdfs(
  searchId: string,
  jobs: readonly LiteratureWorkView[][],
  checkScope: () => void,
): Promise<number> {
  let index = 0;
  let failedPdfs = 0;
  async function worker() {
    for (;;) {
      checkScope();
      const candidates = jobs[index++];
      if (!candidates) return;
      let attached = false;
      for (const work of candidates) {
        checkScope();
        try {
          await attachSavedLiteraturePdf(searchId, work);
          attached = true;
          break;
        } catch (error) {
          if (error instanceof LiteraturePdfError && error.code === 'context') throw error;
        }
      }
      if (!attached) failedPdfs += 1;
    }
  }
  await Promise.all(jobs.slice(0, PDF_WORKERS).map(() => worker()));
  return failedPdfs;
}

/** Resolve resource IDs before opening the picker; defer attachments until it opens. */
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
  const jobs = new Map<string, LiteratureWorkView[]>();
  if (searchId) {
    for (const work of works) {
      const resourceId = byWork.get(work.id);
      if (!resourceId || !reportedPdfUrl(work)) continue;
      const candidates = jobs.get(resourceId) ?? [];
      if (candidates.some(({ id }) => id === work.id)) continue;
      candidates.push({ ...work, resource_id: resourceId, in_resources: true });
      jobs.set(resourceId, candidates);
    }
  }
  let pendingPdfs: Promise<number> | undefined;
  const checkScope = () => { assertLiteraturePdfScope(scope); };
  const preparePdfs = searchId && jobs.size ? async () => {
    checkScope();
    pendingPdfs ??= attachPdfs(searchId, [...jobs.values()], checkScope);
    const failed = await pendingPdfs;
    checkScope();
    return failed;
  } : undefined;
  return {
    resourceIds: [...new Set([...byWork.values(), ...(result?.resource_ids ?? [])])],
    ranImport: pending.length > 0,
    preparePdfs,
  };
}
