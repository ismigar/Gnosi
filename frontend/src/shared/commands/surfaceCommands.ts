import { useLayoutEffect, useSyncExternalStore } from 'react';
import { useVisits } from '../routing/visits';

import { noActions, type SurfaceAction } from './SurfaceCommandStore';

const empty = () => noActions;
const noop = () => () => {};

export function useSurfaceCommands() {
    const commands = useVisits()?.commands;
    return useSyncExternalStore(commands?.subscribe ?? noop, commands?.read ?? empty);
}
export function useProvideSurfaceCommands(items: readonly SurfaceAction[]) {
    const commands = useVisits()?.commands;
    useLayoutEffect(() => {
        if (!commands || !items.length) return;
        commands.set(items);
        return () => { if (commands.read() === items) commands.set(noActions); };
    }, [commands, items]);
}
