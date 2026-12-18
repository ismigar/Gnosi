import { act } from 'react';
import { expect, it } from 'vitest';
import { container, mount, state } from './pageEditor.test-harness';

it('gives URL lists and files room to grow without overlapping the next field', async () => {
    await mount({ view: true,
        initialMetadata: { title: 'Fixture', table_id: 'table', Website: ['https://example.test/a', 'https://example.test/b'] },
        allTables: [{ id: 'table', properties: [
            { name: 'Website', type: 'url' },
            { name: 'Files', type: 'files' },
            { name: 'Reference', type: 'text' },
        ] }],
    });
    act(() => { state().setIsPropertiesOpen(true); });
    const urls = container.querySelector('[data-prop-value="Website"]');
    const files = container.querySelector('[data-prop-value="Files"]');
    const reference = container.querySelector('[data-prop-value="Reference"]');
    expect(urls?.querySelectorAll('a')).toHaveLength(2);
    expect(urls?.classList.contains('min-h-[2rem]')).toBe(true);
    expect(files?.className).toBe(urls?.className);
    expect(reference?.classList.contains('h-8')).toBe(true);
});
