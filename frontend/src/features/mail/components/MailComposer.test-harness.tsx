import { act, type ChangeEvent, type RefObject } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, vi } from 'vitest';

import MailComposer from './MailComposer';
import type { MailComposerProps } from './mailComposerTypes';


type DeleteMailDraft = typeof import('../../../shared/api/mail').deleteMailDraft;
type GenerateMailDraft = typeof import('../../../shared/api/mail').generateMailDraft;
export type SaveMailDraft = typeof import('../../../shared/api/mail').saveMailDraft;
type ReplyMailMultipart = typeof import('../../../shared/api/mail-specialized').replyMailMultipart;
type SendMailMultipart = typeof import('../../../shared/api/mail-specialized').sendMailMultipart;
type ToastMockCall = (message: unknown, options?: unknown) => unknown;

interface AddressInputMockProps {
    readonly label: string;
    readonly onChange: (value: string) => void;
    readonly value: string;
}

interface MailBlockEditorMockHandle {
    readonly replaceBlocks: ReturnType<typeof vi.fn>;
}

interface MailBlockEditorMockProps {
    readonly editorRef: RefObject<MailBlockEditorMockHandle | null>;
    readonly onChange: (value: string) => void;
}

interface MountedRoot {
    readonly container: HTMLDivElement;
    readonly root: Root;
}

const mocks = vi.hoisted(() => {
    const toast = Object.assign(vi.fn<ToastMockCall>(), {
        error: vi.fn<ToastMockCall>(),
        success: vi.fn<ToastMockCall>(),
    });
    return {
        deleteMailDraft: vi.fn<DeleteMailDraft>(),
        generateMailDraft: vi.fn<GenerateMailDraft>(),
        replyMailMultipart: vi.fn<ReplyMailMultipart>(),
        saveMailDraft: vi.fn<SaveMailDraft>(),
        sendMailMultipart: vi.fn<SendMailMultipart>(),
        toast,
    };
});

vi.mock('react-i18next', () => ({
    useTranslation: () => ({
        t: (key: string, fallback?: unknown): unknown => typeof fallback === 'string' ? fallback : key,
    }),
}));

vi.mock('../../../shared/notifications/toast', () => ({ toast: mocks.toast }));

vi.mock('../../../shared/api/mail', () => ({
    deleteMailDraft: mocks.deleteMailDraft,
    generateMailDraft: mocks.generateMailDraft,
    saveMailDraft: mocks.saveMailDraft,
}));

vi.mock('../../../shared/api/mail-specialized', async (importOriginal) => ({
    ...await importOriginal<typeof import('../../../shared/api/mail-specialized')>(),
    replyMailMultipart: mocks.replyMailMultipart,
    sendMailMultipart: mocks.sendMailMultipart,
}));

vi.mock('./MailAddressInput', () => ({
    AddressInput: ({ label, onChange, value }: AddressInputMockProps) => (
        <input
            aria-label={label}
            value={value}
            onChange={(event: ChangeEvent<HTMLInputElement>) => {
                onChange(event.target.value);
            }}
        />
    ),
}));

vi.mock('../editor/Mail/MailBlockEditor', () => ({
    default: ({ editorRef, onChange }: MailBlockEditorMockProps) => {
        editorRef.current = {
            replaceBlocks: vi.fn(),
        };
        return (
            <textarea
                aria-label="mail-body"
                onChange={(event: ChangeEvent<HTMLTextAreaElement>) => {
                    onChange(event.target.value);
                }}
            />
        );
    },
}));

vi.mock('../../calendar/components/DigitalBrainCalendar', () => ({
    DigitalBrainCalendar: () => null,
}));

vi.mock('../../../shared/hooks/useModalKeyboard', () => ({
    useModalKeyboard: vi.fn(),
}));

export const mountedRoots: MountedRoot[] = [];
const reactTestGlobal = globalThis as typeof globalThis & {
    IS_REACT_ACT_ENVIRONMENT?: boolean;
};

beforeAll(() => {
    reactTestGlobal.IS_REACT_ACT_ENVIRONMENT = true;
});

beforeEach(() => {
    vi.clearAllMocks();
    mocks.deleteMailDraft.mockResolvedValue({ status: 'success' });
    mocks.generateMailDraft.mockResolvedValue({
        draft: 'Generated reply',
        provider: 'test',
    });
    mocks.replyMailMultipart.mockResolvedValue({ status: 'success' });
    mocks.saveMailDraft.mockResolvedValue({
        draft_id: 'draft-saved',
        imap_uid: '43',
        status: 'success',
    });
    mocks.sendMailMultipart.mockResolvedValue({ status: 'success' });
});

afterEach(() => {
    while (mountedRoots.length) {
        const mountedRoot = mountedRoots.pop();
        if (!mountedRoot) throw new Error('Mounted mail composer root is missing.');
        const { container, root } = mountedRoot;
        act(() => {
            root.unmount();
        });
        container.remove();
    }
    vi.useRealTimers();
});

export function renderComposer(props: Partial<MailComposerProps> = {}): { container: HTMLDivElement } {
    const container = document.createElement('div');
    document.body.appendChild(container);
    const root = createRoot(container);
    mountedRoots.push({ container, root });
    const account = {
        display_name: 'Ada Lovelace',
        email: 'ada@example.test',
        signature: '<p>Ada</p>',
        smtp_email: 'smtp@example.test',
    };

    act(() => {
        root.render(
            <MailComposer
                account={account}
                accounts={[account]}
                onClose={vi.fn()}
                {...props}
            />,
        );
    });
    return { container };
}

export { mocks };
