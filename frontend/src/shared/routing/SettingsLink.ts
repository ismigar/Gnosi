import { createContext } from 'react';

/** The settings owner flushes pending edits before opening another module. */
export const SettingsLink = createContext<((path: string) => void) | null>(null);
