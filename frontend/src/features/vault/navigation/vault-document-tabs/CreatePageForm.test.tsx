import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, expect, it, vi } from 'vitest';
import { fetchVaultPagesByTable, type VaultPageSummary } from '../../../../shared/api/vaults';
import { CreatePageForm } from './CreatePageForm';

vi.mock('../../../../shared/api/vaults', () => ({ fetchVaultPagesByTable: vi.fn() }));
vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

const template = (id: string, isDefault = false): VaultPageSummary => ({
    id, title: id, folder: '', last_modified: '', size: 1, is_database: false,
    metadata: { is_template: true, is_default_template: isDefault },
});

function mount(wiki = false) {
    vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
    const container = document.createElement('div');
    document.body.append(container);
    const root = createRoot(container);
    const create = vi.fn(async () => {});
    const tables = ['A', 'B'].map(id => ({ id, name: id, database_id: 'db' }));
    act(() => {
        root.render(<CreatePageForm title="Article" setTitle={vi.fn()} back={vi.fn()} close={vi.fn()}
            creation={{ create, tableId: wiki ? null : 'A', pages: wiki ? [
                { id: 'one', title: 'One' }, { id: 'two', parent_id: 'one', title: 'Two' },
                { id: 'three', parent_id: 'two', title: 'Three' },
            ] : [], currentId: wiki ? 'three' : null, registry: { tables, databases: [], views: [] } }} />);
    });
    const button = (label: string) => {
        const match = Array.from(container.querySelectorAll('button')).find(node => node.textContent === label);
        if (!match) throw new Error(label);
        return match;
    };
    const select = container.querySelector('select');

    const enter = (options: KeyboardEventInit = {}) => {
        const input = container.querySelector('input');
        if (!input) throw new Error('Missing title');
        input.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Enter', ...options }));
    };
    return { enter, get select() {
        if (!select) throw new Error('Missing template picker');
        return select;
    }, button, create, dispose: () => { act(() => { root.unmount(); }); container.remove(); } };
}

afterEach(() => { vi.unstubAllGlobals(); vi.clearAllMocks(); });

it.each(['default', 'other', ''])('preselects the default and submits the choice "%s"', async choice => {
    vi.mocked(fetchVaultPagesByTable).mockResolvedValueOnce([template('other'), template('default', true)]);
    const form = mount();
    try {
        expect(form.button('common.create').disabled).toBe(true);
        await act(async () => { await Promise.resolve(); });
        expect(form.select.value).toBe('default');
        act(() => {
            form.select.value = choice;
            form.select.dispatchEvent(new Event('change', { bubbles: true }));
        });
        await act(async () => { form.button('common.create').click(); await Promise.resolve(); });
        expect(form.create).toHaveBeenCalledWith('Article', { tableId: 'A', templateId: choice || null });
    } finally { form.dispose(); }
});

it('ignores a late response after switching to a table without a default', async () => {
    let finish!: (rows: VaultPageSummary[]) => void;
    vi.mocked(fetchVaultPagesByTable).mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }))
        .mockResolvedValueOnce([template('only')]);
    const form = mount();
    try {
        await act(async () => { form.button('B').click(); await Promise.resolve(); });
        await act(async () => { finish([template('stale', true)]); await Promise.resolve(); });
        expect(Array.from(form.select.options, item => item.value)).toEqual(['', 'only']);
        expect(form.select.value).toBe('');
    } finally { form.dispose(); }
});

it('reveals the current nested wiki page and submits it as parent', async () => {
    const form = mount(true);
    try {
        expect(form.button('Three').getAttribute('aria-pressed')).toBe('true');
        await act(async () => { form.button('common.create').click(); await Promise.resolve(); });
        expect(form.create).toHaveBeenCalledWith('Article', { parentId: 'three' });
    } finally { form.dispose(); }
});

it('submits the current wiki parent on Enter, ignoring composition and key repeats', async () => {
    const form = mount(true);
    try {
        act(() => { form.enter({ isComposing: true }); form.enter({ repeat: true }); });
        expect(form.create).not.toHaveBeenCalled();
        await act(async () => { form.enter(); await Promise.resolve(); });
        expect(form.create).toHaveBeenCalledWith('Article', { parentId: 'three' });
    } finally { form.dispose(); }
});

it.each([true, false])('waits for the default on Enter unless dismissed (dismissed=%s)', async dismissed => {
    let finish!: (rows: VaultPageSummary[]) => void;
    vi.mocked(fetchVaultPagesByTable).mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
    const form = mount();
    try {
        act(() => { form.enter(); });
        act(() => { form.enter(); });
        expect(form.create).not.toHaveBeenCalled();
        if (dismissed) form.dispose();
        await act(async () => { finish([template('default', true)]); await Promise.resolve(); });
        expect(form.create).toHaveBeenCalledTimes(dismissed ? 0 : 1);
        if (!dismissed) expect(form.create).toHaveBeenCalledWith('Article', { tableId: 'A', templateId: 'default' });
    } finally { if (!dismissed) form.dispose(); }
});

it('does not silently submit a blank record if templates fail to load', async () => {
    vi.mocked(fetchVaultPagesByTable).mockRejectedValueOnce(new Error('offline'));
    const form = mount();
    try {
        await act(async () => { form.enter(); await Promise.resolve(); });
        expect(form.create).not.toHaveBeenCalled();
        expect(form.button('common.create').disabled).toBe(true);
    } finally { form.dispose(); }
});
