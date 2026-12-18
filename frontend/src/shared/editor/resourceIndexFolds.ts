// Gnosi displays managed resource-index branches as disclosures, while
// the stored note remains an ordinary, portable Markdown outline.
const RESOURCE_INDEX_START = /^<!-- gnosi:llm-wiki:start (resource:[^\s]+) -->$/u;
const LIST_ROOT = /^(\d+)(?:\\)?\. (\[\[.+)$/u;
const SUBNOTE = /^( +)(- \[\[.+)$/u;
const FENCE = /^ {0,3}(`{3,}|~{3,})(.*)$/u;

export function projectResourceIndexFolds(markdown: string): string {
    if (!markdown.includes('<!-- gnosi:llm-wiki:start resource:')) return markdown;
    const lines = markdown.split(/\r?\n/u);
    const output: string[] = [];
    let resource = '';
    let code: string | undefined;
    for (let i = 0; i < lines.length; i += 1) {
        const line = lines[i] ?? '';
        const fence = FENCE.exec(line);
        if (code) {
            const marker = fence?.[1];
            if (marker && marker[0] === code[0] && marker.length >= code.length
                && !fence?.[2]?.trim()) code = undefined;
        } else if (fence?.[1]) {
            if (fence[1][0] !== '`' || !fence[2]?.includes('`')) code = fence[1];
        } else {
            const start = RESOURCE_INDEX_START.exec(line)?.[1];
            if (start) resource = start;
            else if (resource && line === `<!-- gnosi:llm-wiki:end ${resource} -->`) resource = '';
            else if (resource) {
                const root = LIST_ROOT.exec(line);
                const number = root?.[1];
                const title = root?.[2];
                if (number && title) {
                    const children: string[] = [];
                    const indent = number.length + 2;
                    let end = i + 1;
                    while (end < lines.length) {
                        const sub = SUBNOTE.exec(lines[end] ?? '');
                        if (sub?.[1]?.length !== indent || !sub[2]) break;
                        children.push(sub[2]);
                        end += 1;
                    }
                    if (children.length) {
                        if (output.at(-1)?.trim()) output.push('');
                        output.push(`:::toggle{closed} ${number}\\. ${title}`,
                            ...children.map(child => `  ${child}`), ':::', '');
                        i = end - 1;
                        continue;
                    }
                }
            }
        }
        output.push(line);
    }
    return output.join('\n');
}

/** The visual editor keeps the generated block byte-for-byte when saving. */
export function readFoldableResourceIndex(lines: readonly string[], index: number) {
    const key = RESOURCE_INDEX_START.exec(lines[index] ?? '')?.[1];
    if (!key) return null;
    const endLine = `<!-- gnosi:llm-wiki:end ${key} -->`;
    let code: string | undefined;
    for (let cursor = index + 1; cursor < lines.length; cursor += 1) {
        const line = lines[cursor] ?? '';
        const fence = FENCE.exec(line);
        if (code) {
            const marker = fence?.[1];
            if (marker && marker[0] === code[0] && marker.length >= code.length
                && !fence?.[2]?.trim()) code = undefined;
        } else if (fence?.[1] && (fence[1][0] !== '`' || !fence[2]?.includes('`'))) {
            code = fence[1];
        } else if (RESOURCE_INDEX_START.test(line)) {
            return null;
        } else if (line === endLine) {
            const markdown = lines.slice(index, cursor + 1).join('\n');
            return projectResourceIndexFolds(markdown) === markdown
                ? null : { markdown, nextIndex: cursor + 1 };
        }
    }
    return null;
}
