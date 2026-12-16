import { act } from 'react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { mountTestComponent } from '../../../../tests/mount-react';
import type { NotificationSettings } from '../../../shared/api/system';
import { NotificationsPanel } from './NotificationsPanel';

const baseSettings: NotificationSettings = {
  enabled: true,
  sound: true,
  only_when_unfocused_default: false,
  tray_on_close: false,
  quiet_hours: { enabled: false, start: '22:00', end: '08:00' },
  categories: {
    calendar: true,
    tasks: true,
    agent: true,
    scheduler: true,
    mail: false,
    system: true,
  },
};

const apiMocks = vi.hoisted(() => ({
  fetchNotificationSettings: vi.fn(),
  updateNotificationSettings: vi.fn(),
  sendTestNotification: vi.fn(),
}));

vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (_key: string, fallback?: string) => fallback ?? _key,
    i18n: { language: 'ca', resolvedLanguage: 'ca' },
  }),
}));

vi.mock('../../../shared/api/system', () => ({
  fetchNotificationSettings: apiMocks.fetchNotificationSettings,
  updateNotificationSettings: apiMocks.updateNotificationSettings,
  sendTestNotification: apiMocks.sendTestNotification,
}));

vi.mock('../../../shared/notifications/toast', () => ({
  toast: { success: vi.fn(), error: vi.fn() },
}));

describe('NotificationsPanel', () => {
  afterEach(() => {
    vi.clearAllMocks();
  });

  it('renders a visible label for every toggle and styles the test button with Gnosi classes', async () => {
    apiMocks.fetchNotificationSettings.mockResolvedValue(baseSettings);
    apiMocks.updateNotificationSettings.mockResolvedValue({ ...baseSettings, sound: false });

    const mounted = mountTestComponent(<NotificationsPanel />);
    await act(async () => {
      await Promise.resolve();
    });

    const switches = Array.from(mounted.container.querySelectorAll<HTMLElement>('[role="switch"]'));
    expect(switches).toHaveLength(11);

    const visibleLabels = Array.from(
      mounted.container.querySelectorAll<HTMLLabelElement>('label.settings-label'),
    ).map((el) => el.textContent.trim());

    expect(visibleLabels).toEqual(switches.map((sw) => sw.getAttribute('aria-label')));
    expect(visibleLabels).toContain('Enable native system notifications');
    expect(visibleLabels).toContain('Play notification sound');
    expect(visibleLabels).toContain('Calendar and meetings');
    expect(visibleLabels).toContain('Silence native popups during Quiet Hours');

    const testButton = mounted.container.querySelector<HTMLButtonElement>('button.btn-gnosi.btn-gnosi-secondary');
    expect(testButton?.textContent).toContain('Send test notification');

    const soundSwitch = switches.find((sw) => sw.getAttribute('aria-label') === 'Play notification sound');
    expect(soundSwitch).toBeDefined();
    await act(async () => {
      soundSwitch?.click();
      await Promise.resolve();
    });

    expect(apiMocks.updateNotificationSettings).toHaveBeenCalledWith({ sound: false });
  });
});
