import type { TFunction } from 'i18next';

const reasons: Readonly<Record<string, string>> = {
    unavailable: 'The PDF is unavailable.',
    page: 'The cited page is outside this PDF.',
    geometry: 'The PDF did not provide usable highlight coordinates.',
    missing: 'The full quotation was not found in the page text.',
    ambiguous: 'The quotation occurs more than once and the context does not distinguish it.',
    ocr_unavailable: 'This page needs optical character recognition (OCR), but Tesseract is unavailable.',
    ocr_timeout: 'OCR timed out while reading the image.',
    ocr_failed: 'OCR failed while reading the page image.',
    ocr_empty: 'OCR detected no words in the page image.',
    ocr_missing: 'OCR read the image but could not find the full quotation as consecutive words.',
    ocr_ambiguous: 'OCR found several matches in the image and the context does not distinguish them.',
    ocr_geometry: 'OCR found the quotation but could not locate every word for highlighting.',
};

export function pdfCheckReason(reason: string, t: TFunction): string | undefined {
    const code = /\[pdf:([a-z_]+)\]/u.exec(reason)?.[1];
    if (!code || !Object.hasOwn(reasons, code)) return undefined;
    return t(`llm_wiki.pdf_check_${code}`, { defaultValue: reasons[code] });
}
