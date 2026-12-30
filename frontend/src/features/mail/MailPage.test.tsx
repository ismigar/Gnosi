import { act, type ReactNode } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { ApiProvider } from '../../shared/api/ApiProvider';
import { queryClient } from '../../shared/api/query-client';
import { dispatchWindowEvent } from '../../shared/platform/browser-events';
import MailPage from './MailPage';
import type {
  MailAccount,
  MailComposeData,
  MailPageMessage,
  MailUndoExtra,
} from './page/mailPageModel';


vi.mock('../../shared/api/contacts', () => ({ fetchContacts: vi.fn(() => Promise.resolve([])) }));

type FetchIntegrations = typeof import('../../shared/api/integrations').fetchIntegrations;
type FetchMailCounts = typeof import('../../shared/api/mail').fetchMailCounts;
type MoveMailMessage = typeof import('../../shared/api/mail').moveMailMessage;
type ToastCall = (message: ReactNode, options?: unknown) => unknown;


interface MailSidebarMockProps {
  readonly accounts: readonly MailAccount[];
  readonly counts: Readonly<Record<string, { readonly unread: number } | undefined>>;
  readonly onCompose: () => void;
  readonly onSelectFolder: (folder: string) => void;
}


interface MailListMockProps {
  readonly onBatchDone: () => void;
  readonly onMessagesLoaded: (messages: readonly MailPageMessage[]) => void;
  readonly onRecordAction: (
    type: string,
    mailId: string,
    email: string,
    extra?: MailUndoExtra,
    mail?: MailPageMessage,
  ) => void;
  readonly onSelectMail: (mail: MailPageMessage | null) => void;
  readonly removedMail: MailPageMessage | null;
}


interface MailViewerMockProps {
  readonly mail: MailPageMessage | null;
  readonly onActionDone: (
    mailId?: string,
    actionType?: string,
    email?: string,
    extra?: MailUndoExtra,
    mail?: MailPageMessage,
  ) => void;
  readonly onClose: () => void;
}


interface MailComposerMockProps extends MailComposeData {
  readonly accounts: readonly MailAccount[];
  readonly onClose: () => void;
}


const regularMail: MailPageMessage = {
  account: 'primary@example.test',
  id: 'mail-1',
  source: 'gmail',
  subject: 'First message',
};
const adjacentMessage: MailPageMessage = {
  account: 'primary@example.test',
  id: 'mail-2',
  source: 'gmail',
  subject: 'Second message',
};
const draftMail: MailPageMessage = {
  body_text: 'Draft body',
  cc: 'copy@example.test',
  id: 'draft-1',
  recipient: 'reader@example.test',
  source: 'vault',
  subject: '(Esborrany)',
  type: 'Draft',
};


const mocks = vi.hoisted(() => {
  const toast = Object.assign(vi.fn<ToastCall>(), {
    dismiss: vi.fn<(id?: string) => void>(),
    error: vi.fn<(message: unknown) => void>(),
    success: vi.fn<(message: unknown) => void>(),
  });
  return {
    compact: false,
    fetchIntegrations: vi.fn<FetchIntegrations>(),
    fetchMailCounts: vi.fn<FetchMailCounts>(),
    logError: vi.fn<(scope: string, error: unknown) => void>(),
    moveMailMessage: vi.fn<MoveMailMessage>(),
    toast,
  };
});


vi.mock('react-i18next', () => ({
  useTranslation: () => ({
    t: (key: string, fallback?: string): string => fallback ?? key,
  }),
}));


vi.mock('./hooks/useMailTags', () => ({
  MailTagsProvider: ({ children }: { readonly children: ReactNode }) => children,
}));


vi.mock('../../shared/notifications/notifyError', () => ({ logError: mocks.logError }));
vi.mock('../../shared/notifications/toast', () => ({ toast: mocks.toast }));


vi.mock('../../shared/api/integrations', () => ({
  fetchIntegrations: mocks.fetchIntegrations,
}));


vi.mock('../../shared/api/mail', () => ({
  fetchMailCounts: mocks.fetchMailCounts,
  moveMailMessage: mocks.moveMailMessage,
}));


vi.mock('../../shared/ui/layout/AppHeader', () => ({
  AppHeader: ({
    children,
    title,
  }: {
    readonly children?: ReactNode;
    readonly title: string;
  }) => <header><span>{title}</span>{children}</header>,
}));


vi.mock('./components/MailSidebar', () => ({
  default: ({
    accounts,
    counts,
    onCompose,
    onSelectFolder,
  }: MailSidebarMockProps) => (
    <aside aria-label="mail-sidebar">
      <span>accounts:{String(accounts.length)}</span>
      <span>unread:{String(counts.INBOX?.unread ?? 0)}</span>
      <button type="button" onClick={onCompose}>compose</button>
      <button type="button" onClick={() => { onSelectFolder('SENT'); }}>sent</button>
    </aside>
  ),
}));


vi.mock('./components/MailList', () => ({
  default: ({
    onBatchDone,
    onMessagesLoaded,
    onRecordAction,
    onSelectMail,
    removedMail,
  }: MailListMockProps) => (
    <section aria-label="mail-list">
      <span>removed:{removedMail?.id ?? 'none'}</span>
      <button type="button" onClick={onBatchDone}>refresh counts</button>
      <button
        type="button"
        onClick={() => { onMessagesLoaded([regularMail, adjacentMessage]); }}
      >
        load messages
      </button>
      <button type="button" onClick={() => { onSelectMail(regularMail); }}>
        select regular
      </button>
      <button type="button" onClick={() => { onSelectMail(draftMail); }}>
        select draft
      </button>
      <button
        type="button"
        onClick={() => {
          onRecordAction('archive', 'mail-1', 'primary@example.test', {
            imap_folder: 'INBOX',
            imap_uid: '42',
          }, regularMail);
        }}
      >
        archive selected
      </button>
    </section>
  ),
}));


vi.mock('./components/MailViewer', () => ({
  default: ({ mail, onActionDone, onClose }: MailViewerMockProps) => (
    <section aria-label="mail-viewer">
      <span>viewer:{mail?.id ?? 'none'}</span>
      <button type="button" onClick={onClose}>close viewer</button>
      <button
        type="button"
        onClick={() => {
          onActionDone(mail?.id, 'archive', 'primary@example.test', {
            imap_folder: 'INBOX',
            imap_uid: '42',
          }, mail ?? undefined);
        }}
      >
        archive viewer
      </button>
    </section>
  ),
}));


vi.mock('./components/MailComposer', () => ({
  default: ({ accounts, initialBody, initialSubject, initialTo, onClose }: MailComposerMockProps) => (
    <section aria-label="mail-composer">
      <span>identities:{String(accounts.length)}</span>
      <span>to:{initialTo ?? ''}</span>
      <span>subject:{initialSubject ?? ''}</span>
      <span>body:{initialBody ?? ''}</span>
      <button type="button" onClick={onClose}>close composer</button>
    </section>
  ),
}));


const reactTestGlobal = globalThis as typeof globalThis & {
  IS_REACT_ACT_ENVIRONMENT: boolean;
};
reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;


let container: HTMLDivElement;
let root: Root;


function button(label: string): HTMLButtonElement {
  const match = [...container.querySelectorAll('button')]
    .find((candidate) => candidate.textContent === label);
  if (!match) throw new Error(`Button not found: ${label}`);
  return match;
}


function buttonByLabel(label: string): HTMLButtonElement {
  const match = container.querySelector(`button[aria-label="${label}"]`);
  if (!(match instanceof HTMLButtonElement)) {
    throw new Error(`Button not found by label: ${label}`);
  }
  return match;
}


async function settle(): Promise<void> {
  // Batched query observers notify on the next task.
  await new Promise(resolve => setTimeout(resolve, 0));
}


async function waitForUnread(value: number): Promise<void> {
  await vi.waitFor(async () => {
    await act(settle);
    expect(container.textContent).toContain(`unread:${String(value)}`);
  });
}

async function renderPage(): Promise<void> {
  act(() => {
    root.render(<ApiProvider><MailPage /></ApiProvider>);
  });
  await act(settle);
}


beforeEach(() => {
  queryClient.clear();
  mocks.compact = false;
  mocks.fetchIntegrations.mockReset();
  mocks.fetchMailCounts.mockReset();
  mocks.logError.mockReset();
  mocks.moveMailMessage.mockReset();
  mocks.toast.mockReset();
  mocks.toast.dismiss.mockReset();
  mocks.toast.error.mockReset();
  mocks.toast.success.mockReset();
  mocks.fetchIntegrations.mockResolvedValue({
    default_mail: 'primary@example.test',
    emails: [{ username: 'imap@example.test' }],
    mail_accounts: [{
      aliases: [{ display_name: 'Alias', email: 'alias@example.test' }],
      email: 'primary@example.test',
      subject_prefix: '[GNOSI] ',
    }, {
      email: 'PRIMARY@example.test',
    }],
  });
  mocks.fetchMailCounts.mockResolvedValue({
    INBOX: { total: 5, unread: 2 },
  });
  mocks.moveMailMessage.mockResolvedValue({ status: 'success' });
  vi.stubGlobal('matchMedia', (query: string) => ({
    matches: mocks.compact && query === '(max-width: 768px)',
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }));
  container = document.createElement('div');
  document.body.appendChild(container);
  root = createRoot(container);
});


afterEach(() => {
  act(() => {
    root.unmount();
  });
  container.remove();
  vi.unstubAllGlobals();
});


describe('MailPage', () => {
  it('publishes available counts while another account is pending and reports its failure', async () => {
    mocks.fetchIntegrations.mockResolvedValue({ emails: [
      { email: 'one@example.test' }, { email: 'two@example.test' },
    ] });
    let rejectSlow!: (error: Error) => void;
    const slow = new Promise<Awaited<ReturnType<FetchMailCounts>>>((_resolve, reject) => { rejectSlow = reject; });
    mocks.fetchMailCounts.mockImplementation(email => email === 'one@example.test'
      ? Promise.resolve({ INBOX: { total: 10, unread: 4 } })
      : slow);
    await renderPage();
    await waitForUnread(4);
    expect(container.querySelector('[data-mail-counts-status=pending]')).not.toBeNull();
    expect(container.querySelector('[data-mail-count-account="two@example.test"]')?.textContent).toContain('Updating');
    await act(async () => { rejectSlow(new Error('Unavailable')); await settle(); });
    await waitForUnread(4);
    await vi.waitFor(async () => {
      await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
      expect(container.querySelector('[data-mail-counts-status=unavailable]')).not.toBeNull();
    });
    expect(container.querySelector('[data-mail-count-account="two@example.test"]')?.textContent).toContain('Unavailable');
    expect(container.textContent).not.toContain('Previous count retained');
  });

  it('keeps a previous count visibly stale through a failed refresh and replaces it on retry', async () => {
    mocks.fetchIntegrations.mockResolvedValue({ emails: [
      { email: 'one@example.test' }, { email: 'two@example.test' },
    ] });
    mocks.fetchMailCounts.mockImplementation(email => Promise.resolve({
      INBOX: { total: 20, unread: email === 'one@example.test' ? 4 : 7 },
    }));
    await renderPage();
    await waitForUnread(11);
    expect(container.querySelector('[data-mail-counts-status]')).toBeNull();
    let rejectSlow!: (error: Error) => void;
    const slow = new Promise<Awaited<ReturnType<FetchMailCounts>>>((_resolve, reject) => { rejectSlow = reject; });
    mocks.fetchMailCounts.mockImplementation(email => email === 'one@example.test'
      ? Promise.resolve({ INBOX: { total: 20, unread: 6 } })
      : slow);
    await act(async () => { button('refresh counts').click(); await settle(); });
    await waitForUnread(13);
    expect(container.querySelector('[data-mail-counts-status]')).toBeNull();
    await act(async () => { rejectSlow(new Error('Unavailable')); await settle(); });
    await waitForUnread(13);
    await vi.waitFor(async () => {
      await act(async () => { await new Promise(resolve => setTimeout(resolve, 0)); });
      expect(container.querySelector('[data-mail-counts-status=unavailable]')).not.toBeNull();
    });
    expect(container.querySelector('[data-mail-count-account="two@example.test"]')?.textContent).toContain('Previous count retained');
    mocks.fetchMailCounts.mockImplementation(email => Promise.resolve({
      INBOX: { total: 20, unread: email === 'one@example.test' ? 6 : 9 },
    }));
    await act(async () => { button('Retry').click(); await settle(); });
    await waitForUnread(15);
    expect(container.querySelector('[data-mail-counts-status]')).toBeNull();
  });

  it('loads, deduplicates, selects the default account, and composes with aliases', async () => {
    await renderPage();
    expect(container.textContent).toContain('accounts:2');
    await waitForUnread(2);

    await act(async () => {
      button('compose').click();
      await vi.dynamicImportSettled();
    });

    expect(container.textContent).toContain('identities:3');
    expect(container.textContent).toContain('subject:[GNOSI] ');
  });

  it('navigates to an adjacent message and undoes an archive with Command-Z', async () => {
    await renderPage();
    act(() => {
      button('load messages').click();
    });
    await act(async () => {
      button('select regular').click();
      await vi.dynamicImportSettled();
    });
    expect(container.textContent).toContain('viewer:mail-1');

    act(() => {
      button('archive viewer').click();
    });
    expect(container.textContent).toContain('viewer:mail-2');
    expect(container.textContent).toContain('removed:mail-1');

    await act(async () => {
      dispatchWindowEvent(new KeyboardEvent('keydown', {
        bubbles: true,
        key: 'z',
        metaKey: true,
      }));
      await settle();
    });

    expect(mocks.moveMailMessage).toHaveBeenCalledTimes(1);
    const call = mocks.moveMailMessage.mock.calls[0];
    if (!call) throw new Error('Undo request was not captured');
    expect(call[0]).toBe('mail-1');
    expect(call[1]).toBe('primary@example.test');
    expect(call[2]).toEqual({
      imap_folder: 'INBOX',
      imap_uid: '42',
      target_folder: 'INBOX',
    });
  });

  it('opens Vault drafts in the composer and closes the viewer with Escape', async () => {
    await renderPage();
    await act(async () => {
      button('select draft').click();
      await vi.dynamicImportSettled();
    });
    expect(container.textContent).toContain('to:reader@example.test');
    expect(container.textContent).toContain('subject:');
    expect(container.textContent).toContain('body:Draft body');

    act(() => {
      button('close composer').click();
    });
    await act(async () => {
      button('select regular').click();
      await vi.dynamicImportSettled();
    });
    expect(container.textContent).toContain('viewer:mail-1');
    act(() => {
      dispatchWindowEvent(new KeyboardEvent('keydown', {
        bubbles: true,
        key: 'Escape',
      }));
    });
    expect(container.querySelector('[aria-label="mail-viewer"]')).toBeNull();
    expect(container.textContent).toContain('mail.select_mail_hint');
  });

  it('opens the compact mailbox and closes it after folder navigation', async () => {
    mocks.compact = true;
    await renderPage();
    expect(container.querySelector('[aria-label="mail-sidebar"]')).toBeNull();

    act(() => {
      buttonByLabel('Show mailbox').click();
    });
    expect(container.querySelector('[aria-label="mail-sidebar"]')).not.toBeNull();
    act(() => {
      button('sent').click();
    });
    expect(container.querySelector('[aria-label="mail-sidebar"]')).toBeNull();
  });
});
