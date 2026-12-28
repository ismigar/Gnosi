import { subscribeElementEvent } from '../../../shared/platform/browser-events';
import { useLayoutEffect, useRef, useState, type RefObject } from 'react';
import { useNavigate } from 'react-router-dom';
import { aiLabel } from '../../../shared/commands/aiSections';
import { isActiveModalScope } from '../../../shared/hooks/useModalKeyboard';
import { useVisits, type SettingsPlace } from '../../../shared/routing/visits';
import { pluginForSettingsTab } from './pluginSettingsNavigation';
import type { SettingsController } from './useGlobalSettingsController';

interface Session {
  readonly tabs: string[];
  readonly index: number;
}
interface Position { scroll: number; focus?: string }
function label(tab: string, aiSection: string) {
  if (tab === 'ai') return aiLabel(aiSection);
  const plugin = pluginForSettingsTab(tab);
  return plugin ? 'settings.plugins.catalog.' + plugin + '.name' : 'settings.tabs.' + tab;
}

export function useSettingsHistory(context: SettingsController, main: RefObject<HTMLElement | null>, profileBack?: () => void) {
  const { activeTab, aiSection, initialAgentId, panelRef, setActiveTab, setAddAccountType, handleClose, isOpen } = context;
  const history = useVisits();
  const overlay = history?.current.overlay;
  const views = history?.current.views;
  const navigate = useNavigate();
  const [trail, setTrail] = useState<Session>(() =>
    (overlay?.place && views?.get('settings.trail') as Session | undefined) ?? { tabs: [activeTab], index: 0 });
  const [positions] = useState(() => (overlay?.place && views?.get('settings.positions') as Map<string, Position> | undefined) ?? new Map<string, Position>());
  const leaving = useRef(false);
  const queued = useRef<(() => void) | null>(null);
  const live = useRef(false);
  useLayoutEffect(() => { live.current = true; return () => { live.current = false; }; }, []);

  if (trail.tabs[trail.index] !== activeTab && !['automations', 'operations'].includes(aiSection)) {
    const tabs = [...trail.tabs.slice(0, trail.index + 1), activeTab].slice(-30);
    setTrail({ tabs, index: tabs.length - 1 });
  }
  const previous = trail.tabs[trail.index - 1];
  const next = trail.tabs[trail.index + 1];
  const select = (tab: string, offset: number) => {
    setTrail({ ...trail, index: trail.index + offset });
    setAddAccountType(null);
    setActiveTab(tab);
  };
  const top = () => panelRef.current && isActiveModalScope(panelRef.current);
  const leave = (action: () => void) => {
    if (!top() || leaving.current) return;
    if ((!context.hydrated && !context.hydrationFailed) || context.isSaving) {
      queued.current = action;
      return;
    }
    const redirect = aiSection === 'automations' || aiSection === 'operations';
    const place: SettingsPlace = redirect ? { tab: 'plugins', label: 'settings.tabs.plugins' } : {
      tab: activeTab, aiSection, agentId: initialAgentId, pluginId: pluginForSettingsTab(activeTab), label: label(activeTab, aiSection),
    };
    leaving.current = true;
    void handleClose('navigate').then(ok => {
      leaving.current = false;
      if (!ok || !live.current) return;
      if (overlay) {
        overlay.remember(place);
        views?.set('settings.trail', trail);
        views?.set('settings.positions', positions);
      }
      overlay?.release();
      context.onClose(true);
      action();
    });
  };
  useLayoutEffect(() => {
    if ((context.hydrated || context.hydrationFailed) && !context.isSaving && queued.current) {
      const action = queued.current;
      queued.current = null;
      if (context.savingStatus !== 'error') leave(action);
    }
  });
  const open = (path: string) => { leave(() => { void navigate(path); }); };

  useLayoutEffect(() => {
    if (!overlay || !isOpen) return;
    const close = () => {
      if (!top() || leaving.current) return;
      overlay.remember();
      void handleClose();
    };
    return overlay.bind({
      close, leave, active: () => Boolean(top() && !leaving.current),
      select(place) {
        if (!top() || leaving.current) return;
        setAddAccountType(null);
        setActiveTab(place.tab);
        if (place.aiSection) context.setAiSection(place.aiSection);
        if (pluginForSettingsTab(place.tab) || ['api', 'plugins'].includes(place.tab)) context.setIsAdvancedOpen(true);
      },
      back() {
        if (!top()) return;
        if (profileBack) profileBack();
        else if (previous) select(previous, -1);
        else leave(() => { history.suspend(); });
      },
      forward: next ? () => { if (top()) select(next, 1); }
        : history.next ? () => { leave(() => { history.go(1); }); } : undefined,
    });
  });

  // Lazy panels can mount after the first layout pass. Restore only once the
  // requested control is present, and stop as soon as the user takes over.
  useLayoutEffect(() => {
    const panel = main.current;
    if (!panel || !isOpen) return;
    const key = activeTab === 'ai' ? activeTab + '/' + aiSection : activeTab;
    const saved = positions.get(key);
    let waiting = Boolean(saved);
    const observer = new MutationObserver(restore);
    function stop() { waiting = false; observer.disconnect(); }
    function restore() {
      if (!panel || !saved || !waiting) return;
      // A mounted control may still be disabled during hydration, or the
      // matching button may belong to a hidden assistant editor.
      const focus = saved.focus ? Array.from(panel.querySelectorAll<HTMLElement>(saved.focus))
        .find(node => !node.matches(':disabled') && !node.closest('[hidden], [inert]') && node.getClientRects().length > 0) : null;
      panel.scrollTop = saved.scroll;
      if (focus) focus.focus({ preventScroll: true });
      if ((!saved.focus || (focus && document.activeElement === focus)) && Math.abs(panel.scrollTop - saved.scroll) < 2) stop();
    }
    const position: Position = { scroll: saved?.scroll ?? 0, focus: saved?.focus };
    const remember = () => {
      if (!waiting) position.scroll = panel.scrollTop;
    };
    const onFocus = (event: Event) => {
      if (!(event.target instanceof HTMLElement)) return;
      const plugin = event.target.closest<HTMLElement>('.settings-plugin-item');
      if (plugin?.id) position.focus = '#' + CSS.escape(plugin.id) + (event.target.closest('a') ? ' a' : ' button');
      else if (event.target.closest('[data-settings-activity]')) position.focus = '[data-settings-activity]';
    };
    if (!saved && panel.scrollTop !== 0) panel.scrollTo({ top: 0 });
    if (waiting) {
      observer.observe(panel, { childList: true, subtree: true, attributes: true, attributeFilter: ['disabled', 'hidden', 'inert', 'style', 'class'] });
      restore();
    }
    const clean = [
      subscribeElementEvent(panel, 'focusin', onFocus),
      subscribeElementEvent(panel, 'scroll', remember),
      subscribeElementEvent(panel, 'pointerdown', stop),
      subscribeElementEvent(panel, 'keydown', stop),
    ];
    return () => {
      positions.set(key, position);
      stop();
      clean.forEach(unsubscribe => { unsubscribe(); });
    };
  }, [activeTab, aiSection, isOpen, main, positions]);
  return {
    open,
    back: previous ? label(previous, aiSection) : history?.current.label,
    forward: next ? label(next, aiSection) : undefined,
  };
}
