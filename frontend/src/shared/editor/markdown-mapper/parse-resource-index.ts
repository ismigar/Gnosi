import type { MarkdownBlock } from './model';
import { parseInlineFromMarkdown } from './parse-plain';

type IndexLine =
    | { type: 'heading'; level: number; text: string }
    | { type: 'resource_index_idea'; ordinal: string; text: string; children: string[] };

// Unrecognized hand-authored layouts keep their original, lossless preview.
function outlineLines(markdown: string): IndexLine[] | null {
    const lines: IndexLine[] = [];
    let parent: Extract<IndexLine, { type: 'resource_index_idea' }> | undefined;
    for (const line of markdown.split('\n').slice(1, -1)) {
        if (line.trim() === '') continue;
        const heading = /^(#{1,6}) (.+)$/u.exec(line);
        const idea = /^(\d+)\\?\. (.+)$/u.exec(line);
        const child = /^( +)- (.+)$/u.exec(line);
        if (heading?.[1] && heading[2]) {
            parent = undefined;
            lines.push({ type: 'heading', level: heading[1].length, text: heading[2] });
        } else if (idea?.[1] && idea[2]) {
            parent = { type: 'resource_index_idea', ordinal: idea[1], text: idea[2], children: [] };
            lines.push(parent);
        } else if (parent && child?.[1]?.length === parent.ordinal.length + 2 && child[2]) {
            parent.children.push(child[2]);
        } else return null;
    }
    return lines.length > 0 ? lines : null;
}

export async function makeResourceIndexBlock(markdown: string, editor: unknown): Promise<MarkdownBlock> {
    const lines = outlineLines(markdown);
    if (!lines) return { type: 'resource_index', props: { markdown } };
    const children = await Promise.all(lines.map(async (line): Promise<MarkdownBlock> => {
        const content = await parseInlineFromMarkdown(line.text, editor);
        if (line.type === 'heading') return { type: 'heading', props: { level: line.level }, content };
        return {
            type: 'resource_index_idea', props: { ordinal: line.ordinal }, content,
            children: await Promise.all(line.children.map(async text => ({
                type: 'bulletListItem', content: await parseInlineFromMarkdown(text, editor),
            }))),
        };
    }));
    return { type: 'resource_index', props: { markdown, nativeOutline: true }, children };
}
