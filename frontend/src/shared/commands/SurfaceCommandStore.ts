export interface SurfaceAction {
    readonly id: string;
    readonly title: string;
    readonly run: () => void;
}

export const noActions: readonly SurfaceAction[] = [];

/** A window's mounted document owns its actions, including their permission checks. */
export class SurfaceCommands {
    private actions = noActions;
    private pending?: { ticket: number; id: string };
    private nextTicket = 0;
    private dispatch?: (id: string) => void;

    // Lazy loading must not race a timer or repeat commands on back/refresh.
    knowledge(id: string, open: (ticket: number) => void) {
        if (this.dispatch) { this.dispatch(id); return; }
        this.pending = { ticket: ++this.nextTicket, id };
        open(this.nextTicket);
    }
    bindKnowledge(dispatch: (id: string) => void, ticket: unknown) {
        this.dispatch = dispatch;
        if (this.pending && this.pending.ticket === ticket) {
            const { id } = this.pending;
            delete this.pending;
            dispatch(id);
        }
        return () => { if (this.dispatch === dispatch) delete this.dispatch; };
    }

    private readonly subscribers = new Set<() => void>();
    subscribe = (changed: () => void) => {
        this.subscribers.add(changed);
        return () => { this.subscribers.delete(changed); };
    };
    read = () => this.actions;
    set(actions: readonly SurfaceAction[]) {
        this.actions = actions;
        this.subscribers.forEach(changed => { changed(); });
    }
}
