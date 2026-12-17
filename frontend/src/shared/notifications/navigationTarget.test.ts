import { describe, expect, it } from 'vitest';
import { resolveNotificationRoute } from './navigationTarget';

describe('resolveNotificationRoute', () => {
  it('maps supported notification views to canonical routes', () => {
    expect(resolveNotificationRoute({ view: 'calendar', event_id: 'ev-1' })).toBe('/calendar');
    expect(resolveNotificationRoute({ view: 'mail', account: 'a@b.com' })).toBe('/mail');
    expect(resolveNotificationRoute({ view: 'reader', tab: 'podcasts' })).toBe('/reader');
    expect(resolveNotificationRoute({ view: 'automations', task: 'sync' })).toBe('/scheduler');
    expect(resolveNotificationRoute({ view: 'agent', session_id: 's-1' })).toBe('/');
    expect(resolveNotificationRoute({ view: 'vault', path: 'tasks/report.md' })).toBe(
      '/vault?path=tasks%2Freport.md',
    );
    expect(resolveNotificationRoute({ view: 'vault' })).toBe('/vault');
  });

  it('returns null for missing or unknown targets', () => {
    expect(resolveNotificationRoute(null)).toBeNull();
    expect(resolveNotificationRoute({})).toBeNull();
    expect(resolveNotificationRoute({ view: 'unknown' })).toBeNull();
  });
});
