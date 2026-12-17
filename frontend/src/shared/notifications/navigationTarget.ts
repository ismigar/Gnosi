/** Map notification action_target payloads to in-app router destinations. */
export function resolveNotificationRoute(
  actionTarget: Readonly<Record<string, unknown>> | null | undefined,
): string | null {
  if (!actionTarget) return null;
  const view = typeof actionTarget.view === 'string' ? actionTarget.view.trim().toLowerCase() : '';
  switch (view) {
    case 'calendar':
      return '/calendar';
    case 'mail':
      return '/mail';
    case 'reader':
      return '/reader';
    case 'automations':
      return '/scheduler';
    case 'agent':
      return '/';
    case 'vault': {
      const path = typeof actionTarget.path === 'string' ? actionTarget.path.trim() : '';
      return path ? `/vault?path=${encodeURIComponent(path)}` : '/vault';
    }
    default:
      return null;
  }
}
