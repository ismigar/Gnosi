import { useEffect, useLayoutEffect, useRef } from 'react';

export type CloseSurfacePriority = 'surface' | 'overlay';

export type CloseSurfaceHandler = () => boolean;

interface CloseSurfaceRegistration {
  readonly id: number;
  readonly priority: CloseSurfacePriority;
  readonly close: CloseSurfaceHandler;
}

let nextRegistrationId = 1;
const registrations: CloseSurfaceRegistration[] = [];

/**
 * Register a handler for closing the active tab, detail pane, or overlay on
 * Cmd/Ctrl+W. Handlers return true when they closed something and false when
 * nothing closable is open (allowing fallback to another surface or window close).
 */
export function registerCloseActiveSurface(
  close: CloseSurfaceHandler,
  priority: CloseSurfacePriority = 'surface',
): () => void {
  const registration: CloseSurfaceRegistration = {
    id: nextRegistrationId++,
    priority,
    close,
  };
  registrations.push(registration);
  return () => {
    const index = registrations.findIndex((entry) => entry.id === registration.id);
    if (index >= 0) registrations.splice(index, 1);
  };
}

/**
 * Attempt to close the highest-priority, most recently registered open surface.
 * Returns true if a surface handled the close request, false otherwise.
 */
export function closeActiveSurface(): boolean {
  for (const priority of ['overlay', 'surface'] as const) {
    const snapshot = registrations
      .filter((entry) => entry.priority === priority)
      .reverse();
    for (const entry of snapshot) {
      if (entry.close()) return true;
    }
  }
  return false;
}

/**
 * React hook for registering a closable surface while `enabled` is true.
 * Uses a ref so re-renders keep the callback fresh without reordering the stack.
 */
export function useCloseActiveSurface(
  close: CloseSurfaceHandler,
  enabled = true,
  priority: CloseSurfacePriority = 'surface',
): void {
  const closeRef = useRef(close);
  useLayoutEffect(() => {
    closeRef.current = close;
  }, [close]);

  useEffect(() => {
    if (!enabled) return undefined;
    return registerCloseActiveSurface(() => closeRef.current(), priority);
  }, [enabled, priority]);
}

export function clearCloseActiveSurfacesForTest(): void {
  registrations.length = 0;
}
