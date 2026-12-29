import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import { readAppleBook, type AppleReading } from '../../../shared/api/apple-books';
import { AppleReadingPanel } from './AppleReadingPanel';

vi.mock('../../../shared/api/apple-books', () => ({ readAppleBook: vi.fn() }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

const saved: AppleReading = {
    asset: 'abc', progress: 0.43, finished: false,
    annotations: [{ key: 'note', quote: 'Example quote', note: 'Previous note', location: 'p. 7' }],
};

function panel(stored: AppleReading | null = saved, editable = true) {
    vi.stubGlobal('electronAPI', {});
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Macintosh');
    const onSave = vi.fn();
    const props = { pageId: 'original', tableId: 'refs', source: 'original.epub', stored, editable, onSave };
    const { container, render } = mountTestComponent(<AppleReadingPanel {...props} />);
    async function click(key: string) {
        const button = [...container.querySelectorAll('button')].find(el =>
            el.textContent === key || el.getAttribute('aria-label') === key);
        if (!button) throw new Error(key);
        await act(async () => { button.click(); await Promise.resolve(); });
    }
    return { container, click, onSave, changePage: () => { render(<AppleReadingPanel {...props}
        pageId="other" source="another.epub" stored={null} />); } };
}

afterEach(() => { vi.restoreAllMocks(); vi.resetAllMocks(); });

describe('Apple reading data', () => {
    it('previews separately and replaces synced data once on explicit save', async () => {
        const next = { ...saved, progress: 0.68, annotations: [{ key: 'new', note: 'New note', quote: '', location: '' }] };
        vi.mocked(readAppleBook).mockResolvedValue({ status: 'ready', snapshot: next });
        const { container, click, onSave } = panel();
        expect(readAppleBook).not.toHaveBeenCalled();
        expect(container.textContent).toContain('43%');
        await click('apple_books.preview');
        expect(container.textContent).toContain('New note');
        expect(container.textContent).not.toContain('Previous note');
        expect(onSave).not.toHaveBeenCalled();
        await click('common.cancel');
        expect(container.textContent).toContain('Previous note');
        await click('apple_books.preview');
        await click('apple_books.sync');
        expect(onSave).toHaveBeenCalledExactlyOnceWith('apple_books_reading', next);
    });

    it('keeps saved highlights during a progress-only update and blocks mismatched assets', async () => {
        vi.mocked(readAppleBook).mockResolvedValueOnce({ status: 'ready', snapshot: { ...saved, asset: 'different' } })
            .mockResolvedValueOnce({ status: 'ready', snapshot: { ...saved, progress: 0, annotations: null } });
        const { click, container, onSave } = panel();
        await click('apple_books.preview');
        expect(container.textContent).toContain('apple_books.read.changed');
        expect(container.textContent).not.toContain('apple_books.sync');
        await click('apple_books.preview');
        expect(container.textContent).toContain('apple_books.partial');
        await click('apple_books.sync');
        expect(onSave).toHaveBeenCalledWith('apple_books_reading', { ...saved, progress: 0 });
    });

    it('opens by page identity and discards unconfirmed data on navigation', async () => {
        const { click, changePage, container, onSave } = panel(null);
        vi.mocked(readAppleBook).mockResolvedValueOnce({ status: 'opened', snapshot: null })
            .mockResolvedValueOnce({ status: 'ready', snapshot: saved });
        await click('apple_books.open');
        expect(vi.mocked(readAppleBook).mock.calls[0]?.[0]).toEqual({
            table_id: 'refs', page_id: 'original', action: 'open',
        });
        await click('apple_books.preview');
        changePage();
        expect(container.textContent).not.toContain('Example quote');
        expect(container.textContent).not.toContain('apple_books.sync');
        expect(onSave).not.toHaveBeenCalled();
    });

    it('shows saved snapshots read-only when the page cannot be edited', () => {
        const { container } = panel(saved, false);
        expect(container.textContent).toContain('Previous note');
        expect(container.querySelector('button')).toBeNull();
    });
});
