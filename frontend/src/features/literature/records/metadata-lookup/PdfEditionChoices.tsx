import { useEffect, useId, useRef } from 'react';
import { useTranslation } from 'react-i18next';

import type { PdfEditionCandidate } from '../../../../shared/api/resource-lookup';
import { metadataDisplayText } from './metadataLookupModel';

interface PdfEditionChoicesProps {
    readonly candidates: readonly PdfEditionCandidate[];
    readonly onChoose: (edition?: PdfEditionCandidate) => void;
}

export function PdfEditionChoices({ candidates, onChoose }: PdfEditionChoicesProps) {
    const { t } = useTranslation();
    const headingId = useId();
    const headingRef = useRef<HTMLHeadingElement>(null);
    useEffect(() => { headingRef.current?.focus(); }, []);

    return (
        <section aria-labelledby={headingId} className="min-h-0 overflow-y-auto px-4 py-3">
            <h2 className="mb-2 text-sm font-semibold text-[var(--text-primary)]" id={headingId} ref={headingRef} tabIndex={-1}>
                {t('metadata_lookup.choose_edition', { defaultValue: 'Choose the edition of your PDF' })}
            </h2>
            <ul className="space-y-2">
                {candidates.map((edition) => {
                    const metadata = edition.suggested;
                    const title = metadataDisplayText(metadata.Title);
                    const lines = [
                        metadataDisplayText(metadata.Authors ?? metadata['Autoría']),
                        [metadata.Editorial, metadata.Any, metadata.Idioma, metadata.Suport].map(metadataDisplayText).filter(Boolean).join(' · '),
                        metadata.ISBN ? `ISBN ${metadataDisplayText(metadata.ISBN)}` : edition.id.replace('/books/', ''),
                    ].filter(Boolean);
                    return (
                        <li key={edition.id}>
                            <button
                                className="w-full rounded-md border border-[var(--border-secondary)] p-2 text-left hover:bg-[var(--bg-hover)] focus-visible:outline-[var(--gnosi-primary)]"
                                onClick={() => { onChoose(edition); }}
                                type="button"
                            >
                                <span className="block text-sm font-medium text-[var(--text-primary)]">{title}</span>
                                {lines.map((line, index) => (
                                    <span className="block text-xs text-[var(--text-secondary)]" key={`${String(index)}-${line}`}>{line}</span>
                                ))}
                            </button>
                        </li>
                    );
                })}
            </ul>
            <button
                className="mt-2 rounded-md px-2 py-1.5 text-sm text-[var(--text-secondary)] hover:bg-[var(--bg-hover)]"
                onClick={() => { onChoose(); }}
                type="button"
            >
                {t('metadata_lookup.use_pdf_details', { defaultValue: 'Use the PDF details' })}
            </button>
        </section>
    );
}
