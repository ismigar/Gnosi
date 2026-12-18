import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import { subscribeAppEvent } from '../../../shared/platform/app-events';
import { usePageMembershipEvents } from './usePageMembershipEvents';

const fixture = vi.hoisted(() => ({
    context: { vaultId: 'one', workspaceId: 'workspace', userId: 'user', userEmail: '' },
    slug: 'first',
    open: vi.fn(),
}));
vi.mock('../../../shared/api/request-context', () => ({ currentRequestContext: () => fixture.context }));
vi.mock('../../../shared/api/vault-context', () => ({ getActiveVaultSlug: () => fixture.slug }));
vi.mock('../../../shared/hooks/useRequestContext', () => ({ useRequestContext: () => fixture.context }));
vi.mock('../../../shared/api/specialized-transports', () => ({ supportsEventStreams: () => true, openEventStream: fixture.open }));
function Probe() { usePageMembershipEvents(); return null; }

it('accepts a remote delete only in its original vault and reconciles once on reconnect', () => {
    const source = Object.assign(new EventTarget(), { close: vi.fn() });
    fixture.open.mockReturnValue(source);
    const received = vi.fn();
    const unsub = subscribeAppEvent('gnosi:page-membership', detail => { received(detail); });
    const probe = mountTestComponent(<Probe />);
    const send = (data: string) => source.dispatchEvent(new MessageEvent('page-membership', { data }));
    try {
        expect(fixture.open).toHaveBeenCalledWith('/api/v1/vaults/first/knowledge/synced-events');
        source.dispatchEvent(new Event('ready'));
        expect(received).not.toHaveBeenCalled();
        send('{"action":"deleted","pageId":"a"}');
        send('{"action":"deleted"}');
        source.dispatchEvent(new Event('ready'));
        expect(received.mock.calls).toEqual([[{ action: 'deleted', pageId: 'a' }], [{ action: 'reset' }]]);
        fixture.slug = 'second';
        fixture.context = { ...fixture.context, vaultId: 'two' };
        send('{"action":"deleted","pageId":"late"}');
        expect(received).toHaveBeenCalledTimes(2);
    } finally { act(() => { probe.unmount(); }); unsub(); }
    expect(source.close).toHaveBeenCalledOnce();
});
