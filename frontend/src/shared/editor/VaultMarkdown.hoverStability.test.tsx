import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { VaultMarkdown } from './VaultMarkdown';

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));
vi.mock('./WikilinkHoverPreview', () => ({
    WikilinkHoverPreview: () => <div data-testid="visible-wikilink-preview" />,
}));

it('keeps the hovered link and preview mounted when a gallery card refreshes', () => {
    const id = '00000000-0000-4000-8000-000000000001';
    const container = document.body.appendChild(document.createElement('div'));
    const root = createRoot(container);
    Reflect.set(globalThis, 'IS_REACT_ACT_ENVIRONMENT', true);
    vi.useFakeTimers();
    try {
        const firstLink = vi.fn();
        const refreshedLink = vi.fn();
        const draw = (onOpenInCurrentTab: (pageId: string) => void, extended = false) => {
            act(() => {
                root.render(<VaultMarkdown md={`1. [[${id}|A note]]${extended ? '\n2. More notes' : ''}`}
                    idToTitle={{ [id]: 'A note' }} onActivate={() => {}} onOpenInCurrentTab={onOpenInCurrentTab} />);
            });
        };
        draw(firstLink);
        const firstAnchor = container.querySelector('.wikilink-inline');
        expect(firstAnchor).not.toBeNull();
        act(() => {
            firstAnchor?.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
            vi.advanceTimersByTime(600);
        });
        expect(container.querySelector('[data-testid="visible-wikilink-preview"]')).not.toBeNull();
        draw(refreshedLink);
        expect(container.querySelector('.wikilink-inline')).toBe(firstAnchor);
        draw(refreshedLink, true);
        expect(container.querySelector('.wikilink-inline')).toBe(firstAnchor);
        act(() => { vi.advanceTimersByTime(5000); });
        expect(container.querySelector('[data-testid="visible-wikilink-preview"]')).not.toBeNull();
        act(() => { firstAnchor?.dispatchEvent(new MouseEvent('click', { bubbles: true })); });
        expect(firstLink).not.toHaveBeenCalled();
        expect(refreshedLink).toHaveBeenCalledWith(id);
    } finally {
        act(() => { root.unmount(); });
        container.remove();
        vi.useRealTimers();
    }
});
