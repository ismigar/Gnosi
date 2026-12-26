import { createContext, type RefObject } from 'react';

export const NewPageFocus = createContext<RefObject<string | null> | null>(null);
