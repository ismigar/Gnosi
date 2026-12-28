import { normalizeMailQuotes, quoteHtml } from '../../mailQuotes';
import type { mailSchema, MailEditor } from './mailSchema';

type Block = typeof mailSchema.Block;
type PartialBlock = typeof mailSchema.PartialBlock;


interface MailHtmlParser {
    tryParseHTMLToBlocks(html: string): PartialBlock[];
}

/**
 * BlockNote flattens a whole blockquote into one inline block on import.
 * Use its editable first line as the quote head and nest the remaining blocks.
 */
export function parseMailHtml(editor: MailHtmlParser, html: string): PartialBlock[] {
    if (!/<(?:blockquote|hr)\b|divRplyFwdMsg/i.test(html)) return editor.tryParseHTMLToBlocks(html);
    const template = document.createElement('template');
    template.innerHTML = html;
    const root = template.content;
    normalizeMailQuotes(root);
    const parse = (parent: Element | DocumentFragment, depth: number): PartialBlock[] => {
        const blocks: PartialBlock[] = [];
        const range = parent.ownerDocument.createRange();
        range.selectNodeContents(parent);
        const appendRegion = () => {
            const container = parent.ownerDocument.createElement('div');
            container.append(range.cloneContents());
            if (container.textContent.trim() || container.querySelector('p,br,img,hr,table,video,audio')) {
                blocks.push(...editor.tryParseHTMLToBlocks(container.innerHTML));
            }
        };
        if (depth < 32) {
            for (const quote of parent.querySelectorAll('blockquote')) {
                const enclosing = quote.parentElement?.closest('blockquote') ?? null;
                if (enclosing !== (depth ? parent : null)) continue;
                range.setEndBefore(quote);
                appendRegion();
                const children = parse(quote, depth + 1);
                const first = children[0];
                const head = first?.type === 'paragraph' ? first.content : [];
                if (first?.type === 'paragraph') children.splice(0, 1, ...(first.children ?? []));
                blocks.push({ type: 'quote', content: head, children });
                range.selectNodeContents(parent);
                range.setStartAfter(quote);
            }
        }
        appendRegion();
        return blocks;
    };
    return parse(root, 0);
}

/** Batch ordinary siblings so that BlockNote still handles consecutive list items. */
export function exportMailHtml(editor: Pick<MailEditor, 'blocksToHTMLLossy' | 'document'>): string {
    function render(blocks: Block[], depth: number): string {
        const output: string[] = [];
        let ordinary: Block[] = [];
        const flush = () => {
            if (ordinary.length) output.push(editor.blocksToHTMLLossy(ordinary));
            ordinary = [];
        };
        for (const block of blocks) {
            if (block.type !== 'quote') {
                ordinary.push(block);
                continue;
            }
            flush();
            const header = editor.blocksToHTMLLossy([{ type: 'paragraph', content: block.content }]);
            output.push(quoteHtml(header + render(block.children, depth + 1), depth));
        }
        flush();
        return output.join('');
    }
    return render(editor.document, 0);
}


export function blockHasContent(block: Readonly<{ readonly content?: unknown }>): boolean {
    const { content } = block;
    if (Array.isArray(content)) return content.length > 0;
    return content !== null && content !== undefined && content !== '';
}
