// Expose every sentence, including background and long explanations. Keep
// the original spaces within each span so a label always maps to a source slice.
export function articleOutline(text: string) {
    const sentences = new Intl.Segmenter(undefined, { granularity: 'sentence' });
    const lines: string[] = [];
    const context = text.split(/\r?\n/u).map(paragraph =>
        Array.from(sentences.segment(paragraph), ({ segment }) => {
            const sentence = segment.trim();
            const spans: string[] = [];
            let start = 0;
            for (const match of sentence.matchAll(/[,;:—]\s+/gu)) {
                const end = match.index + 1;
                const span = sentence.slice(start, end);
                if (span.split(/\s+/u).length < 8 || (span.match(/["«»“”]/gu)?.length ?? 0) % 2) continue;
                const rest = sentence.slice(match.index + match[0].length);
                if (rest.split(/\s+/u, 8).length < 8) break;
                // Keep short appositives attached to the claim they identify.
                if (span.endsWith(',') && /^(?:el|la|els|les|los|las|le|the|un|una|une|an?)\s+[^,;:]{1,60}[,;:]/iu.test(rest)
                    && (rest.split(/[,;:]/u, 1)[0] ?? '').split(/\s+/u).length <= 4) continue;
                spans.push(span);
                start = match.index + match[0].length;
            }
            spans.push(sentence.slice(start));
            return spans.map(span => 'S' + String(lines.push(span)) + ' ' + span).join('\n');
        }).join('\n'),
    ).join('\n\n');
    return { context, lines };
}
