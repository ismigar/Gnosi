import { ExternalLink } from 'lucide-react';
import { reportedPdfUrl } from './literaturePdf';
import type { LiteratureWorkView, Translate } from './literatureTypes';

export function ResultPdfLink({ work, t }: { readonly work: LiteratureWorkView; readonly t: Translate }) {
  const url = reportedPdfUrl(work);
  if (!url) return null;
  return <a className="btn-gnosi btn-gnosi-secondary" href={url} target="_blank" rel="noopener noreferrer">
    <ExternalLink size={14} aria-hidden="true" /> {t('literature.result.pdf_open')}
  </a>;
}
