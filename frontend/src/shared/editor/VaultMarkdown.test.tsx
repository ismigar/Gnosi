import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it, vi } from 'vitest';

import { VaultMarkdown } from './VaultMarkdown';


vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string) => fallback ?? key,
    }),
}));

describe('VaultMarkdown', () => {
    it('hides other internal HTML comments while retaining literal comments in code', () => {
        const html = renderToStaticMarkup(<VaultMarkdown md={'<!-- gnosi-view:def hidden -->\nVisible text\n<!-- another hidden marker -->\n\n```html\n<!-- literal example -->\n```'} />);
        expect(html).toContain('Visible text');
        expect(html).toContain('literal example');
        expect(html).not.toContain('gnosi-view:def');
        expect(html).not.toContain('another hidden marker');
    });
    it('hides processing boundary comments while preserving the visible Markdown and links', () => {
        const md = '<!-- gnosi:llm-wiki:start resource:source:record -->\n1. [[note|A note]]\n<!-- gnosi:llm-wiki:end resource:source:record -->';
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toContain('A note');
        expect(html).not.toContain('gnosi:llm-wiki');
        expect(md).toContain('<!-- gnosi:llm-wiki:start');
    });
    it('renders custom toggle fences as interactive disclosure sections', () => {
        const html = renderToStaticMarkup(
            <VaultMarkdown
                md={':::toggle-heading{level=1} Planificació\n## Tasques\n:::'}
            />,
        );

        expect(html).toContain('<details');
        expect(html).toContain('Planificació');
        expect(html).toContain('<h2');
        expect(html).toContain('Tasques');
        expect(html).not.toContain('toggle-heading');
    });
    it('renders headings containing styled spans with br without breaking into raw markdown links', () => {
        const md = '# <span style="background-color: rgb(246, 243, 249);">📖 Cervell digital<br></span> Notes pendents de processar.';
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toContain('<h1');
        expect(html).toContain('Cervell digital');
        expect(html).toContain('Notes pendents de processar.');
        expect(html).not.toContain('gnosi-style:');
        expect(html).not.toContain('](gnosi');
    });
    it('normalizes wikilink aliases with leading pipes and adjacent text after styled spans', () => {
        const md = '[[page-id|| CV | Ismael García Fernández]] and <span style="color: red;">Tag</span>Adjacent text';
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toContain('CV | Ismael García Fernández');
        expect(html).not.toContain('| CV');
        expect(html).toContain('Tag</span> Adjacent text');
    });
    it('renders heading subtitles after background-highlighted spans without <br> as a paragraph below', () => {
        const md = '# <span style="background-color: rgb(251, 243, 219);">📦 Recursos</span>Recursos pendents de processar';
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toMatch(/<h1[^>]*>.*📦 Recursos.*<\/h1>\s*<p>Recursos pendents de processar<\/p>/);
    });
    it('maps heading span rgb() and block div backgrounds to theme-aware highlight tokens', () => {
        const md = [
            '# <span style="background-color: rgb(231, 243, 248);">📥 Safata d’entrada</span>',
            '',
            '<div style="background-color: orange;"># ✅ Accionables</div>',
        ].join('\n');
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toContain('data-gnosi-highlight="blue"');
        expect(html).toContain('background-color:var(--gnosi-highlight-blue-bg)');
        expect(html).toContain('data-gnosi-highlight="orange"');
        expect(html).toContain('background-color:var(--gnosi-highlight-orange-bg)');
    });
});
