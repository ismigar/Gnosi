import { downloadLiteratureResultPdf } from '../../../shared/api/literature-specialized';
import { attachLiteraturePdf, LiteraturePdfError, literaturePdfFilename } from './literaturePdf';
import type { LiteratureWorkView } from './literatureTypes';

/** Use the server-validated saved result, never an arbitrary URL supplied by the UI. */
export function attachSavedLiteraturePdf(searchId: string, work: LiteratureWorkView) {
  return attachLiteraturePdf(work, async () => {
    try {
      const blob = await downloadLiteratureResultPdf(searchId, work.id);
      return new File([blob], literaturePdfFilename(work.title), { type: 'application/pdf' });
    } catch {
      throw new LiteraturePdfError('unavailable');
    }
  });
}
