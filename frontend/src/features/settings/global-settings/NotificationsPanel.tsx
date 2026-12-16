import { useEffect, useState } from 'react';
import { Bell, Moon, Send, Volume2 } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import {
  fetchNotificationSettings,
  sendTestNotification,
  updateNotificationSettings,
  type NotificationSettings,
  type NotificationSettingsUpdate,
} from '../../../shared/api/system';
import { toast } from '../../../shared/notifications/toast';
import { FormGroup, GnosiToggle, Section } from '../../../shared/ui/settings/SettingsPrimitives';

const CATEGORY_ORDER = [
  'calendar',
  'tasks',
  'agent',
  'scheduler',
  'mail',
  'system',
] as const;

type CategoryKey = (typeof CATEGORY_ORDER)[number];

export function NotificationsPanel() {
  const { t, i18n } = useTranslation();
  const [settings, setSettings] = useState<NotificationSettings | null>(null);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [browserPermission, setBrowserPermission] = useState<NotificationPermission | null>(() => {
    if (typeof window === 'undefined' || window.electronAPI || typeof Notification === 'undefined') {
      return null;
    }
    return Notification.permission;
  });

  useEffect(() => {
    let active = true;
    void fetchNotificationSettings()
      .then((loaded) => {
        if (active) setSettings(loaded);
      })
      .catch(() => {
        if (active) {
          toast.error(t('settings.notifications.load_error', 'Could not load notification settings'));
        }
      });
    return () => {
      active = false;
    };
  }, [t]);

  const applyPatch = async (patch: NotificationSettingsUpdate) => {
    setSaving(true);
    try {
      const updated = await updateNotificationSettings(patch);
      setSettings(updated);
    } catch {
      toast.error(t('settings.notifications.save_error', 'Could not save notification settings'));
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    setTesting(true);
    try {
      await sendTestNotification(i18n.resolvedLanguage || i18n.language);
      toast.success(t('settings.notifications.test_sent', 'Test notification sent'));
    } catch {
      toast.error(t('settings.notifications.test_error', 'Could not send test notification'));
    } finally {
      setTesting(false);
    }
  };

  const handleRequestBrowserPermission = async () => {
    if (typeof Notification === 'undefined') return;
    try {
      const next = await Notification.requestPermission();
      setBrowserPermission(next);
    } catch {
      // Browser blocked or dismissed prompt.
    }
  };

  if (!settings) {
    return (
      <Section title={t('settings.tabs.notifications', 'Notifications')} icon={Bell}>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem' }}>
          {t('common.loading', 'Loading...')}
        </p>
      </Section>
    );
  }

  const enabled = settings.enabled;
  const sound = settings.sound;
  const unfocusedOnly = settings.only_when_unfocused_default;
  const trayOnClose = settings.tray_on_close;
  const categories: Partial<Record<CategoryKey, boolean>> = settings.categories ?? {};
  const quietHours = settings.quiet_hours ?? { enabled: false, start: '22:00', end: '08:00' };
  const quietEnabled = quietHours.enabled;
  const quietStart = quietHours.start;
  const quietEnd = quietHours.end;

  const categoryLabels: Record<CategoryKey, string> = {
    calendar: t('settings.notifications.category_calendar', 'Calendar and meetings'),
    tasks: t('settings.notifications.category_tasks', 'Vault tasks and reminders'),
    agent: t('settings.notifications.category_agent', 'AI agent (finished tasks and approvals)'),
    scheduler: t('settings.notifications.category_scheduler', 'Automations and podcasts'),
    mail: t('settings.notifications.category_mail', 'New mail (IMAP IDLE)'),
    system: t('settings.notifications.category_system', 'System'),
  };

  const masterLabel = t('settings.notifications.master_toggle', 'Enable native system notifications');
  const soundLabel = t('settings.notifications.sound_toggle', 'Play notification sound');
  const unfocusedLabel = t(
    'settings.notifications.unfocused_only',
    'Only show popups when Gnosi is in the background',
  );
  const trayLabel = t(
    'settings.notifications.tray_on_close',
    'Keep Gnosi running in the system tray when closing the window (Windows/Linux)',
  );
  const quietLabel = t(
    'settings.notifications.quiet_hours_toggle',
    'Silence native popups during Quiet Hours',
  );

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '20px' }}>
      <Section title={t('settings.tabs.notifications', 'Notifications')} icon={Bell}>
        <p style={{ color: 'var(--text-secondary)', fontSize: '0.86rem', marginTop: 0, marginBottom: '20px' }}>
          {t(
            'settings.notifications.description',
            'Control native desktop notifications on macOS, Windows, and Linux, as well as browser alerts.',
          )}
        </p>

        <div>
          <FormGroup label={masterLabel} horizontal>
            <GnosiToggle
              active={enabled}
              disabled={saving}
              label={masterLabel}
              onChange={() => { void applyPatch({ enabled: !enabled }); }}
            />
          </FormGroup>
          <FormGroup label={soundLabel} horizontal>
            <GnosiToggle
              active={sound}
              disabled={saving || !enabled}
              label={soundLabel}
              onChange={() => { void applyPatch({ sound: !sound }); }}
            />
          </FormGroup>
          <FormGroup label={unfocusedLabel} horizontal>
            <GnosiToggle
              active={unfocusedOnly}
              disabled={saving || !enabled}
              label={unfocusedLabel}
              onChange={() => { void applyPatch({ only_when_unfocused_default: !unfocusedOnly }); }}
            />
          </FormGroup>
          <FormGroup label={trayLabel} horizontal>
            <GnosiToggle
              active={trayOnClose}
              disabled={saving}
              label={trayLabel}
              onChange={() => { void applyPatch({ tray_on_close: !trayOnClose }); }}
            />
          </FormGroup>
        </div>

        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginTop: '14px' }}>
          <button
            type="button"
            className="btn-gnosi btn-gnosi-secondary"
            disabled={testing}
            onClick={() => { void handleTest(); }}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '6px' }}
          >
            <Send size={14} />
            <span>{t('settings.notifications.send_test', 'Send test notification')}</span>
          </button>

          {browserPermission && browserPermission !== 'granted' ? (
            <button
              type="button"
              className="btn-gnosi btn-gnosi-secondary"
              onClick={() => { void handleRequestBrowserPermission(); }}
            >
              {t('settings.notifications.enable_browser', 'Allow browser notifications')}
            </button>
          ) : null}
        </div>
      </Section>

      <Section title={t('settings.notifications.categories_title', 'Notification categories')} icon={Volume2}>
        <div>
          {CATEGORY_ORDER.map((cat) => {
            const currentVal = Boolean(categories[cat]);
            const label = categoryLabels[cat];
            return (
              <FormGroup key={cat} label={label} horizontal>
                <GnosiToggle
                  active={currentVal}
                  disabled={saving || !enabled}
                  label={label}
                  onChange={() => {
                    void applyPatch({ categories: { [cat]: !currentVal } });
                  }}
                />
              </FormGroup>
            );
          })}
        </div>
      </Section>

      <Section title={t('settings.notifications.quiet_hours_title', 'Quiet Hours')} icon={Moon}>
        <div>
          <FormGroup label={quietLabel} horizontal>
            <GnosiToggle
              active={quietEnabled}
              disabled={saving || !enabled}
              label={quietLabel}
              onChange={() => { void applyPatch({ quiet_hours: { enabled: !quietEnabled } }); }}
            />
          </FormGroup>
          {quietEnabled ? (
            <div style={{ display: 'flex', gap: '16px', alignItems: 'center', flexWrap: 'wrap' }}>
              <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.86rem', color: 'var(--text-primary)' }}>
                <span>{t('settings.notifications.quiet_start', 'From')}</span>
                <input
                  type="time"
                  className="gnosi-input"
                  value={quietStart}
                  disabled={saving}
                  onChange={(event) => {
                    void applyPatch({ quiet_hours: { start: event.target.value } });
                  }}
                />
              </label>
              <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.86rem', color: 'var(--text-primary)' }}>
                <span>{t('settings.notifications.quiet_end', 'To')}</span>
                <input
                  type="time"
                  className="gnosi-input"
                  value={quietEnd}
                  disabled={saving}
                  onChange={(event) => {
                    void applyPatch({ quiet_hours: { end: event.target.value } });
                  }}
                />
              </label>
            </div>
          ) : null}
        </div>
      </Section>
    </div>
  );
}
