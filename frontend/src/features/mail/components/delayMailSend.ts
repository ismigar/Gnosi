export interface PendingMailSend {
  readonly deadline: number;
  readonly undo: () => void;
  readonly sendNow: () => void;
}

const UNDO_MS = 10_000;

// No request or provider timeout starts until the decision is final.
// Unmounting the composer cancels a queued send, never retries a submitted one.
export function delayMailSend(signal: AbortSignal, show: (pending: PendingMailSend) => void) {
  return new Promise<boolean>(resolve => {
    if (signal.aborted) { resolve(false); return; }
    const finish = (send: boolean) => {
      window.clearTimeout(timer);
      signal.removeEventListener('abort', undo);
      resolve(send);
    };
    const undo = () => { finish(false); };
    const sendNow = () => { finish(true); };
    const timer = window.setTimeout(sendNow, UNDO_MS);
    signal.addEventListener('abort', undo, { once: true });
    show({ deadline: Date.now() + UNDO_MS, undo, sendNow });
  });
}
