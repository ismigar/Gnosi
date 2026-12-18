import { describe, expect, it, vi } from 'vitest';
import type { VaultEditorContextValue } from '../../../../shared/editor/VaultEditorContext';
import type { VaultViewBodyProps } from '../VaultViewBody';
import type { EmbedView } from './types';
import * as api from './api';
import { readText, selectedKey } from './preferences';

type TabsFixture = {
  anchor: EmbedView;
  other: EmbedView;
  getContext: () => VaultEditorContextValue;
  setContext: (context: VaultEditorContextValue) => void;
  openConfig: (...args: unknown[]) => unknown;
  fixture: { body?: VaultViewBodyProps };
  render: () => Promise<void>;
  click: (element: Element | null | undefined) => Promise<void>;
  button: (label: string) => HTMLButtonElement | undefined;
  remount: () => void;
};

export function registerEmbeddedTabsTests({
  anchor, other, getContext, setContext, openConfig, fixture, render, click, button, remount,
}: TabsFixture) {
  describe('adding embedded view tabs', () => {
      it('adds an existing view without rewriting its configuration and restores it on reload', async () => {
          const unpinned = { ...anchor, tabs: [] };
          const context = getContext();
          setContext({ ...context, registry: { ...context.registry, views: [unpinned, other] } });
          vi.mocked(api.fetchVaultViews).mockResolvedValue([unpinned, other]);
          await render();
          await click(button('Add view'));
          expect(button('Create a new view')).toBeDefined();
          expect(button('Other')).toBeDefined();
          expect(button('Main')).toBeUndefined();
          await click(button('Other'));
          expect(fixture.body?.type).toBe('feed');
          expect(fixture.body?.notes?.map(note => note.title)).toEqual(['Beta']);
          expect(api.createVaultView).not.toHaveBeenCalled();
          expect(api.updateVaultView).toHaveBeenCalledExactlyOnceWith('anchor', { tabs: ['other'] });
          expect(readText(selectedKey('page', 'anchor'))).toBe('other');
          remount();
          await render();
          expect(fixture.body?.type).toBe('feed');
          await click(button('Add view'));
          expect(button('Other')).toBeUndefined();
          await click(button('Close'));
          expect(document.querySelector('[role="dialog"]')).toBeNull();
      });

      it('offers creation separately and preserves the embedded source table', async () => {
          setContext({ ...getContext(), onOpenViewConfig: openConfig });
          await render();
          await click(button('Add view'));
          expect(openConfig).not.toHaveBeenCalled();
          await click(button('Create a new view'));
          expect(openConfig).toHaveBeenCalledWith({ type: 'table', name: '', table_id: 'books' }, expect.any(Function));
          expect(document.querySelector('[role="dialog"]')).toBeNull();
          expect(api.createVaultView).not.toHaveBeenCalled();
      });
  });
}
