import { BlockNoteEditor } from '@blocknote/core';
import { describe, expect, it } from 'vitest';
import { blocksToRichMarkdown, richMarkdownToBlocks } from './markdown-mapper';
import { projectResourceIndexFolds, readFoldableResourceIndex } from './resourceIndexFolds';
import { parseVaultMarkdownBlocks } from './vaultMarkdownBlocks';

const start = '<!-- gnosi:llm-wiki:start resource:source:record -->';
const end = '<!-- gnosi:llm-wiki:end resource:source:record -->';
const citation = '[p. 10](gnosi-cite:?table=source&res=record&page=10)';
const outline = [
    start, '## Capítol', '### Apartat', '',
    '9. [[standalone|Sense subnotes]]',
    '10. [[primary|Idea {principal}]] (pendent de validació)',
    `    - [[support|Idea complementària]] · ${citation} (pendent de validació)`,
    '    - [[other|Segona idea]]',
    '11. [[leaf|Sense subnotes]]',
    end,
].join('\n');

describe('managed resource index folds', () => {
    it('only folds parents and preserves headings, note links, citation, and pending labels', () => {
        const projected = projectResourceIndexFolds(outline);
        const blocks = parseVaultMarkdownBlocks(projected);
        const [fold] = blocks.filter(b => b.type === 'toggle');
        expect(blocks.filter(b => b.type === 'toggle')).toHaveLength(1);
        expect(fold).toMatchObject({
            initiallyClosed: true, label: '10\\. [[primary|Idea {principal}]] (pendent de validació)',
        });
        const children = (fold as { children?: readonly { content?: string }[] } | undefined)?.children;
        expect(children?.[0]?.content).toContain(citation);
        expect(projected).toContain('## Capítol\n### Apartat');
        expect(projected).toContain('11. [[leaf|Sense subnotes]]');

    });

    it('round-trips through the native editor mapper without storing index toggles', async () => {
        const parsed = await richMarkdownToBlocks(outline, BlockNoteEditor.create());
        const index = parsed.find(block => block !== null && typeof block === 'object'
            && 'type' in block && block.type === 'resource_index');
        const props = index && typeof index === 'object' && 'props' in index
            ? index.props as { markdown?: string } : undefined;
        expect(props?.markdown).toContain(outline.split('\n')[4] ?? '');
        const saved = blocksToRichMarkdown(parsed);
        expect(saved).toContain(start);
        expect(saved).toContain(end);
        expect(saved).toContain(citation);
        expect(saved).not.toContain(':::toggle');
        expect(saved).toContain('    - [[support|Idea complementària]]');
    });

    it('preserves the original of an unsupported custom outline instead of discarding content', async () => {
        const custom = [start, '1. [[root]]', '   - [[child]]', '> Nota afegida', end].join('\n');
        const parsed = await richMarkdownToBlocks(custom, BlockNoteEditor.create());
        expect(parsed).toHaveLength(1);
        expect(parsed[0]).toMatchObject({ type: 'resource_index' });
        expect(blocksToRichMarkdown(parsed)).toContain('> Nota afegida');
    });

    it('does not fold ordinary nested lists, examples, or notes outside the index', () => {
        const plain = '1. [[root]]\n   - [[child]]';
        const md = ['````md', start, plain, end, '````', plain,
            '<!-- gnosi:llm-wiki:start note:other -->', plain,
            '<!-- gnosi:llm-wiki:end note:other -->'].join('\n');
        expect(projectResourceIndexFolds(md)).toBe(md);
        expect(readFoldableResourceIndex([start, '1. [[root]]'], 0)).toBeNull();
    });
});
