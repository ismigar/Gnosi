import { dispatchWindowEvent } from '../../shared/platform/browser-events';
vi.mock('../../shared/notifications/toast', () => ({ toast: Object.assign(vi.fn(), { dismiss: vi.fn() }) }));
import { act } from 'react';
import { createRoot } from 'react-dom/client';
import { expect, it, vi } from 'vitest';
import { useMailEditors } from './useMailEditors';
import { MailOperations } from './MailOperations';

vi.mock('react-i18next', () => ({ useTranslation: () => ({ t: (key: string) => key }) }));

it('keeps unsent work available without replacing a newer editor or reopening a pending draft', () => {
  (globalThis as typeof globalThis & { IS_REACT_ACT_ENVIRONMENT: boolean }).IS_REACT_ACT_ENVIRONMENT = true;
  const host = document.createElement('div');
  const root = createRoot(host);
  let editors!: ReturnType<typeof useMailEditors<string>>;
  function Workspace() {
    editors = useMailEditors<string>();
    return <MailOperations editors={editors} />;
  }
  try {
    act(() => { root.render(<Workspace />); });
    act(() => { editors.open('first'); });
    const first = editors.active?.id ?? -1;
    act(() => { editors.open('replacement'); });
    expect(editors.active?.id).toBe(first);
    expect(editors.active?.data).toBe('first');
    let draft: string | null = null;
    const message = { label: 'first', draftId: () => draft };
    act(() => { editors.update(first, { ...message, phase: 'sending' }); });
    expect(editors.active).toBeUndefined();
    draft = 'saved-during-send';
    act(() => { editors.open('duplicate', draft); });
    expect(editors.items).toHaveLength(1);
    act(() => { editors.open('next'); });
    act(() => { editors.update(first, { ...message, phase: 'recover', error: 'unknown delivery' }); });
    expect(host.textContent).toContain('unknown delivery');
    expect(editors.active?.data).toBe('next');
    expect(host.querySelector('button')?.disabled).toBe(true);
    act(() => { editors.closeActive(); });
    act(() => { host.querySelector('button')?.click(); });
    expect(editors.active?.id).toBe(first);
    act(() => {
      editors.update(first, { ...message, phase: 'saving' });
      editors.open('third');
      editors.close(first);
    });
    expect(editors.active?.data).toBe('third');
    expect(editors.items).toHaveLength(1);
  } finally {
    act(() => { root.unmount(); });
  }
});

it('undoes a later archive before cancelling a queued send', async () => {
  const { offerMailUndo, registerSendUndo } = await import('./page/mailUndo');
  const send = vi.fn();
  const archive = vi.fn();
  const release = registerSendUndo(1, send);
  const undo = () => dispatchWindowEvent(new KeyboardEvent('keydown', { key: 'z', metaKey: true, cancelable: true }));
  try {
    offerMailUndo({ order: 2, label: 'Archive', undoLabel: 'Undo', undo: archive });
    undo();
    expect(archive).toHaveBeenCalledOnce();
    expect(send).not.toHaveBeenCalled();
    undo();
    expect(send).toHaveBeenCalledOnce();
  } finally {
    release();
  }
});
