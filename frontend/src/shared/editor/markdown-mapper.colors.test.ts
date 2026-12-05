import { BlockNoteEditor } from '@blocknote/core';
import { describe, expect, it } from 'vitest';

import { richMarkdownToBlocks } from './markdown-mapper';
import { normalizeBlockNoteColor } from './markdown-mapper/colors';

describe('BlockNote color normalization', () => {
    it('maps Notion light background rgb() values to BlockNote named tokens', () => {
        expect(normalizeBlockNoteColor('rgb(231, 243, 248)')).toBe('blue');
        expect(normalizeBlockNoteColor('rgb(251, 236, 221)')).toBe('orange');
        expect(normalizeBlockNoteColor('rgb(246, 243, 249)')).toBe('purple');
        expect(normalizeBlockNoteColor('rgb(251, 243, 219)')).toBe('yellow');
        expect(normalizeBlockNoteColor('rgb(241, 241, 239)')).toBe('gray');
        expect(normalizeBlockNoteColor('rgb(237, 243, 236)')).toBe('green');
        expect(normalizeBlockNoteColor('rgb(253, 235, 236)')).toBe('red');
        expect(normalizeBlockNoteColor('rgb(244, 238, 238)')).toBe('brown');
        expect(normalizeBlockNoteColor('rgb(250, 241, 245)')).toBe('pink');
    });

    it('preserves named tokens and maps hex/rgba/arbitrary colors cleanly', () => {
        expect(normalizeBlockNoteColor('blue')).toBe('blue');
        expect(normalizeBlockNoteColor('default')).toBe('default');
        expect(normalizeBlockNoteColor('grey')).toBe('gray');
        expect(normalizeBlockNoteColor('transparent')).toBe('default');
        expect(normalizeBlockNoteColor('rgba(231, 243, 248, 0)')).toBe('default');
        expect(normalizeBlockNoteColor('#ddebf1')).toBe('blue');
        expect(normalizeBlockNoteColor('#0b6e99')).toBe('blue');
        expect(normalizeBlockNoteColor('#22c55e')).toBe('green');
        expect(normalizeBlockNoteColor('#cccccc')).toBe('gray');
    });

    it('promotes full-heading span rgb() backgrounds to full-width block backgrounds and keeps partial highlights inline', async () => {
        const editor = BlockNoteEditor.create();
        const markdown = [
            '# <span style="background-color: rgb(231, 243, 248);">📥 Safata d’entrada</span>',
            '',
            '# <span style="background-color: rgb(251, 236, 221);">✅ Accionables</span>',
            '',
            '# <span style="background-color: rgb(251, 243, 219);">📦 Recursos</span> pendents',
        ].join('\n');

        const blocks = await richMarkdownToBlocks(markdown, editor);
        expect(blocks).toHaveLength(3);
        expect(blocks[0]).toMatchObject({
            type: 'heading',
            props: { level: 1, backgroundColor: 'blue' },
            content: [
                {
                    type: 'text',
                    text: '📥 Safata d’entrada',
                    styles: {},
                },
            ],
        });
        expect(blocks[1]).toMatchObject({
            type: 'heading',
            props: { level: 1, backgroundColor: 'orange' },
            content: [
                {
                    type: 'text',
                    text: '✅ Accionables',
                    styles: {},
                },
            ],
        });
        expect(blocks[2]).toMatchObject({
            type: 'heading',
            props: { level: 1, backgroundColor: 'default' },
            content: [
                {
                    type: 'text',
                    text: '📦 Recursos',
                    styles: { backgroundColor: 'yellow' },
                },
                {
                    type: 'text',
                    text: ' pendents',
                    styles: {},
                },
            ],
        });
    });

    it('normalizes rgb() colors on styled div block wrappers and nested table cells', async () => {
        const blocks = await richMarkdownToBlocks(
            '<div style="background-color: rgb(246, 243, 249); color: #6940a5;"># Bloc</div>',
            {
                tryParseMarkdownToBlocks: () => Promise.resolve([
                    {
                        type: 'heading',
                        props: { level: 1 },
                        content: [{ type: 'text', text: 'Bloc', styles: {} }],
                        children: [
                            {
                                type: 'table',
                                content: {
                                    type: 'tableContent',
                                    rows: [
                                        {
                                            cells: [
                                                {
                                                    type: 'tableCell',
                                                    props: { backgroundColor: 'rgb(251, 243, 219)' },
                                                    content: [
                                                        {
                                                            type: 'text',
                                                            text: 'Cel·la',
                                                            styles: { backgroundColor: 'rgb(237, 243, 236)' },
                                                        },
                                                    ],
                                                },
                                            ],
                                        },
                                    ],
                                },
                            },
                        ],
                    },
                ]),
            },
        );

        expect(blocks[0]).toMatchObject({
            type: 'heading',
            props: {
                level: 1,
                backgroundColor: 'purple',
                textColor: 'purple',
            },
            children: [
                {
                    type: 'table',
                    content: {
                        type: 'tableContent',
                        rows: [
                            {
                                cells: [
                                    {
                                        type: 'tableCell',
                                        props: { backgroundColor: 'yellow' },
                                        content: [
                                            {
                                                type: 'text',
                                                text: 'Cel·la',
                                                styles: { backgroundColor: 'green' },
                                            },
                                        ],
                                    },
                                ],
                            },
                        ],
                    },
                },
            ],
        });
    });
});
