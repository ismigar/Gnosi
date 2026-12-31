import { useRef, useState } from 'react';

// Operations that create something must not announce success until confirmed.
export function usePendingMailActions(identity: string | null) {
  const active = useRef(new Set<string>());
  const [pending, setPending] = useState<ReadonlySet<string>>(new Set());
  const key = (action: string) => JSON.stringify([identity, action]);
  const busy = (action: string) => pending.has(key(action));
  async function run(action: string, operation: () => Promise<unknown>) {
    const id = key(action);
    if (active.current.has(id)) return;
    active.current.add(id);
    setPending(new Set(active.current));
    try {
      await operation();
    } finally {
      active.current.delete(id);
      setPending(new Set(active.current));
    }
  }
  return { busy, run };
}
