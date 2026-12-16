import { useEffect, useRef, useState } from 'react';
import { changeReadingQueue, fetchReadingQueue, type QueueCommand, type ReadingQueue } from '../../../../shared/api/reading-queue';
import { subscribeWindowEvent } from '../../../../shared/platform/browser-events';
import { forgetWaitingTask } from './resourceProcessingTasks';
import { POLL_INTERVAL_MS } from './processResourceModel';

// The preflight dialog and the monitor can both change the same queue.
// Invalidate other views without sharing any response across vaults.
const refreshers = new Set<() => void>();

export function useReadingQueue(active: boolean, monitor = false) {
    const [queue, setQueue] = useState<ReadingQueue>();
    const [busy, setBusy] = useState(false);
    const [failed, setFailed] = useState('');
    const write = useRef<AbortController | null>(null);
    const read = useRef<AbortController | null>(null);
    const polling = active || Boolean(queue?.items.length);

    useEffect(() => {
        let retry: ReturnType<typeof setTimeout> | undefined;
        const refresh = async () => {
            if (read.current || write.current) return;
            clearTimeout(retry);
            const request = new AbortController();
            read.current = request;
            try {
                const response = await fetchReadingQueue(request.signal);
                if (!request.signal.aborted) setQueue(response);
            } catch {
                if (!request.signal.aborted && !polling) retry = setTimeout(() => { void refresh(); }, 5000);
            } finally { if (read.current === request) read.current = null; }
        };
        const invalidate = () => {
            if (write.current) return;
            read.current?.abort();
            read.current = null;
            void refresh();
        };
        refreshers.add(invalidate);
        void refresh();
        const unsubscribe = subscribeWindowEvent('online', invalidate);
        const focus = subscribeWindowEvent('focus', invalidate);
        const timer = polling || monitor
            ? setInterval(() => { void refresh(); }, polling ? POLL_INTERVAL_MS : 30000) : undefined;
        return () => {
            unsubscribe();
            focus();
            clearTimeout(retry);
            refreshers.delete(invalidate);
            clearInterval(timer);
            read.current?.abort();
            read.current = null;
        };
    }, [polling, monitor]);
    useEffect(() => () => { write.current?.abort(); }, []);

    async function change(command: QueueCommand): Promise<void> {
        if (write.current) return;
        read.current?.abort();
        read.current = null;
        const request = new AbortController();
        write.current = request;
        setBusy(true);
        setFailed('');
        try {
            const response = await changeReadingQueue(command, request.signal);
            if (request.signal.aborted) return;
            setQueue(response);
            refreshers.forEach(invalidate => { invalidate(); });
            if (command.action === 'remove' && command.item_id && command.source_table_id) {
                forgetWaitingTask(command.item_id, command.source_table_id);
            }
        } catch (error) {
            if (!request.signal.aborted) setFailed(error instanceof Error && error.message === 'reading_budget_below_committed_cost'
                ? 'reading_budget_below_committed_cost' : 'queue_failed');
        } finally {
            write.current = null;
            if (!request.signal.aborted) setBusy(false);
        }
    }
    return { queue, busy, failed, change };
}
