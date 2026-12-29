import { blocksToRichMarkdown } from '../../../../shared/editor/markdown-mapper';

// Serialization can normalize line breaks and legacy markup. Bind the exact
// loaded Markdown to this editor and page, never to a filename alone.
interface ArticleSource {
    page: string;
    serialized: string;
    markdown: string;
    applied: boolean;
}
const sources = new WeakMap<object, ArticleSource>();

export function rememberArticle(editor: object, page: string, serialized: string, markdown: string, applied = false) {
    sources.set(editor, { page, serialized, markdown, applied });
}

export function articleMarkdown(editor: { readonly document: unknown }, page: string, forSave = false): string {
    const current = blocksToRichMarkdown(editor.document);
    const source = sources.get(editor);
    return source?.page === page && source.serialized === current && (!forSave || source.applied)
        ? source.markdown : current;
}
