import { importLiteratureWorks } from '../../../shared/api/literature';
import type { LiteratureWorkView } from './literatureTypes';

/** Already-linked resources must not wait for the import pipeline. */
export async function notebookResourceIds(works: readonly LiteratureWorkView[]): Promise<{ resourceIds: string[]; ranImport: boolean }> {
  const linked = (work: LiteratureWorkView) => work.in_resources === true && work.resource_id ? work.resource_id : null;
  const existing = works.flatMap((work) => { const id = linked(work); return id ? [id] : []; });
  const pending = works.filter((work) => !linked(work));
  const imported = pending.length ? (await importLiteratureWorks([...pending])).resource_ids : [];
  return { resourceIds: [...new Set([...existing, ...imported])], ranImport: pending.length > 0 };
}
