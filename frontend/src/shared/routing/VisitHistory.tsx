import { emitAppEvent } from '../platform/app-events';
import { SurfaceCommands } from '../commands/SurfaceCommandStore';
import { createContext, useContext, useLayoutEffect, useMemo, useRef, useState, type PropsWithChildren, type RefObject } from 'react';
import { Visits, useVisits, visit, visitBlocker, type Trail, type VisitNavigation, type SettingsPlace } from './visits';
import { useVisitScroll } from './useVisitScroll';
import { useLocation, useNavigate, useNavigationType } from 'react-router-dom';
import { useTranslation } from 'react-i18next';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import { hasOpenModal } from '../hooks/useModalKeyboard';
import { subscribeWindowEvent } from '../platform/browser-events';

type Guard = (event: PopStateEvent) => void;
const PopGuard = createContext<RefObject<Guard | null> | null>(null);

// Mount directly inside BrowserRouter. A native traversal dispatches at Window
// in registration order. A listener attached after authentication may run
// too late, even in capture mode. Keep this slot stable across vault changes.
export function VisitGuard({ children }: PropsWithChildren) {
  const guard = useRef<Guard | null>(null);
  useLayoutEffect(() => subscribeWindowEvent('popstate', event => { guard.current?.(event); }, true), []);
  return <PopGuard.Provider value={guard}>{children}</PopGuard.Provider>;
}

function reconcile(trail: Trail, key: string, label: string, action: string): Trail {
  const active = trail.visits[trail.at];
  if (active?.key === key) return trail;
  if (action === 'POP') {
    const at = trail.visits.findIndex(item => item.key === key);
    return at < 0 ? { visits: [visit(key, label)], at: 0 } : { ...trail, at };
  }
  if (action === 'REPLACE') {
    const visits = trail.visits.map((item, index) => index === trail.at ? { ...item, key, label } : item);
    return { visits, at: trail.at };
  }
  const visits = [...trail.visits.slice(0, trail.at + 1), visit(key, label)].slice(-100);
  return { visits, at: visits.length - 1 };
}

export function VisitProvider({ children, label }: PropsWithChildren<{ label: string }>) {
  const location = useLocation();
  const { key } = location;
  const state: unknown = location.state;
  const ticket = state && typeof state === 'object' && 'knowledgeCommand' in state ? state.knowledgeCommand : undefined;
  const action = useNavigationType();
  const navigate = useNavigate();
  const [commands] = useState(() => new SurfaceCommands());
  const [stored, setStored] = useState<Trail>(() => ({ visits: [visit(key, label)], at: 0 }));
  const trail = reconcile(stored, key, label, action);
  if (trail !== stored) setStored(trail);
  const [resume, setResume] = useState<{ key: string; place: SettingsPlace }>();
  if (resume && resume.key !== key) setResume(undefined);
  const history = useMemo<VisitNavigation>(() => {
    const current = trail.visits[trail.at];
    if (!current) throw new Error('Empty visit history');
    const go = (step: -1 | 1) => {
      const warn = visitBlocker(current);
      if (warn) { warn(); return; }
      if (trail.visits[trail.at + step]) void navigate(step);
    };
    return {
      suspended: resume?.place,
      suspend() {
        const place = current.overlay.place;
        if (place) setResume({ key: current.key, place });
        current.overlay.remember();
      },
      discard() { setResume(undefined); current.overlay.remember(); },
      commands, ticket, current, next: trail.visits[trail.at + 1], previous: trail.visits[trail.at - 1], go,
      move(step) {
        const controls = current.overlay.actions;
        if (controls) {
          if (step === -1) controls.back();
          else controls.forward?.();
        } else if (!hasOpenModal()) {
          if (step === 1 && resume) {
            current.overlay.remember(resume.place);
            setResume(undefined);
            const { tab, aiSection, agentId, pluginId } = resume.place;
            emitAppEvent('open-settings', { tab, aiSection, agentId: agentId ?? undefined, pluginId: pluginId ?? undefined });
          } else go(step);
        }
      },
    };
  }, [commands, navigate, resume, ticket, trail]);

  // A browser gesture reaches popstate before BrowserRouter. While Settings
  // owns navigation, restore the current entry first, then use the same guarded
  // transition as the arrows. Never replay a PUSH, write or external action.
  const guardRef = useContext(PopGuard);
  useLayoutEffect(() => {
    if (!guardRef) return;
    const readIndex = () => {
      const entry: unknown = window.history.state;
      return entry && typeof entry === 'object' && 'idx' in entry && typeof entry.idx === 'number' ? entry.idx : undefined;
    };
    const index = readIndex();
    let restoring: -1 | 1 | undefined;
    guardRef.current = event => {
      const target = readIndex();
      if (target === undefined || index === undefined) return;
      if (restoring && target === index) {
        event.stopImmediatePropagation();
        const step = restoring;
        restoring = undefined;
        history.move(step);
        return;
      }
      if (target === index || (!visitBlocker(history.current) && !history.current.overlay.actions && !(history.suspended && target > index))) return;
      event.stopImmediatePropagation();
      restoring = target < index ? -1 : 1;
      window.history.go(index - target);
    };
    return () => { guardRef.current = null; };
  }, [guardRef, history]);

  useVisitScroll(history.current.views);
  useLayoutEffect(() => subscribeWindowEvent('keydown', event => {
    if (event.defaultPrevented || event.isComposing || event.shiftKey || event.repeat) return;
    if (event.target instanceof Element && event.target.closest('input, textarea, select, [contenteditable="true"], [data-hotkey-recorder]')) return;
    const back = event.key === 'BrowserBack' || (event.altKey && !event.metaKey && !event.ctrlKey && event.key === 'ArrowLeft');
    const forward = event.key === 'BrowserForward' || (event.altKey && !event.metaKey && !event.ctrlKey && event.key === 'ArrowRight');
    if (!back && !forward) return;
    event.preventDefault();
    history.move(back ? -1 : 1);
  }), [history]);
  return <Visits.Provider value={history}>{children}</Visits.Provider>;
}

export function VisitButtons({ back, forward, compact = false }: { back?: string; forward?: string; compact?: boolean }) {
  const history = useVisits();
  const { t } = useTranslation();
  if (!history) return null;
  const before = back ?? history.previous?.overlay.place?.label ?? history.previous?.label;
  const after = forward ?? (!back ? history.suspended?.label : undefined) ?? history.next?.overlay.place?.label ?? history.next?.label;
  const previous = before ? t('navigation.return', { destination: t(before) }) : t('shell.go_back');
  const next = after ? t('navigation.forward', { destination: t(after) }) : t('shell.go_forward');
  return <div className="gnosi-visit-buttons">
    <button type="button" disabled={!before} onClick={() => { history.move(-1); }} aria-label={previous} title={previous}>
      <ChevronLeft size={17} />{before && !compact && <span>{previous}</span>}
    </button>
    <button type="button" disabled={!after} onClick={() => { history.move(1); }} aria-label={next} title={next}>
      <ChevronRight size={17} />
    </button>
  </div>;
}
