import { describe, expect, it } from 'vitest';
import { pendingTurn, restoredReply } from './useRestartRecovery';

const events = [
  { type: 'stream_open' },
  { type: 'message', role: 'ai', content: 'Result', verification: { status: 'passed' } },
  { type: 'done', has_response: true },
].map((row, i) => ({ ...row, stream_id: 'stream', turn_id: 'turn', sequence: i + 1 }));

describe('restart recovery', () => {
  it('only considers the latest request for this profile within journal retention', () => {
    const request = { role: 'user', content: 'demo', turnId: 'turn', pendingStream: { profile: 'a', id: 'stream', started: Date.now() } };
    expect(pendingTurn([request], 'a')).toEqual({ turnId: 'turn', streamId: 'stream' });
    expect(pendingTurn([request], 'b')).toBeNull();
    expect(pendingTurn([request, { role: 'user', content: 'new' }], 'a')).toBeNull();
    expect(pendingTurn([{ ...request, pendingStream: { ...request.pendingStream, started: 0 } }], 'a')).toBeNull();
  });
  it('rejects gaps, other turns, failed verification and confirmation cards', () => {
    expect(restoredReply(events, 'stream', 'turn')?.content).toBe('Result');
    expect(restoredReply(events, 'stream', 'other')).toBeNull();
    expect(restoredReply(events, 'other', 'turn')).toBeNull();
    expect(restoredReply(events.slice(0, 2), 'stream', 'turn')).toBeNull();
    for (const change of [{ sequence: 5 }, { type: 'confirmation_required' }, { verification: { status: 'limited' } }]) {
      expect(restoredReply(events.map((e, i) => i === 1 ? { ...e, ...change } : e), 'stream', 'turn')).toBeNull();
    }
  });
});
