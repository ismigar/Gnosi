import { describe, expect, it, vi } from 'vitest';
import { BlockNoteEditor, type PartialBlock } from '@blocknote/core';

import { plainQuotedBody } from '../../mailQuotes';
import { blockHasContent, exportMailHtml, parseMailHtml } from './mailBlockNoteAdapter';


describe('mailBlockNoteAdapter', () => {
    it('recognizes empty and populated BlockNote content shapes', () => {
        expect(blockHasContent({ content: [] })).toBe(false);
        expect(blockHasContent({ content: [{ text: 'Hello' }] })).toBe(true);
        expect(blockHasContent({ content: { rows: [] } })).toBe(true);
        expect(blockHasContent({})).toBe(false);
    });

    it('returns parsed HTML blocks through the typed third-party boundary', () => {
        const blocks: PartialBlock[] = [
            { type: 'paragraph', content: [{ type: 'text', text: 'Hello', styles: {} }] },
        ];
        const tryParseHTMLToBlocks = vi.fn(() => blocks);
        const editor = { tryParseHTMLToBlocks };

        expect(parseMailHtml(editor, '<p>Hello</p>')).toHaveLength(1);
        expect(tryParseHTMLToBlocks).toHaveBeenCalledWith('<p>Hello</p>');
    });

    it('aligns direct text and divs that become paragraphs without stripping inline spaces', () => {
        const editor = BlockNoteEditor.create();
        const body = '<blockquote><p><strong>From:</strong> A<br><strong>Subject:</strong> Hello</p>'
            + '&nbsp; First<br>&nbsp; Next<div>&nbsp; <em>Other</em> words</div>'
            + '<span>&nbsp; After the div</span><p><span>&nbsp; Last paragraph</span></p></blockquote>';
        editor.replaceBlocks(editor.document, parseMailHtml(editor, body));
        const doc = new DOMParser().parseFromString(exportMailHtml(editor), 'text/html');
        const paragraphs = [...doc.querySelectorAll('blockquote p')];
        expect(paragraphs[0]?.textContent).toBe('From: ASubject: Hello');
        expect(paragraphs[1]?.textContent).toBe('FirstNext');
        expect(paragraphs[2]?.textContent).toMatch(/^Other words\s+After the div$/);
        expect(paragraphs[3]?.textContent).toBe('Last paragraph');
    });

    it('aligns paragraphs that resume at an outer quotation level', () => {
        const editor = BlockNoteEditor.create();
        const body = plainQuotedBody(' A\n&gt;   B\n\u00a0 C');
        editor.replaceBlocks(editor.document, parseMailHtml(editor, `<blockquote><p>Header</p>${body}</blockquote>`));
        const doc = new DOMParser().parseFromString(exportMailHtml(editor), 'text/html');
        expect([...doc.querySelectorAll('blockquote p')].map(p => p.textContent)).toEqual(['Header', 'A', 'B', 'C']);
    });

    it('reopens a legacy draft with editable nested replies and serializes each level once', () => {
        const original = '<p>My response</p><p><strong>From:</strong> A &lt;a@example.org&gt; &nbsp;|&nbsp; '
            + '<strong>Date:</strong> Today &nbsp;|&nbsp; <strong>Subject:</strong> Plans | Update</p><hr>'
            + '<p>&nbsp; First <em>two words</em><br>&nbsp; Next</p><div id="divRplyFwdMsg">Previous</div><div>Details'
            + '<blockquote><p><strong>&nbsp; Nested</strong> text</p><p><a href="https://example.org">Link</a></p></blockquote></div>';
        const roundTrip = (html: string) => {
            const editor = BlockNoteEditor.create();
            editor.replaceBlocks(editor.document, parseMailHtml(editor, html));
            return exportMailHtml(editor);
        };
        const doc = new DOMParser().parseFromString(roundTrip(roundTrip(original)), 'text/html');
        const quotes = [...doc.querySelectorAll('blockquote')];
        expect(quotes).toHaveLength(3);
        expect(new Set(quotes.map(quote => quote.style.borderLeftColor)).size).toBe(3);
        expect(doc.body.firstElementChild?.textContent).toBe('My response');
        expect(doc.querySelector('blockquote > p')?.querySelectorAll('br')).toHaveLength(2);
        expect(doc.querySelector('blockquote > p')?.getAttribute('style')).toContain('8px');
        expect(doc.querySelector('blockquote > p + p')?.textContent).toBe('First two wordsNext');
        expect(quotes[2]?.firstElementChild?.textContent).toBe('Nested text');
        expect(doc.body.textContent).toContain('Plans | Update');
        expect(doc.body.textContent.match(/Details/g)).toHaveLength(1);
        expect(doc.querySelector('blockquote blockquote blockquote a')?.getAttribute('href')).toBe('https://example.org');
    });
});
