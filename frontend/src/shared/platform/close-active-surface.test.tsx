// @vitest-environment jsdom

import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import {
  clearCloseActiveSurfacesForTest,
  closeActiveSurface,
  registerCloseActiveSurface,
  useCloseActiveSurface,
} from './close-active-surface';

beforeEach(() => {
  (globalThis as { IS_REACT_ACT_ENVIRONMENT?: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
});

afterEach(() => {
  clearCloseActiveSurfacesForTest();
  document.body.innerHTML = '';
});

describe('closeActiveSurface registry', () => {
  it('returns false when no surfaces are registered', () => {
    expect(closeActiveSurface()).toBe(false);
  });

  it('closes surfaces in LIFO order and stops at the first handler that handles it', () => {
    const order: string[] = [];
    const unregisterFirst = registerCloseActiveSurface(() => {
      order.push('first');
      return true;
    });
    const unregisterSecond = registerCloseActiveSurface(() => {
      order.push('second');
      return true;
    });

    expect(closeActiveSurface()).toBe(true);
    expect(order).toEqual(['second']);

    unregisterSecond();
    expect(closeActiveSurface()).toBe(true);
    expect(order).toEqual(['second', 'first']);

    unregisterFirst();
    expect(closeActiveSurface()).toBe(false);
  });

  it('falls through to earlier surfaces when a handler returns false', () => {
    const fallback = vi.fn(() => true);
    const noop = vi.fn(() => false);
    const unregFallback = registerCloseActiveSurface(fallback);
    const unregNoop = registerCloseActiveSurface(noop);

    expect(closeActiveSurface()).toBe(true);
    expect(noop).toHaveBeenCalledOnce();
    expect(fallback).toHaveBeenCalledOnce();

    unregNoop();
    unregFallback();
  });

  it('prioritizes overlays over regular surfaces regardless of registration order', () => {
    const order: string[] = [];
    const unregOverlay = registerCloseActiveSurface(() => {
      order.push('overlay');
      return true;
    }, 'overlay');
    const unregSurface = registerCloseActiveSurface(() => {
      order.push('surface');
      return true;
    }, 'surface');

    expect(closeActiveSurface()).toBe(true);
    expect(order).toEqual(['overlay']);

    unregOverlay();
    expect(closeActiveSurface()).toBe(true);
    expect(order).toEqual(['overlay', 'surface']);

    unregSurface();
  });

  it('registers and unregisters via useCloseActiveSurface based on enabled state', () => {
    const onClose = vi.fn(() => true);
    function Harness({ enabled }: { readonly enabled: boolean }) {
      useCloseActiveSurface(onClose, enabled);
      return null;
    }

    const host = document.createElement('div');
    document.body.appendChild(host);
    const root = createRoot(host);

    act(() => { root.render(<Harness enabled={false} />); });
    expect(closeActiveSurface()).toBe(false);
    expect(onClose).not.toHaveBeenCalled();

    act(() => { root.render(<Harness enabled />); });
    expect(closeActiveSurface()).toBe(true);
    expect(onClose).toHaveBeenCalledOnce();

    act(() => { root.unmount(); });
    expect(closeActiveSurface()).toBe(false);
  });
});
