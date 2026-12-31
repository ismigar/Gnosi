import { onNotificationClick } from '../../desktop/notificationClicks';
import { legacyBrowserPathToCanonical } from '../../../shared/routing/vaultRouting';
import { useVisits } from '../../../shared/routing/visits';
import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { Bell, CheckCheck, Settings } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import {
  fetchSystemNotifications,
  markAllSystemNotificationsRead,
  markSystemNotificationRead,
  subscribeNotificationEvents,
  type LiveSystemNotification,
  type SystemNotification,
} from '../../../shared/api/system';
import { resolveNotificationRoute } from '../../../shared/notifications/navigationTarget';
import { emitAppEvent } from '../../../shared/platform/app-events';

const MAX_ITEMS = 20;

export function NotificationBellMenu() {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const visits = useVisits();
  const openRoute = (target: SystemNotification['action_target']) => {
    const route = resolveNotificationRoute(target);
    if (!route) return;
    const go = () => {
      if (route === '/mail') {
        void navigate(legacyBrowserPathToCanonical(route), { state: { notification: target } });
      } else void navigate(route);
    };
    const controls = visits?.current.overlay.actions;
    if (controls) controls.leave(go);
    else go();
  };
  const openIncoming = useEffectEvent(openRoute);
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<readonly SystemNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const itemsRef = useRef<readonly SystemNotification[]>([]);
  const containerRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    itemsRef.current = items;
  }, [items]);

  useEffect(() => {
    let active = true;
    void fetchSystemNotifications({ limit: MAX_ITEMS, offset: 0 })
      .then((page) => {
        if (!active) return;
        setItems(page.items);
        setUnreadCount(page.unread_count);
      })
      .catch(() => {
        // Keep bell silent when backend is starting up.
      });

    const unsubscribeStream = subscribeNotificationEvents({
      onNotification: (incoming: LiveSystemNotification) => {
        setItems((current) => {
          if (current.some((item) => item.id === incoming.id)) return current;
          return [incoming, ...current].slice(0, MAX_ITEMS);
        });
        if (!incoming.is_read) {
          setUnreadCount((count) => count + 1);
        }
        // Web browser fallback when running outside Electron Desktop.
        if (
          typeof window !== 'undefined' &&
          !window.electronAPI &&
          incoming.deliver_os &&
          typeof Notification !== 'undefined' &&
          Notification.permission === 'granted' &&
          (!incoming.only_when_unfocused || document.visibilityState !== 'visible')
        ) {
          const webNotif = new Notification(incoming.title, {
            body: incoming.message,
            silent: Boolean(incoming.silent),
          });
          webNotif.onclick = () => {
            window.focus();
            openIncoming(incoming.action_target);
            webNotif.close();
          };
        }
      },
    });

    const unsubscribeNavigate = onNotificationClick((detail) => {
      if (detail.id) {
        const wasUnread = itemsRef.current.some((item) => item.id === detail.id && !item.is_read);
        void markSystemNotificationRead(detail.id).catch(() => {});
        setItems((current) =>
          current.map((item) => (item.id === detail.id ? { ...item, is_read: true } : item)),
        );
        if (wasUnread) {
          setUnreadCount((count) => Math.max(0, count - 1));
        }
      }
      openIncoming(detail.actionTarget);
    });

    return () => {
      active = false;
      unsubscribeStream();
      unsubscribeNavigate();
    };
  }, [navigate]);

  useEffect(() => {
    if (!open) return;
    const handleOutsideClick = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener('mousedown', handleOutsideClick);
    return () => {
      document.removeEventListener('mousedown', handleOutsideClick);
    };
  }, [open]);

  const handleOpenItem = (item: SystemNotification) => {
    if (!item.is_read) {
      setItems((current) =>
        current.map((candidate) => (candidate.id === item.id ? { ...candidate, is_read: true } : candidate)),
      );
      setUnreadCount((count) => Math.max(0, count - 1));
      void markSystemNotificationRead(item.id).catch(() => {});
    }
    setOpen(false);
    openRoute(item.action_target);
  };

  const handleMarkAllRead = async () => {
    setItems((current) => current.map((item) => ({ ...item, is_read: true })));
    setUnreadCount(0);
    await markAllSystemNotificationsRead().catch(() => {});
  };

  const handleOpenSettings = () => {
    setOpen(false);
    emitAppEvent('open-settings', { tab: 'notifications' });
  };

  const label = t('sidebar.notifications.title', 'Notifications');

  return (
    <div ref={containerRef} style={{ position: 'relative' }}>
      <button
        type="button"
        className={`app-sidebar__item ${open ? 'app-sidebar__item--active' : ''}`}
        title={label}
        aria-label={label}
        aria-expanded={open}
        onClick={() => { setOpen((prev) => !prev); }}
        style={{ position: 'relative' }}
      >
        <Bell size={16} strokeWidth={1.5} />
        {unreadCount > 0 ? (
          <span
            aria-label={t('sidebar.notifications.unread_count', '{{count}} unread', { count: unreadCount })}
            style={{
              position: 'absolute',
              top: '2px',
              right: '2px',
              minWidth: '14px',
              height: '14px',
              padding: '0 3px',
              borderRadius: '999px',
              background: 'var(--gnosi-action-bg)',
              color: '#ffffff',
              fontSize: '0.62rem',
              fontWeight: 700,
              lineHeight: '14px',
              textAlign: 'center',
            }}
          >
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        ) : null}
      </button>

      {open ? (
        <div
          role="dialog"
          aria-modal={false}
          aria-label={label}
          style={{
            position: 'fixed',
            bottom: '56px',
            left: '64px',
            width: '320px',
            maxHeight: '420px',
            display: 'flex',
            flexDirection: 'column',
            background: 'var(--bg-elevated, var(--bg-primary, #ffffff))',
            border: '1px solid var(--border-primary, #e2e8f0)',
            borderRadius: '12px',
            boxShadow: '0 12px 32px rgba(15, 23, 42, 0.16)',
            zIndex: 1200,
            overflow: 'hidden',
          }}
        >
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '10px 12px',
              borderBottom: '1px solid var(--border-primary, #e2e8f0)',
            }}
          >
            <strong style={{ fontSize: '0.88rem' }}>{label}</strong>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
              {unreadCount > 0 ? (
                <button
                  type="button"
                  title={t('sidebar.notifications.mark_all_read', 'Mark all as read')}
                  aria-label={t('sidebar.notifications.mark_all_read', 'Mark all as read')}
                  onClick={() => { void handleMarkAllRead(); }}
                  style={{
                    background: 'transparent',
                    border: 'none',
                    color: 'var(--text-secondary)',
                    cursor: 'pointer',
                    padding: '4px',
                  }}
                >
                  <CheckCheck size={15} />
                </button>
              ) : null}
              <button
                type="button"
                title={t('sidebar.notifications.open_settings', 'Notification settings')}
                aria-label={t('sidebar.notifications.open_settings', 'Notification settings')}
                onClick={handleOpenSettings}
                style={{
                  background: 'transparent',
                  border: 'none',
                  color: 'var(--text-secondary)',
                  cursor: 'pointer',
                  padding: '4px',
                }}
              >
                <Settings size={15} />
              </button>
            </div>
          </div>

          <div style={{ overflowY: 'auto', flex: 1 }}>
            {items.length === 0 ? (
              <div style={{ padding: '20px 14px', textAlign: 'center', color: 'var(--text-secondary)', fontSize: '0.84rem' }}>
                {t('sidebar.notifications.empty', 'No notifications yet')}
              </div>
            ) : (
              items.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => { handleOpenItem(item); }}
                  style={{
                    width: '100%',
                    textAlign: 'left',
                    padding: '10px 12px',
                    border: 'none',
                    borderBottom: '1px solid var(--border-subtle, var(--border-primary, #f1f5f9))',
                    background: item.is_read
                      ? 'transparent'
                      : 'var(--bg-subtle, rgba(37, 99, 235, 0.06))',
                    cursor: 'pointer',
                    display: 'flex',
                    flexDirection: 'column',
                    gap: '3px',
                  }}
                >
                  <span style={{ fontSize: '0.84rem', fontWeight: item.is_read ? 500 : 600, color: 'var(--text-primary)' }}>
                    {item.title}
                  </span>
                  {item.message ? (
                    <span style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', lineHeight: 1.35 }}>
                      {item.message.slice(0, 140)}
                    </span>
                  ) : null}
                </button>
              ))
            )}
          </div>
        </div>
      ) : null}
    </div>
  );
}
