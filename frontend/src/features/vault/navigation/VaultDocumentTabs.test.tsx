import { act } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { emitAppEvent } from '../../../shared/platform/app-events';
import { dispatchWindowEvent } from '../../../shared/platform/browser-events';
import { VaultDocumentTabs } from './VaultDocumentTabs';
import { VaultShellTabSlotContext } from './vaultShellTabSlotContext';


const reactTestGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
};
const originalScrollIntoViewDescriptor = Object.getOwnPropertyDescriptor(
    Element.prototype,
    'scrollIntoView',
);


vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: string | { readonly defaultValue?: string }) => (
            typeof fallback === 'string' ? fallback : fallback?.defaultValue ?? key
        ),
    }),
}));


describe('VaultDocumentTabs', () => {
    let container: HTMLDivElement;
    let root: Root;

    beforeEach(() => {
        reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
        Object.defineProperty(Element.prototype, 'scrollIntoView', {
            configurable: true,
            value: vi.fn(),
        });
        container = document.createElement('div');
        document.body.append(container);
        root = createRoot(container);
    });

    afterEach(() => {
        act(() => { root.unmount(); });
        container.remove();
        if (originalScrollIntoViewDescriptor) {
            Object.defineProperty(
                Element.prototype,
                'scrollIntoView',
                originalScrollIntoViewDescriptor,
            );
        } else {
            Reflect.deleteProperty(Element.prototype, 'scrollIntoView');
        }
        delete reactTestGlobal.IS_REACT_ACT_ENVIRONMENT;
        vi.unstubAllGlobals();
        vi.restoreAllMocks();
        vi.clearAllMocks();
    });

    it('selects, splits, and closes tabs independently', () => {
        const onTabSelect = vi.fn();
        const onTabClose = vi.fn();
        const onToggleSplit = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs
                activeTabId="one"
                onTabClose={onTabClose}
                onTabSelect={onTabSelect}
                onToggleSplit={onToggleSplit}
                tabs={[
                    { id: 'one', title: 'First' },
                    { id: 'two', title: 'Second' },
                ]}
            />);
        });

        const secondLabel = Array.from(container.querySelectorAll('span'))
            .find((element) => element.textContent === 'Second');
        const select = secondLabel?.closest('button');
        const secondTab = select?.parentElement;
        if (!select || !secondTab) throw new Error('Second sortable tab missing');
        expect(select.querySelector('button')).toBeNull();
        expect(secondTab.closest('[role="button"], button')).toBeNull();
        expect(container.querySelector('button[aria-current="page"]')?.textContent).toBe('First');
        act(() => { select.click(); });
        expect(onTabSelect).toHaveBeenCalledWith('two');

        const splitButton = Array.from(secondTab.querySelectorAll('button'))
            .find((button) => button.title === 'Open in parallel');
        const closeButton = Array.from(secondTab.querySelectorAll('button'))
            .find((button) => button.title === 'Close tab');
        if (!splitButton || !closeButton) throw new Error('Tab actions missing');
        act(() => { splitButton.click(); });
        act(() => { closeButton.click(); });
        expect(onToggleSplit).toHaveBeenCalledWith('two');
        expect(onTabClose).toHaveBeenCalledWith('two');
        expect(onTabSelect).toHaveBeenCalledTimes(1);
    });

    it('keeps quick open independent from switching and closing tabs when history takes header space', () => {
        const slot = document.createElement('div');
        const onTabSelect = vi.fn();
        const onTabClose = vi.fn();
        let resize = (_width: number) => {};
        vi.stubGlobal('ResizeObserver', class {
            constructor(private readonly callback: (entries: { contentRect: { width: number } }[]) => void) {}
            observe(target: Element) {
                if (target === slot) resize = width => { this.callback([{ contentRect: { width } }]); };
            }
            unobserve() {}
            disconnect() {}
        });
        act(() => {
            root.render(<VaultShellTabSlotContext.Provider value={{ tabSlotEl: slot, setTabsInHeader: vi.fn() }}>
                <VaultDocumentTabs activeTabId="two" onTabClose={onTabClose} onTabSelect={onTabSelect}
                    onToggleSplit={vi.fn()} tabs={[{ id: 'one', title: 'First' }, { id: 'two', title: 'Second' }]} />
            </VaultShellTabSlotContext.Provider>);
        });
        // The root clears any pre-existing child nodes on its first commit.
        container.append(slot);
        const plus = slot.querySelector<HTMLButtonElement>('button[title^="New tab"]');
        if (!plus) throw new Error('Missing new tab button');
        act(() => { resize(94); });
        const list = slot.querySelector<HTMLButtonElement>('button[aria-label="Open tabs · Second"]');
        if (!list) throw new Error('Missing tab list');
        act(() => { list.click(); });
        act(() => { document.querySelector<HTMLButtonElement>('button[title="First"]')?.click(); });
        expect(onTabSelect).toHaveBeenCalledExactlyOnceWith('one');
        expect(list.getAttribute('aria-expanded')).toBe('false');
        act(() => { list.click(); });
        act(() => { document.querySelector<HTMLButtonElement>('[role="group"] button[title="Close tab"]')?.click(); });
        expect(onTabClose).toHaveBeenCalledExactlyOnceWith('one');
        act(() => { resize(138); });
        act(() => { slot.querySelector<HTMLButtonElement>('button[title="Close tab"]')?.click(); });
        expect(onTabClose).toHaveBeenLastCalledWith('two');
        act(() => { resize(208); });
        expect(slot.querySelector('[aria-current="page"]')?.textContent).toBe('Second');
        expect(plus.isConnected).toBe(true);
        act(() => { plus.click(); });
        expect(document.querySelector('[data-vault-quick-open] input')).not.toBeNull();
        expect(onTabSelect).toHaveBeenCalledOnce();
    });

    it('opens the current wiki parent with Cmd+N, focuses title and dismisses directly', () => {
        const create = vi.fn();
        const pages = [{ id: 'one', title: 'First' }];
        act(() => {
            root.render(<VaultDocumentTabs onTabClose={vi.fn()} onTabSelect={vi.fn()} onToggleSplit={vi.fn()}
                creation={{ pages, registry: { databases: [], tables: [], views: [] }, tableId: null, currentId: 'one', create }}
                activeTabId="one" tabs={pages} />);
        });
        const editor = document.createElement('textarea');
        container.append(editor);
        editor.focus();
        const press = (extra: KeyboardEventInit = {}) => {
            act(() => { editor.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'n', metaKey: true, ...extra })); });
        };
        press({ shiftKey: true });
        expect(document.querySelector('fieldset')).toBeNull();
        press();
        const title = document.querySelector('fieldset input');
        if (!title) throw new Error('Missing title field');
        expect(document.activeElement).toBe(title);
        expect(document.querySelector('fieldset strong')?.textContent).toBe('First');
        act(() => { title.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape' })); });
        expect(document.querySelector('[data-vault-quick-open]')).toBeNull();
        act(() => { emitAppEvent('gnosi:new-page'); });
        expect(document.activeElement).toBe(document.querySelector('fieldset input'));
        expect(document.querySelector('fieldset strong')?.textContent).toBe('First');
        expect(create).not.toHaveBeenCalled();
    });

    it('leaves Cmd+N alone without creation access', () => {
        act(() => {
            root.render(<VaultDocumentTabs onTabClose={vi.fn()} onTabSelect={vi.fn()} onToggleSplit={vi.fn()} tabs={[]} />);
        });
        const event = new KeyboardEvent('keydown', { bubbles: true, cancelable: true, key: 'n', metaKey: true });
        act(() => { dispatchWindowEvent(event); });
        expect(event.defaultPrevented).toBe(false);
        expect(document.querySelector('[data-vault-quick-open]')).toBeNull();
    });

    it('offers creation from an editor and returns to search on Escape without writing', () => {
        const create = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs onTabClose={vi.fn()} onTabSelect={vi.fn()} onToggleSplit={vi.fn()}
                creation={{ pages: [], registry: { databases: [], tables: [], views: [] }, tableId: null, currentId: null, create }}
                tabs={[{ id: 'one' }, { id: 'two' }]} />);
        });
        const editor = document.createElement('textarea');
        container.append(editor);
        editor.focus();
        act(() => { editor.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 't', metaKey: true })); });
        const button = Array.from(document.body.querySelectorAll('button')).find(item => item.querySelector('span')?.textContent === 'doc_tabs.create_page');
        if (!button) throw new Error('Missing create action');
        act(() => { button.click(); });
        const title = document.body.querySelector('fieldset input');
        if (!title) throw new Error('Missing title field');
        act(() => { title.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: 'Escape' })); });
        expect(document.body.querySelector('fieldset')).toBeNull();
        expect(document.body.querySelector('input[placeholder="Search pages and tables..."]')).not.toBeNull();
        expect(create).not.toHaveBeenCalled();
    });

    it('opens quick search through the typed app event and selects an item', () => {
        const onQuickOpenItem = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs
                onQuickOpenItem={onQuickOpenItem}
                onTabClose={vi.fn()}
                onTabSelect={vi.fn()}
                onToggleSplit={vi.fn()}
                quickOpenItems={[
                    { id: 'history', subtitle: 'Page', title: 'Història', type: 'page' },
                    { id: 'notes', subtitle: 'Research', title: 'Notes', type: 'table' },
                ]}
                tabs={[{ id: 'one', title: 'First' }, { id: 'two', title: 'Second' }]}
            />);
        });
        act(() => { emitAppEvent('gnosi:quick-open-document'); });

        const input = document.body.querySelector<HTMLInputElement>(
            'input[placeholder="Search pages and tables..."]',
        );
        if (!input) throw new Error('Quick-open input missing');
        expect(document.body.textContent).toContain('Història');
        expect(document.body.textContent).toContain('Research');
        act(() => {
            input.dispatchEvent(new KeyboardEvent('keydown', {
                bubbles: true,
                key: 'Enter',
            }));
        });
        expect(onQuickOpenItem).toHaveBeenCalledWith(expect.objectContaining({ id: 'history' }));
    });

    it('targets the right-clicked tab without first activating it', () => {
        const select = vi.fn();
        const close = vi.fn();
        const others = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs activeTabId="a" onTabClose={close} onCloseOthers={others}
                onTabSelect={select} onToggleSplit={vi.fn()} tabs={[{ id: 'a', title: 'A' }, { id: 'b', title: 'B' }]} />);
        });
        const target = container.querySelector('[title="B"]');
        function choose(label: string) {
            act(() => { target?.dispatchEvent(new MouseEvent('contextmenu', { bubbles: true })); });
            const button = [...document.querySelectorAll('button')].find(item => item.textContent === label);
            expect(button).toBeDefined();
            act(() => { button?.click(); });
        }
        choose('Close tab');
        choose('Close other tabs');
        expect(close).toHaveBeenCalledWith('b');
        expect(others).toHaveBeenCalledWith('b');
        expect(select).not.toHaveBeenCalled();
    });

    it.each([
        ['Macintosh', 'metaKey'],
        ['Windows NT 10.0', 'ctrlKey'],
        ['X11; Linux x86_64', 'ctrlKey'],
    ])('uses only the platform modifier inside an editor on %s', (platform, modifier) => {
        vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue('Mozilla/5.0 (' + platform + ')');
        const select = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs onTabClose={vi.fn()} onTabSelect={select} onToggleSplit={vi.fn()}
                tabs={Array.from({ length: 10 }, (_, index) => ({ id: String(index + 1) }))} />);
        });
        const editor = document.createElement('textarea');
        container.append(editor);
        editor.focus();
        for (const modifiers of [{ metaKey: true }, { ctrlKey: true }, { ctrlKey: true, metaKey: true },
            { [modifier]: true, altKey: true }, { [modifier]: true, shiftKey: true }]) {
            select.mockClear();
            act(() => { editor.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, key: '9', ...modifiers })); });
            expect(select.mock.calls).toEqual(Object.keys(modifiers).join() === modifier ? [['9']] : []);
        }
    });

    it('uses Ctrl+9 to select the last tab', () => {
        const onTabSelect = vi.fn();
        act(() => {
            root.render(<VaultDocumentTabs
                onTabClose={vi.fn()}
                onTabSelect={onTabSelect}
                onToggleSplit={vi.fn()}
                tabs={[
                    { id: 'one', title: 'First' },
                    { id: 'two', title: 'Second' },
                    { id: 'three', title: 'Third' },
                ]}
            />);
        });
        act(() => {
            dispatchWindowEvent(new KeyboardEvent('keydown', {
                bubbles: true,
                ctrlKey: true,
                key: '9',
            }));
        });
        expect(onTabSelect).toHaveBeenCalledWith('three');
    });
});
