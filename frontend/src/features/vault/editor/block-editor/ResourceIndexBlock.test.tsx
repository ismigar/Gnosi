import { BlockNoteEditor } from '@blocknote/core';
import { createEditorSchema } from './schema';
import { blocksToRichMarkdown, richMarkdownToBlocks } from '../../../../shared/editor/markdown-mapper';
import type { VaultEditorContextValue } from '../../../../shared/editor/VaultEditorContext';
import { describe, expect, it } from 'vitest';
import { mountTestComponent } from '../../../../../tests/mount-react';
import { ResourceIndexBlock } from './ResourceIndexBlock';
import { createBlockSpecs } from './blockSpecs';

const outline = [
    '<!-- gnosi:llm-wiki:start resource:source:page -->',
    '## Apartat',
    '',
    '1. [[primary|Idea]]',
    '   - [[child|Suport]] · [p. 7](gnosi-cite:?table=source&res=page&page=7) (pendent de validació)',
    '<!-- gnosi:llm-wiki:end resource:source:page -->',
].join('\n');

describe('displaying a generated resource index', () => {
    it('does not use the editor’s blue node selection', () => {
        expect(createBlockSpecs().resource_index().implementation.meta?.selectable).toBe(false);
    });

    it('keeps the outline and disclosure without a second Markdown editor', () => {
        const view = mountTestComponent(<ResourceIndexBlock markdown={outline} />);
        try {
            expect(view.container.querySelector('h2')?.textContent).toBe('Apartat');
            expect(view.container.querySelectorAll('button')).toHaveLength(1);
            expect(view.container.querySelector('button')?.getAttribute('aria-expanded')).toBe('false');
            expect(view.container.querySelector('textarea')).toBeNull();
        } finally {
            view.unmount();
        }
    });
});


const context: VaultEditorContextValue = {
    allTables: [], idToTitle: {}, pageId: null, registry: { databases: [], tables: [], views: [] },
    onCreateRecord: null, onDeletePage: null, onEditSchema: null, onOpenParallel: null,
};

it('edits the index in the native editor and saves an ordinary Markdown outline', async () => {
    const editor = BlockNoteEditor.create({ schema: createEditorSchema(context) });
    const parsed = await richMarkdownToBlocks(outline, editor);
    editor.replaceBlocks(editor.document, parsed as Parameters<typeof editor.replaceBlocks>[1]);
    expect(blocksToRichMarkdown(editor.document)).toBe(outline);
    const [index] = editor.document;
    const idea = index?.children.find(block => block.type === 'resource_index_idea');
    const child = idea?.children[0];
    const heading = index?.children.find(block => block.type === 'heading');
    if (!idea || !child || !heading) throw new Error('Missing native index blocks');
    const host = document.createElement('div');
    document.body.appendChild(host);
    try {
        editor.mount(host);
        const toggle = host.querySelector<HTMLButtonElement>('.bn-toggle-button');
        expect(toggle?.closest('.bn-toggle-wrapper')?.getAttribute('data-show-children')).toBe('false');
        toggle?.click();
        expect(toggle?.closest('.bn-toggle-wrapper')?.getAttribute('data-show-children')).toBe('true');
        expect(host.querySelector('textarea')).toBeNull();

        editor.setTextCursorPosition(heading, 'end');
        editor.insertInlineContent(' revisat');
        editor.setTextCursorPosition(idea, 'end');
        editor.insertInlineContent(' · nota meva');
        editor.setTextCursorPosition(child, 'end');
        editor.insertInlineContent(' · aclariment');
        const saved = blocksToRichMarkdown(editor.document);
        expect(saved).toContain('## Apartat revisat');
        expect(saved).toContain('1. [[primary|Idea]] · nota meva');
        expect(saved).toContain('   - [[child|Suport]] · [p. 7](gnosi-cite:?table=source&res=page&page=7) (pendent de validació) · aclariment');
        expect(saved).toContain('<!-- gnosi:llm-wiki:end resource:source:page -->');
        expect(saved).not.toContain(':::toggle');

        const reopened = await richMarkdownToBlocks(saved, editor);
        editor.replaceBlocks(editor.document, reopened as Parameters<typeof editor.replaceBlocks>[1]);
        expect(blocksToRichMarkdown(editor.document)).toBe(saved);
    } finally {
        editor.unmount();
        host.remove();
    }
});
