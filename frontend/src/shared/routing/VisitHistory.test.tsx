import { dispatchWindowEvent, subscribeWindowEvent } from '../platform/browser-events';
import { subscribeAppEvent } from '../platform/app-events';
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { MemoryRouter, useLocation, useNavigate } from 'react-router-dom';
import { expect, it, vi } from 'vitest';
import { VisitProvider, VisitButtons, VisitGuard } from './VisitHistory';
import { useVisitBlocker, useVisitState, useVisits } from './visits';

vi.mock('react-i18next', () => ({
  useTranslation: () => ({ t: (key: string, values?: { destination: string }) => values?.destination ?? key }),
}));

function Screen() {
  const navigate = useNavigate();
  const location = useLocation();
  const history = useVisits();
  const [filter, setFilter] = useVisitState('plugins.filter', 'all');
  return <>
    <output>{location.pathname}{location.search} {filter}</output>
    <VisitButtons />
    <button id="suspend" onClick={() => {
      history?.current.overlay.remember({ tab: 'ai', aiSection: 'models', label: 'Models' });
      history?.suspend();
    }}>Dismiss with Back</button>
    <button id="leave" onClick={() => {
      history?.current.overlay.remember({ tab: 'ai', aiSection: 'models', label: 'Models' });
      void navigate('/dashboard');
    }}>Activity</button>
    <button id="filter" onClick={() => { setFilter('active'); }}>Filter</button>
    <button id="runs" onClick={() => { void navigate('/dashboard?tab=history', { replace: true }); }}>Runs</button>
    <button id="new" onClick={() => { void navigate('/calendar'); }}>Calendar</button>
  </>;
}

function Shell({ vault }: { vault: string }) {
  const location = useLocation();
  return <VisitProvider key={vault} label={location.pathname}><Screen /></VisitProvider>;
}

it('restores a settings origin across identical routes and tab replaces, discards branches and isolates vaults', async () => {
  const container = document.createElement('div');
  const root = createRoot(container);
  const render = (vault: string) => act(async () => {
    root.render(<MemoryRouter initialEntries={['/dashboard']}><Shell vault={vault} /></MemoryRouter>);
    await Promise.resolve();
  });
  const click = (selector: string) => act(async () => { container.querySelector<HTMLButtonElement>(selector)?.click(); await Promise.resolve(); });
  const current = () => container.querySelector('output')?.textContent;
  const previous = '.gnosi-visit-buttons button:first-child';
  const next = '.gnosi-visit-buttons button:last-child';
  const disabled = (selector: string) => container.querySelector<HTMLButtonElement>(selector)?.disabled;
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  try {
    await render('alpha');
    await click('#filter');
    await click('#leave');
    await click('#runs');
    expect(current()).toBe('/dashboard?tab=history all');
    expect(container.querySelector(previous)?.getAttribute('aria-label')).toBe('Models');
    await click(previous);
    expect(current()).toBe('/dashboard active');
    await click(next);
    expect(current()).toBe('/dashboard?tab=history all');
    await click(previous);
    await click('#new');
    expect(disabled(next)).toBe(true);
    await click('#filter');
    await render('beta');
    expect(current()).toBe('/calendar all');
    expect(disabled(previous)).toBe(true);
    expect(disabled(next)).toBe(true);
  } finally {
    act(() => { root.unmount(); });
    vi.unstubAllGlobals();
  }
});

it('reopens the directly visited settings section on Forward and guards native Back until the overlay can leave', async () => {
  const container = document.createElement('div');
  const root = createRoot(container);
  const reopened = vi.fn();
  const back = vi.fn();
  const nextListener = vi.fn();
  let stopListening: (() => void) | undefined;
  const unsubscribe = subscribeAppEvent('open-settings', reopened);
  const original = window.history.state as unknown;
  const go = vi.spyOn(window.history, 'go').mockImplementation(() => undefined);
  const pop = (idx: number) => {
    window.history.replaceState({ idx }, '');
    dispatchWindowEvent(new PopStateEvent('popstate', { state: { idx } }));
  };
  function Dialog() {
    const history = useVisits();
    return <button id="dialog" onClick={() => {
      history?.current.overlay.bind({ back, close: vi.fn(), select: vi.fn(), leave: vi.fn(), active: () => true });
    }}>Settings</button>;
  }
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  try {
    window.history.replaceState({ idx: 1 }, '');
    await act(async () => {
      root.render(<MemoryRouter><VisitGuard><VisitProvider label="Home"><Screen /><Dialog /></VisitProvider></VisitGuard></MemoryRouter>);
      await Promise.resolve();
    });
    const click = (selector: string) => { act(() => { container.querySelector<HTMLButtonElement>(selector)?.click(); }); };
    click('#suspend');
    click('.gnosi-visit-buttons button:last-child');
    expect(reopened.mock.calls[0]?.[0]).toMatchObject({ tab: 'ai', aiSection: 'models' });
    click('#dialog');
    stopListening = subscribeWindowEvent('popstate', nextListener);
    pop(0);
    expect(go).toHaveBeenCalledWith(1);
    expect(back).not.toHaveBeenCalled();
    pop(1);
    expect(back).toHaveBeenCalledOnce();
    expect(nextListener).not.toHaveBeenCalled();
  } finally {
    stopListening?.();
    window.history.replaceState(original, '');
    go.mockRestore();
    unsubscribe();
    act(() => { root.unmount(); });
    vi.unstubAllGlobals();
  }
});

it('protects background work on keyboard and native history traversal until released', () => {
  const host = document.createElement('div');
  const root = createRoot(host);
  const original = window.history.state as unknown;
  const go = vi.spyOn(window.history, 'go').mockImplementation(() => undefined);
  const warn = vi.fn();
  function Pending({ busy }: { busy: boolean }) {
    useVisitBlocker(busy, warn);
    return <Screen />;
  }
  const render = (busy: boolean) => { act(() => {
    root.render(<MemoryRouter><VisitGuard><VisitProvider label="Mail"><Pending busy={busy} /></VisitProvider></VisitGuard></MemoryRouter>);
  }); };
  const back = () => window.dispatchEvent(new KeyboardEvent('keydown', { key: 'ArrowLeft', altKey: true }));
  const pop = (idx: number) => {
    window.history.replaceState({ idx }, '');
    window.dispatchEvent(new PopStateEvent('popstate', { state: { idx } }));
  };
  vi.stubGlobal('IS_REACT_ACT_ENVIRONMENT', true);
  try {
    window.history.replaceState({ idx: 1 }, '');
    render(true);
    back();
    expect(warn).toHaveBeenCalledOnce();
    pop(0);
    expect(go).toHaveBeenCalledWith(1);
    pop(1);
    expect(warn).toHaveBeenCalledTimes(2);
    render(false);
    back();
    pop(0);
    expect(warn).toHaveBeenCalledTimes(2);
    expect(go).toHaveBeenCalledOnce();
  } finally {
    window.history.replaceState(original, '');
    go.mockRestore();
    act(() => { root.unmount(); });
    vi.unstubAllGlobals();
  }
});
