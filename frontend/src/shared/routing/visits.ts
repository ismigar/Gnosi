import { createContext, useCallback, useContext, useLayoutEffect, useState, type SetStateAction } from 'react';
import type { SurfaceCommands } from '../commands/SurfaceCommandStore';

export interface SettingsPlace {
  readonly tab: string;
  readonly aiSection?: string;
  readonly pluginId?: string | null;
  readonly agentId?: string | null;
  readonly label?: string;
}
export interface SettingsActions {
  readonly back: () => void;
  readonly forward?: () => void;
  readonly leave: (action: () => void) => void;
  readonly active: () => boolean;
  readonly close: () => void;
  readonly select: (place: SettingsPlace) => void;
}

// Never serialize view state into URLs, history.state or persistent storage.
// Each route owns its own transient state, including the overlay it left from.
class SettingsOverlay {
  place?: SettingsPlace;
  actions?: SettingsActions;
  remember(place?: SettingsPlace) { this.place = place; }
  release() { delete this.actions; }
  bind(actions: SettingsActions) {
    this.actions = actions;
    return () => { if (this.actions === actions) delete this.actions; };
  }
}
interface Visit {
  readonly key: string;
  readonly label: string;
  readonly views: Map<string, unknown>;
  readonly overlay: SettingsOverlay;
}
export interface Trail { readonly visits: readonly Visit[]; readonly at: number }
export interface VisitNavigation {
  readonly commands: SurfaceCommands;
  readonly ticket: unknown;
  readonly suspended?: SettingsPlace;
  readonly suspend: () => void;
  readonly discard: () => void;
  readonly current: Visit;
  readonly previous?: Visit;
  readonly next?: Visit;
  readonly move: (step: -1 | 1) => void;
  readonly go: (step: -1 | 1) => void;
}
export const Visits = createContext<VisitNavigation | null>(null);
export const useVisits = () => useContext(Visits);

// Temporary work belongs to the mounted screen, never to the history trail.
const blockers = new WeakMap<Visit, () => void>();
export function visitBlocker(current: Visit) { return blockers.get(current); }

export function useVisitBlocker(blocked: boolean, warn: () => void) {
  const current = useVisits()?.current;
  useLayoutEffect(() => {
    if (!current || !blocked) return undefined;
    blockers.set(current, warn);
    return () => { if (blockers.get(current) === warn) blockers.delete(current); };
  }, [blocked, current, warn]);
}

export function visit(key: string, label: string): Visit {
  return { key, label, views: new Map(), overlay: new SettingsOverlay() };
}

/** Store only view selections (IDs, filters and layout), never drafts or records. */
export function useVisitState<T>(key: string, initial: T | (() => T)) {
  const views = useVisits()?.current.views;
  const load = () => views?.has(key) ? views.get(key) as T
    : typeof initial === 'function' ? (initial as () => T)() : initial;
  const [state, setState] = useState(() => ({ views, key, value: load() }));
  const changed = views !== state.views || key !== state.key;
  const value = changed ? load() : state.value;
  if (changed) setState({ views, key, value });
  useLayoutEffect(() => { views?.set(key, value); }, [views, key, value]);
  const update = useCallback((next: SetStateAction<T>) => {
    setState(old => {
      const updated = typeof next === 'function' ? (next as (previous: T) => T)(old.value) : next;
      return Object.is(updated, old.value) ? old : { ...old, value: updated };
    });
  }, []);
  return [value, update] as const;
}
