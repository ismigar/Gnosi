import { useState } from 'react';
import { act } from 'react';
import { describe, expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import { UrlFieldEditor, UrlFieldValue } from './UrlField';
import { readUrlField } from './urlFieldValues';
import { coerceValueForField, serializeCellForClipboard } from './cellGridUtils';

vi.mock('react-i18next', () => ({
    useTranslation: () => ({ t: (key: string, vars?: { url?: string }) => vars?.url ? key + ': ' + vars.url : key }),
}));
const old = 'https://example.test/first';
const next = 'https://example.test/a,b?x=1';
const last = 'https://example.test/final.pdf';

function StatefulField({ onChange }: { onChange: (value: string | string[]) => void }) {
    const [value, setValue] = useState<string | string[]>(old);
    return <UrlFieldEditor value={value} field="Website" onChange={value => { setValue(value); onChange(value); return undefined; }} />;
}

describe('URL fields with multiple links', () => {
    it('adds and edits individual URLs, then removes only the chosen link', async () => {
        const onChange = vi.fn();
        const view = mountTestComponent(<StatefulField onChange={onChange} />);
        const input = () => {
            const field = view.container.querySelector('input');
            if (!field) throw new Error('URL input missing');
            return field;
        };
        const fill = (value: string) => {
            const field = input();
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(field, value);
            field.dispatchEvent(new Event('input', { bubbles: true }));
        };
        const button = (label: string) => [...view.container.querySelectorAll('button')]
            .find(node => node.getAttribute('aria-label') === label || node.textContent === label);
        expect(view.container.querySelector('a')?.href).toBe(old);
        expect(view.container.querySelector('input')).toBeNull();
        await act(async () => { button('editor.url_field_add')?.click(); await Promise.resolve(); });
        expect(document.activeElement).toBe(input());
        await act(async () => { fill(next); await Promise.resolve(); });
        await act(async () => { button('common.save')?.click(); await Promise.resolve(); });
        expect(view.container.querySelector('input')).toBeNull();
        expect(onChange).toHaveBeenLastCalledWith([old, next]);
        expect([...view.container.querySelectorAll('a')].map(a => a.href)).toEqual([old, next]);
        await act(async () => { button('editor.url_field_edit: ' + next)?.click(); await Promise.resolve(); });
        expect(input().value).toBe(next);
        await act(async () => { fill(last); await Promise.resolve(); });
        await act(async () => { button('common.save')?.click(); await Promise.resolve(); });
        expect(onChange).toHaveBeenLastCalledWith([old, last]);
        await act(async () => { button('editor.url_field_remove: ' + old)?.click(); await Promise.resolve(); });
        expect(onChange).toHaveBeenLastCalledWith(last);
        expect(view.container.querySelectorAll('a')).toHaveLength(1);
        await act(async () => { button('editor.url_field_add')?.click(); await Promise.resolve(); });
        await act(async () => { fill(last); await Promise.resolve(); });
        await act(async () => { button('common.save')?.click(); await Promise.resolve(); });
        expect(onChange).toHaveBeenCalledTimes(3);
        expect(view.container.querySelector('[role=alert]')?.textContent).toBe('editor.url_field_duplicate');
        await act(async () => { button('common.cancel')?.click(); await Promise.resolve(); });
        expect(view.container.querySelector('input')).toBeNull();
        expect(onChange).toHaveBeenCalledTimes(3);
        view.unmount();
    });

    it('round-trips an entire URL field through table copy and paste', () => {
        const clipboard = serializeCellForClipboard([old, next], 'url');
        expect(coerceValueForField(clipboard, 'url')).toEqual({ value: [old, next] });
        expect(coerceValueForField(next, 'url')).toEqual({ value: next });
    });

    it('keeps URL commas intact and displays unsafe legacy values without opening them', () => {
        expect(readUrlField([old, '', next, old])).toEqual([old, next]);
        const view = mountTestComponent(<UrlFieldValue value={[old, 'javascript:alert(1)', last]} field="Website" />);
        expect([...view.container.querySelectorAll('a')].map(a => a.href)).toEqual([old, last]);
        expect(view.container.textContent).toContain('javascript:alert(1)');
        view.unmount();
    });
});
