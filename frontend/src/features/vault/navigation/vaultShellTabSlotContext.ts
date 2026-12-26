import { createContext } from 'react';

export interface VaultShellTabSlotContextValue {
    readonly tabSlotEl: HTMLDivElement | null;
    readonly setTabsInHeader: (active: boolean) => void;
}

export const VaultShellTabSlotContext = createContext<VaultShellTabSlotContextValue | null>(null);
