import { describe, expect, it } from 'vitest';
import { mountTestComponent } from '../../../../../tests/mount-react';
import { ResourceIndexBlock } from './ResourceIndexBlock';
import { createBlockSpecs } from './blockSpecs';

const outline = [
    '<!-- gnosi:llm-wiki:start resource:source:page -->',
    '## Apartat',
    '',
    '1. [[primary|Idea]]',
    '   - [[child|Suport]]',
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
