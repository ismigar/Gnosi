import React, { act } from 'react';
import type { Root } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { DbViewEmbed } from '../DbViewEmbed';
import { VaultEditorContext, type VaultEditorContextValue } from '../../../../shared/editor/VaultEditorContext';
import { PaneVisibilityContext } from '../../../../shared/ui/PaneVisibility';
import { dispatchWindowEvent } from '../../../../shared/platform/browser-events';
import type { VaultViewBodyProps } from '../VaultViewBody';
import type { EmbedBlock, EmbedView } from './types';
import * as api from './api';

type ReloadFixture = {
  getRoot: () => Root;
  getContainer: () => HTMLDivElement;
  getContext: () => VaultEditorContextValue;
  block: EmbedBlock;
  section: EmbedView;
  fixture: { body?: VaultViewBodyProps };
  render: () => Promise<void>;
  click: (element: Element | null | undefined) => Promise<void>;
};

export function registerEmbeddedReloadTests({
  getRoot, getContainer, getContext, block, section, fixture, render, click,
}: ReloadFixture) {
  it('reloads embedded records when a kept-alive tab becomes visible again', async () => {
      const renderWithVisibility = async (visible: boolean) => {
          await act(async () => {
              getRoot().render(
                  <PaneVisibilityContext.Provider value={visible}>
                      <VaultEditorContext.Provider value={getContext()}>
                          <DbViewEmbed block={block} />
                      </VaultEditorContext.Provider>
                  </PaneVisibilityContext.Provider>,
              );
              await Promise.resolve();
          });
      };

      await renderWithVisibility(true);
      expect(fixture.body?.notes?.map(n => n.id)).toEqual(['a', 'b']);
      const initialCalls = vi.mocked(api.fetchVaultPagesByTable).mock.calls.length;

      await renderWithVisibility(false);
      expect(vi.mocked(api.fetchVaultPagesByTable).mock.calls.length).toBe(initialCalls);

      vi.mocked(api.fetchVaultPagesByTable).mockResolvedValueOnce([
          { id: 'b', title: 'B', metadata: { table_id: 'table-1' } },
      ]);
      await renderWithVisibility(true);
      expect(vi.mocked(api.fetchVaultPagesByTable).mock.calls.length).toBe(initialCalls + 1);
      expect(fixture.body?.notes?.map(n => n.id)).toEqual(['b']);
  });

  it('keeps the mounted rows through a failed refresh and recovers automatically', async () => {
      await render();
      const body = getContainer().querySelector('[data-testid="body"]');
      expect(body?.textContent).toContain('Alpha');
      vi.useFakeTimers();
      try {
          vi.mocked(api.fetchVaultPagesByTable).mockRejectedValueOnce(new TypeError('Failed to fetch'))
              .mockResolvedValueOnce([{ id: 'b', title: 'Updated', metadata: {} }]);
          await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
          expect(getContainer().querySelector('[data-testid="body"]')).toBe(body);
          await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
          expect(body?.textContent).toBe('Updated');
      } finally { vi.useRealTimers(); }
  });

  it('bounds connection retries after reopening and lets the user retry in place', async () => {
      const read = vi.mocked(api.fetchPageViews);
      read.mockRejectedValue(new TypeError('Failed to fetch'));
      await render();
      vi.useFakeTimers();
      try {
          await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
          const before = read.mock.calls.length;
          await act(async () => { await vi.advanceTimersByTimeAsync(10000); });
          expect(read).toHaveBeenCalledTimes(before + 2);
          read.mockResolvedValue({ page_id: 'page', sections: [section] });
          await click(getContainer().querySelector('button[aria-label="Retry"]'));
          expect(getContainer().textContent).toContain('Alpha');
      } finally { vi.useRealTimers(); }
  });

  it('cancels the scheduled read when the editor closes', async () => {
      await render();
      vi.useFakeTimers();
      try {
          const read = vi.mocked(api.fetchPageViews).mockRejectedValueOnce(new TypeError('Failed to fetch'));
          await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
          expect(read).toHaveBeenCalledTimes(2);
          await act(async () => { getRoot().render(null); await Promise.resolve(); });
          await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
          expect(read).toHaveBeenCalledTimes(2);
      } finally { vi.useRealTimers(); }
  });

  it('does not automatically repeat an HTTP error', async () => {
      await render();
      vi.useFakeTimers();
      try {
          const read = vi.mocked(api.fetchPageViews).mockRejectedValueOnce(Object.assign(new Error('Failed to fetch'), { status: 403 }));
          await act(async () => { dispatchWindowEvent(new Event('focus')); await Promise.resolve(); });
          await act(async () => { await vi.advanceTimersByTimeAsync(3000); });
          expect(read).toHaveBeenCalledTimes(2);
          expect(getContainer().textContent).toContain('Error loading the view');
      } finally { vi.useRealTimers(); }
  });
}
