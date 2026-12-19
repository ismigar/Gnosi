import { act } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { mountTestComponent } from '../../../tests/mount-react';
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
    it('renders a separate keyboard-focusable toggle next to a normal-sized note label', () => {
        const md = [
            '<!-- gnosi:llm-wiki:start resource:source:record -->',
            '3. [[before|Idea anterior]]',
            '4. [[main|Idea principal]]',
            '   - [[child|Subnota]] (pendent de validació)',
            '5. [[single|Idea sense subnotes]]',
            '<!-- gnosi:llm-wiki:end resource:source:record -->',
        ].join('\n');
        const html = renderToStaticMarkup(<VaultMarkdown md={md} />);
        expect(html).toContain('gnosi-index-branch__label');
        expect(html).not.toContain('text-2xl');
        expect(html).not.toContain('<h1');
        const view = mountTestComponent(<VaultMarkdown md={md} />);
        const button = view.container.querySelector<HTMLButtonElement>('.gnosi-index-branch__button');
        const content = view.container.querySelector<HTMLElement>('.gnosi-index-branch__children');
        if (!button || !content) throw new Error('Missing index fold controls');
        expect(view.container.querySelectorAll('.gnosi-index-branch__button')).toHaveLength(1);
        const branchList = button.closest('ol');
        expect(branchList?.start).toBe(4);
        expect(branchList?.className).toBe(view.container.querySelector('ol[start="3"]')?.className);
        expect(branchList?.className).toBe(view.container.querySelector('ol[start="5"]')?.className);
        expect(branchList?.querySelector('li')).not.toBeNull();
        expect(branchList?.querySelector('.gnosi-index-branch__label')?.textContent).toBe('Idea principal');
        expect(button.tagName).toBe('BUTTON');
        expect(button.textContent).toBe('');
        expect(button.title).toBe('editor.index_show_subnotes');
        expect(button.getAttribute('aria-label')).toBe(button.title);
        expect(button.getAttribute('aria-controls')).toBe(content.id);
        expect(button.getAttribute('aria-expanded')).toBe('false');
        expect(content.hidden).toBe(true);
        act(() => { button.focus(); button.click(); });
        expect(document.activeElement).toBe(button);
        expect(button.getAttribute('aria-expanded')).toBe('true');
        expect(button.title).toBe('editor.index_hide_subnotes');
        expect(content.hidden).toBe(false);
        expect(content.textContent).toContain('Subnota (pendent de validació)');
        act(() => { button.click(); });
        expect(content.hidden).toBe(true);
        expect(view.container.textContent).toContain('Idea sense subnotes');
        view.unmount();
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
    it('renders Markdown list items with nested sub-items as collapsible disclosures while keeping flat items plain', () => {
        const md = [
            '1. Parent idea',
            '   - Child one',
            '   - Child two',
            '     - Grandchild',
            '2. Flat item',
        ].join('\n');
        const view = mountTestComponent(<VaultMarkdown md={md} />);
        const disclosures = view.container.querySelectorAll<HTMLDetailsElement>('details.vault-markdown-list-toggle');
        expect(disclosures).toHaveLength(2);
        expect(disclosures[0]?.open).toBe(false);
        expect(disclosures[1]?.open).toBe(false);
        expect(disclosures[0]?.querySelector('.vault-markdown-list-toggle__summary')?.textContent).toContain('Parent idea');
        expect(disclosures[0]?.querySelector('.vault-markdown-list-toggle__children')?.textContent).toContain('Child one');
        expect(disclosures[1]?.querySelector('.vault-markdown-list-toggle__summary')?.textContent).toContain('Child two');
        expect(disclosures[1]?.querySelector('.vault-markdown-list-toggle__children')?.textContent).toContain('Grandchild');

        const flatItem = Array.from(view.container.querySelectorAll('li')).find(
            (li) => li.textContent === 'Flat item',
        );
        expect(flatItem).toBeDefined();
        expect(flatItem?.querySelector('details')).toBeNull();
        expect(flatItem?.classList.contains('vault-markdown-list-item--collapsible')).toBe(false);
        view.unmount();
    });
});
