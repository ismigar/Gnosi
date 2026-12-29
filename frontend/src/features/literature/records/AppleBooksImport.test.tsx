import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import { appleBooks, type AppleBook } from '../../../shared/api/apple-books';
import { AppleBooksImport } from './AppleBooksImport';

vi.mock('../../../shared/api/apple-books', () => ({ appleBooks: vi.fn() }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

const local: AppleBook = { author: 'A', title: 'First', kind: 'epub', source: 'one',
    status: 'local', outcome: 'preview', duplicate: false };
const rows = [local, { ...local, title: 'Second', source: 'two', duplicate: true },
    { ...local, title: 'Third', source: 'three', status: 'cloud' }];

function findButton(selector: string) {
    const element = document.querySelector<HTMLButtonElement>(selector);
    if (!element) throw new Error(selector);
    return element;
}

afterEach(() => { vi.restoreAllMocks(); vi.clearAllMocks(); });

describe('Apple Books selection', () => {
    it('does not scan outside the desktop', () => {
        const { container } = mountTestComponent(<AppleBooksImport tableId="refs" />);
        expect(container.textContent).toBe('');
        expect(appleBooks).not.toHaveBeenCalled();
    });

    it('skips duplicates, submits only checked titles, and locks imported rows', async () => {
        vi.stubGlobal('electronAPI', {});
        vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Macintosh');
        vi.mocked(appleBooks).mockResolvedValueOnce(rows).mockResolvedValueOnce([{ ...local, outcome: 'copied' }]);
        const updated = vi.fn();
        const { container } = mountTestComponent(<AppleBooksImport tableId="refs" onImported={updated} />);
        await act(async () => { container.querySelector('button')?.click(); await Promise.resolve(); });
        const inputs = document.querySelectorAll<HTMLInputElement>('.apple-books-list input');
        expect([...inputs].map(i => i.disabled)).toEqual([false, true, false]);
        const pending = findButton('[aria-label="apple_books.pending"]');
        act(() => { pending.click(); });
        expect(document.querySelectorAll('.apple-books-list input')).toHaveLength(2);
        expect(document.querySelector('.apple-books-list')?.textContent).not.toContain('Second');
        act(() => { pending.click(); });
        const submit = findButton('.apple-books footer button:last-child');
        expect(submit.disabled).toBe(true);
        act(() => { inputs[0]?.click(); });
        await act(async () => { submit.click(); await Promise.resolve(); });
        expect(vi.mocked(appleBooks).mock.calls[1]?.[0]).toEqual({
            mode: 'auto', table_id: 'refs', selected: ['one'], download: false, covers: true,
        });
        expect(updated).toHaveBeenCalledOnce();
        expect(inputs[0]?.disabled).toBe(true);
        expect(document.querySelector('[role=status]')?.textContent).toContain('apple_books.result');
    });
});
