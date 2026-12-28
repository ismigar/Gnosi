import { act } from 'react';
import { expect, it, vi } from 'vitest';
import { subscribeAppEvent } from '../../../../shared/platform/app-events';
import type { GlobalSettingsModalProps } from '../types';
import { configuration, settingsDialog, snapshot, type SettingsApiFixture } from './settingsController';

interface AutosaveHarness {
  getApi: () => SettingsApiFixture;
  mount: (props?: Partial<GlobalSettingsModalProps> & { showView?: boolean }) => Promise<void>;
  advance: (milliseconds?: number) => Promise<void>;
  writes: () => SettingsApiFixture['requests'];
}

export function registerAutosaveCases({ getApi, mount, advance, writes }: AutosaveHarness) {
  it('flushes changes exactly once on close and cancels pending autosave', async () => {
    const close = vi.fn();
    await mount({ onClose: close });
    await advance();
    act(() => { snapshot().setDraft(previous => ({ ...previous, settings: { ...previous.settings, workspace_name: 'Before close' } })); });
    const configChanged = vi.fn();
    const unsubscribe = subscribeAppEvent('gnosi:config-changed', configChanged);
    try {
      await act(async () => { await snapshot().handleClose(); });
      expect(configChanged).toHaveBeenCalledOnce();
    } finally {
      unsubscribe();
    }
    await advance(1600);
    expect(close).toHaveBeenCalledOnce();
    expect(writes()).toHaveLength(3);
    expect(writes()[0]?.body).toMatchObject({ settings: { workspace_name: 'Before close' } });
  });
  it('keeps unsaved settings on a failed navigation and allows retry', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const close = vi.fn();
    await mount({ onClose: close });
    await advance();
    act(() => { snapshot().setDraft(previous => ({ ...previous, settings: { ...previous.settings, workspace_name: 'Retry' } })); });
    getApi().rejectWrites = true;
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(false); });
    expect(snapshot().draft.settings.workspace_name).toBe('Retry');
    expect(snapshot().savingStatus).toBe('error');
    expect(close).not.toHaveBeenCalled();
    getApi().rejectWrites = false;
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(true); });
    expect(snapshot().savingStatus).toBe('saved');
  });
  it('keeps partially loaded settings read-only and retries without writing placeholders', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    getApi().configResponse = () => Promise.resolve(Response.json({}, { status: 500 }));
    await mount({ showView: true });
    await advance(4000); // Include both automatic retries of the editor configuration.
    expect(settingsDialog().querySelector('fieldset.settings-content-wrap:disabled[inert]')).not.toBeNull();
    expect(settingsDialog().querySelector('.settings-main [role="alert"] button')?.closest('[inert]')).toBeNull();
    expect(snapshot().hydrationFailed).toBe(true);
    getApi().configResponse = () => Promise.resolve(Response.json(configuration));
    act(() => { settingsDialog().querySelector<HTMLButtonElement>('.settings-main [role="alert"] button')?.click(); });
    await advance();
    expect(snapshot().hydrated).toBe(true);
    expect(snapshot().draft.settings.workspace_name).toBe('Fixture');
    expect(settingsDialog().querySelector('fieldset.settings-content-wrap:is(:disabled, [inert])')).toBeNull();
    expect(writes()).toHaveLength(0);
  });
  it.each(['Second', 'Fixture'])('finishes a partial autosave before retrying %s, even on reverting to the baseline', async value => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await mount();
    await advance();
    let release: (() => void) | undefined;
    const slow = new Promise<void>(resolve => { release = resolve; });
    const completed: string[] = [];
    let first = true;
    vi.stubGlobal('fetch', vi.fn<typeof fetch>(async (input, init) => {
      const request = input instanceof Request ? input : new Request(input, init);
      const path = new URL(request.url).pathname;
      if (request.method !== 'GET' && path === '/api/config') {
        const payload = await request.clone().json() as { settings: { workspace_name: string } };
        if (payload.settings.workspace_name === 'First') await slow;
        completed.push(payload.settings.workspace_name);
      }
      if (request.method !== 'GET' && path === '/api/identity' && first) {
        first = false;
        return Response.json({}, { status: 500 });
      }
      return getApi().fetch(request);
    }));
    const edit = (name: string) => {
      act(() => { snapshot().setDraft(previous => ({ ...previous, settings: { ...previous.settings, workspace_name: name } })); });
    };
    edit('First');
    await advance();
    expect(snapshot().isSaving).toBe(true);
    edit(value);
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(false); });
    expect(completed).toEqual([]);
    await act(async () => { release?.(); await Promise.resolve(); });
    await advance(10);
    expect(snapshot().savingStatus).toBe('error');
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(true); });
    expect(completed).toEqual(['First', value]);
  });
  it('writes a reverted value when retrying a failed navigation flush', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await mount();
    await advance();
    const original = snapshot().draft;
    act(() => { snapshot().setDraft({ ...original, settings: { ...original.settings, workspace_name: 'Changed' } }); });
    getApi().rejectWrites = true;
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(false); });
    getApi().rejectWrites = false;
    act(() => { snapshot().setDraft(original); });
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(true); });
    const submissions = writes().filter(item => item.path === '/api/config');
    expect(submissions).toHaveLength(2);
    expect(submissions[1]?.body).toMatchObject({ settings: { workspace_name: 'Fixture' } });
  });
  it('still closes after a failed flush', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const close = vi.fn();
    await mount({ onClose: close });
    await advance();
    act(() => { snapshot().setDraft(previous => ({ ...previous, settings: { ...previous.settings, workspace_name: 'Failed save' } })); });
    getApi().rejectWrites = true;
    await act(async () => { await snapshot().handleClose(); });
    expect(close).toHaveBeenCalledOnce();
    expect(snapshot().isSaving).toBe(false);
  });
  it('retries a failed newsletter autosave before leaving without sending the password placeholder', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => undefined);
    await mount({ initialTab: 'reader' });
    await advance();
    getApi().rejectWrites = true;
    act(() => { snapshot().setNewsletterAccount(previous => ({ ...previous, mail_server: 'retry.invalid' })); });
    await advance();
    expect(snapshot().savingStatus).toBe('error');
    expect(writes()).toHaveLength(1);
    getApi().rejectWrites = false;
    await act(async () => { expect(await snapshot().handleClose('navigate')).toBe(true); });
    expect(writes()).toHaveLength(2);
    expect(writes()[1]).toMatchObject({ path: '/api/reader/newsletter-account', body: { mail_server: 'retry.invalid' } });
    expect(writes()[1]?.body).not.toHaveProperty('password');
  });
  it('omits an untouched POP3 password and includes an edited one', async () => {
    await mount({ initialTab: 'reader' });
    await advance();
    act(() => { snapshot().setNewsletterAccount(previous => ({ ...previous, mail_server: 'other.invalid' })); });
    await advance();
    expect(writes().find(request => request.path === '/api/reader/newsletter-account')?.body).toEqual({ mail_server: 'other.invalid', mail_port: 110, mail_ssl: 'starttls', email: 'fixture@example.invalid', delete_after_ingest: true });
    getApi().requests = [];
    act(() => { snapshot().setNewsletterAccount(previous => ({ ...previous, password: 'new-fixture-password' })); snapshot().setNewsletterPasswordDirty(true); });
    await advance();
    expect(writes().find(request => request.path === '/api/reader/newsletter-account')?.body).toMatchObject({ password: 'new-fixture-password' });
  });
}
