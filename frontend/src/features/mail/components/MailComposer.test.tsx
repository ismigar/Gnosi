import ContactMailComposer from "../ContactMailComposer";
import { buttonContaining, changeValue, closeConfirmation, dispatchSend } from './MailComposer.test-helpers';
import { act, type ChangeEvent, type RefObject } from 'react';
import { createRoot, type Root } from 'react-dom/client';
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest';

import MailComposer from './MailComposer';
import { MailSubmissionError } from '../../../shared/api/mail-specialized';
import type { MailComposerProps } from './mailComposerTypes';


type DeleteMailDraft = typeof import('../../../shared/api/mail').deleteMailDraft;
type GenerateMailDraft = typeof import('../../../shared/api/mail').generateMailDraft;
type SaveMailDraft = typeof import('../../../shared/api/mail').saveMailDraft;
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

const mountedRoots: MountedRoot[] = [];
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

function renderComposer(props: Partial<MailComposerProps> = {}): { container: HTMLDivElement } {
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

async function sendNow() {
    await act(async () => {
        buttonContaining(document.body, 'mail.send_now').click();
        await Promise.resolve();
    });
}

describe('MailComposer send window', () => {
    function prepare() {
        vi.useFakeTimers();
        const onClose = vi.fn();
        const { container } = renderComposer({
            initialTo: 'reader@example.test', initialBcc: 'private@example.test',
            _draftId: 'original', initialSubject: 'Check the recipient', onClose,
        });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        const input = container.querySelector<HTMLInputElement>('input[type="file"]');
        if (!body || !input) throw new Error('Missing composer fields');
        const file = new File(['attachment'], 'notes.txt', { type: 'text/plain' });
        Object.defineProperty(input, 'files', { configurable: true, value: [file] });
        act(() => {
            changeValue(body, '<p>Editable</p>');
            input.dispatchEvent(new Event('change', { bubbles: true }));
        });
        const start = () => { act(() => { buttonContaining(container, 'mail.send_btn').click(); }); };
        return { container, body, start, onClose };
    }

    it('can undo at the last millisecond, edit and send once with attachments and Bcc intact', async () => {
        const { container, body, start, onClose } = prepare();
        start();
        await act(async () => { await vi.advanceTimersByTimeAsync(9999); });
        expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
        await act(async () => { buttonContaining(document.body, 'mail.undo_send').click(); await Promise.resolve(); });
        await act(async () => { await vi.advanceTimersByTimeAsync(2); });
        expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
        expect(mocks.replyMailMultipart).not.toHaveBeenCalled();
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();
        expect(body.value).toBe('<p>Editable</p>');
        expect(container.textContent).toContain('notes.txt');
        act(() => { changeValue(body, '<p>Corrected</p>'); });
        start();
        await act(async () => { await vi.advanceTimersByTimeAsync(9999); });
        expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
        await act(async () => { await vi.advanceTimersByTimeAsync(1); });
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        const payload = mocks.sendMailMultipart.mock.calls[0]?.[1];
        expect(payload?.get('bcc')).toBe('private@example.test');
        expect(payload?.get('body')).toContain('Corrected');
        expect(payload?.getAll('attachments')).toHaveLength(1);
        expect(mocks.deleteMailDraft).toHaveBeenCalledWith('original');
        expect(onClose).toHaveBeenCalledOnce();
    });

    it('drops the timer on unmount before dispatch', async () => {
        prepare().start();
        const mounted = mountedRoots.pop();
        if (!mounted) throw new Error('Missing composer');
        act(() => { mounted.root.unmount(); });
        mounted.container.remove();
        await act(async () => { await vi.advanceTimersByTimeAsync(15_000); });
        expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
    });

    it('sends now only once and ignores an old timer after the provider refuses', async () => {
        mocks.sendMailMultipart.mockRejectedValueOnce(new Error('refused'));
        const { start, onClose } = prepare();
        start();
        await sendNow();
        await act(async () => { await vi.advanceTimersByTimeAsync(12_000); });
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        expect(onClose).not.toHaveBeenCalled();
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
    });
});

describe('MailComposer shared Mail API migration', () => {
    it.each([
        ['blind@example.test', 'blind@example.test'],
        [['blind@example.test', 'private@example.test'], 'blind@example.test, private@example.test'],
    ] as const)('restores blind recipients from a saved draft and retains them when saving and sending (%s)', async (initialBcc, expected) => {
        vi.useFakeTimers();
        const { container } = renderComposer({
            _draftId: 'draft-with-bcc', initialBcc, initialTo: 'reader@example.test', initialSubject: 'Saved draft',
        });
        const input = container.querySelector<HTMLInputElement>('input[aria-label="BCC"]');
        expect(input?.value).toBe(expected);
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing mail body');
        act(() => { changeValue(body, '<p>Restored draft body</p>'); });
        await act(async () => {
            vi.advanceTimersByTime(2000);
            await Promise.resolve();
        });
        expect(mocks.saveMailDraft).toHaveBeenCalledWith(expect.objectContaining({
            bcc: expected, draft_id: 'draft-with-bcc',
        }));
        await act(async () => {
            buttonContaining(container, 'mail.send_btn').click();
            await Promise.resolve();
        });
        await sendNow();
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        expect(mocks.sendMailMultipart.mock.calls[0]?.[1].get('bcc')).toBe(expected);
    });

    it.each(['unknown', 'partial'] as const)('guards repeat sends and retains content and attachments after %s delivery', async reason => {
        let rejectSend: ((reason: unknown) => void) | undefined;
        mocks.sendMailMultipart.mockImplementationOnce(() => new Promise((_resolve, reject) => {
            rejectSend = reject;
        }));
        const onClose = vi.fn();
        const { container } = renderComposer({
            _draftId: 'draft-existing', initialTo: 'charles@example.test', initialSubject: 'Notes', onClose,
        });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing mail body');
        act(() => { changeValue(body, '<p>Keep this content</p>'); });
        const file = new File([new Uint8Array(414 * 1024)], 'fixture.png', { type: 'image/png' });
        const input = container.querySelector<HTMLInputElement>('input[type="file"]');
        if (!input) throw new Error('Missing attachment input');
        Object.defineProperty(input, 'files', { configurable: true, value: [file] });
        act(() => { input.dispatchEvent(new Event('change', { bubbles: true })); });
        act(() => {
            body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', ctrlKey: true, bubbles: true }));
            body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', metaKey: true, bubbles: true }));
        });
        await sendNow();
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        expect(buttonContaining(container, 'mail.send_btn').disabled).toBe(true);
        await act(async () => {
            rejectSend?.(new MailSubmissionError(reason));
            await Promise.resolve();
        });
        const shortcut = (repeat: boolean, metaKey: boolean) => new KeyboardEvent('keydown', {
            key: 'Enter', ctrlKey: !metaKey, metaKey, repeat, bubbles: true, cancelable: true,
        });
        await act(async () => {
            expect(body.dispatchEvent(shortcut(true, false))).toBe(false);
            expect(body.dispatchEvent(shortcut(true, true))).toBe(false);
            await Promise.resolve();
        });
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        expect(buttonContaining(container, 'mail.send_btn').disabled).toBe(false);
        expect(body.value).toBe('<p>Keep this content</p>');
        expect(container.textContent).toContain('fixture.png');
        expect(mocks.toast.error).toHaveBeenCalledWith(`mail.send_${reason}`);
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();

        await act(async () => {
            body.dispatchEvent(new KeyboardEvent('keyup', { key: 'Enter', bubbles: true }));
            body.dispatchEvent(shortcut(false, true));
            await Promise.resolve();
        });
        await sendNow();
        expect(mocks.sendMailMultipart).toHaveBeenCalledTimes(2);
    });

    it('aborts on unmount and ignores a late successful response', async () => {
        let resolveSend: ((result: { status: string }) => void) | undefined;
        mocks.sendMailMultipart.mockImplementationOnce(() => new Promise((resolve) => { resolveSend = resolve; }));
        const onClose = vi.fn();
        const onSent = vi.fn();
        const { container } = renderComposer({ initialTo: 'charles@example.test', onClose, onSent });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing mail body');
        act(() => { changeValue(body, '<p>Content</p>'); });
        act(() => { buttonContaining(container, 'mail.send_btn').click(); });
        await sendNow();
        const signal = mocks.sendMailMultipart.mock.calls[0]?.[2]?.signal;
        const mounted = mountedRoots.pop();
        if (!mounted) throw new Error('Missing mounted composer');
        act(() => { mounted.root.unmount(); });
        mounted.container.remove();
        expect(signal?.aborted).toBe(true);
        await act(async () => {
            resolveSend?.({ status: 'success' });
            await Promise.resolve();
        });
        expect(onSent).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();
        expect(mocks.toast.success).not.toHaveBeenCalled();
    });

    it('auto-saves the current draft and reports only the first successful save', async () => {
        vi.useFakeTimers();
        const onDraftSaved = vi.fn();
        renderComposer({ initialSubject: 'Analytical engine', onDraftSaved });

        await act(async () => {
            vi.advanceTimersByTime(2000);
            await Promise.resolve();
        });

        expect(mocks.saveMailDraft).toHaveBeenCalledWith({
            account: 'ada@example.test',
            bcc: '',
            body: '',
            cc: '',
            draft_id: undefined,
            subject: 'Analytical engine',
            to: '',
        });
        await act(async () => { await vi.advanceTimersByTimeAsync(6000); });
        expect(mocks.saveMailDraft).toHaveBeenCalledOnce();
        expect(onDraftSaved).toHaveBeenCalledOnce();
        expect(mocks.toast).toHaveBeenCalledWith('mail.draft_saved', {
            duration: 1500,
            icon: '💾',
        });
    });

    it('waits for an in-flight save before discarding and cannot recreate that draft', async () => {
        vi.useFakeTimers();
        let finish!: (value: Awaited<ReturnType<SaveMailDraft>>) => void;
        mocks.saveMailDraft.mockImplementationOnce(() => new Promise(resolve => { finish = resolve; }));
        const onClose = vi.fn();
        const { container } = renderComposer({ initialSubject: 'Pending', onClose });
        await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
        act(() => { container.querySelector<HTMLButtonElement>('[title="mail.discard_draft"]')?.click(); });
        act(() => { buttonContaining(closeConfirmation(), 'mail.close_discard').click(); });
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
        expect(onClose).not.toHaveBeenCalled();
        await act(async () => {
            finish({ draft_id: 'draft-late', imap_uid: null, status: 'success' });
            await Promise.resolve();
        });
        expect(mocks.deleteMailDraft).toHaveBeenCalledWith('draft-late');
        expect(mocks.saveMailDraft).toHaveBeenCalledOnce();
        expect(onClose).toHaveBeenCalledOnce();
    });

    it('warns once and refreshes the count on an edit without a confirmed server copy', async () => {
        vi.useFakeTimers();
        const onDraftSaved = vi.fn();
        const { container } = renderComposer({ _draftId: 'draft-existing', initialSubject: 'Saved', onDraftSaved });
        await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
        expect(mocks.saveMailDraft).not.toHaveBeenCalled();
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing mail body');
        for (const edit of ['First change', 'Another change']) {
            mocks.saveMailDraft.mockResolvedValueOnce({ draft_id: 'draft-existing', imap_uid: null, status: 'success' });
            act(() => { changeValue(body, edit); });
            await act(async () => { await vi.advanceTimersByTimeAsync(2000); });
        }
        expect(onDraftSaved).toHaveBeenCalledTimes(2);
        expect(mocks.toast).toHaveBeenCalledExactlyOnceWith('mail.draft_sync_warning');
        expect(mocks.deleteMailDraft).not.toHaveBeenCalled();
    });

    it('refreshes after a partial deletion while retaining the unsent draft and the error', async () => {
        mocks.deleteMailDraft.mockRejectedValueOnce(new Error('Partial cleanup'));
        const onClose = vi.fn();
        const onDraftSaved = vi.fn();
        const { container } = renderComposer({ _draftId: 'draft-existing', initialSubject: 'Saved', onClose, onDraftSaved });
        act(() => { container.querySelector<HTMLButtonElement>('[title="mail.discard_draft"]')?.click(); });
        await act(async () => { buttonContaining(closeConfirmation(), 'mail.close_discard').click(); await Promise.resolve(); });
        expect(onDraftSaved).toHaveBeenCalledOnce();
        expect(mocks.toast.error).toHaveBeenCalledWith('mail.draft_delete_failed');
        expect(onClose).not.toHaveBeenCalled();
    });

    it.each(['switch', 'alias', 'subject'] as const)('does not reuse a mailbox UID after a %s change', async kind => {
        const original = { email: 'source@example.test' };
        const other = { email: 'other@example.test' };
        const alias = { email: 'alias@example.test', smtp_email: original.email, display_name: 'Alias' };
        const { container } = renderComposer({
            account: original, accounts: [original, other, alias], sourceAccount: original.email,
            initialSubject: 'Re: Plans', initialTo: 'reader@example.test',
            mode: 'reply', replyToMessageId: 'imap_51', sourceFolder: 'INBOX',
        });
        const select = container.querySelector('select');
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        const subject = container.querySelector<HTMLInputElement>('input[placeholder="mail.subject_placeholder"]');
        if (!select || !body || !subject) throw new Error('Missing composer fields');
        act(() => {
            changeValue(body, '<p>Reply</p>');
            if (kind === 'subject') changeValue(subject, 'Edited');
            else {
                select.value = kind === 'switch' ? other.email : alias.email;
                select.dispatchEvent(new Event('change', { bubbles: true }));
            }
        });
        await act(async () => { buttonContaining(container, 'mail.send_btn').click(); await Promise.resolve(); });
        await sendNow();
        expect(mocks.replyMailMultipart).not.toHaveBeenCalled();
        const delivery = mocks.sendMailMultipart.mock.calls[0];
        expect(delivery?.[0]).toBe(kind === 'switch' ? other.email : original.email);
        expect(delivery?.[1].get('subject')).toBe(kind === 'subject' ? 'Edited' : 'Re: Plans');
        if (kind === 'alias') {
            expect(delivery?.[1].get('from_email')).toBe(alias.email);
            expect(delivery?.[1].get('from_name')).toBe('Alias');
        }
    });

    it('sends a forward to its new recipient without replying to the original sender', async () => {
        const { container } = renderComposer({
            initialSubject: 'Fwd: Plans', initialTo: 'new@example.test',
            mode: 'forward', replyToMessageId: 'imap_51',
        });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing mail body');
        act(() => { changeValue(body, '<p>FYI</p><blockquote>Message</blockquote>'); });
        await act(async () => { buttonContaining(container, 'mail.send_btn').click(); await Promise.resolve(); });
        await sendNow();
        expect(mocks.replyMailMultipart).not.toHaveBeenCalled();
        const form = mocks.sendMailMultipart.mock.calls[0]?.[1];
        expect(form?.get('to')).toBe('new@example.test');
        expect(form?.get('subject')).toBe('Fwd: Plans');
        expect(form?.get('body')).toContain('<blockquote>Message</blockquote>');
    });

    it('sends the original FormData and clears the saved draft after success', async () => {
        const onClose = vi.fn();
        const onDraftSaved = vi.fn();
        const onSent = vi.fn();
        const { container } = renderComposer({
            _draftId: 'draft-existing',
            initialSubject: 'Notes',
            initialTo: 'charles@example.test',
            onClose,
            onDraftSaved,
            onSent,
        });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        const fileInput = container.querySelector<HTMLInputElement>('input[type="file"]');
        if (!body || !fileInput) throw new Error('Mail body or attachment input is missing.');
        const attachment = new File(['engine'], 'engine.txt', { type: 'text/plain' });

        act(() => {
            changeValue(body, '<p>Hello</p>');
            Object.defineProperty(fileInput, 'files', {
                configurable: true,
                value: [attachment],
            });
            fileInput.dispatchEvent(new Event('change', { bubbles: true }));
        });
        await dispatchSend(container);

        await sendNow();
        expect(mocks.sendMailMultipart).toHaveBeenCalledOnce();
        const sendCall = mocks.sendMailMultipart.mock.calls.at(0);
        if (!sendCall) throw new Error('Multipart send call is missing.');
        const [email, formData] = sendCall;
        expect(email).toBe('smtp@example.test');
        expect(formData.get('to')).toBe('charles@example.test');
        expect(formData.get('subject')).toBe('Notes');
        expect(formData.get('body')).toBe(
            '<p>Hello</p><div style="margin-top:1rem"><p>Ada</p></div>',
        );
        expect(formData.get('from_email')).toBe('ada@example.test');
        expect(formData.get('from_name')).toBe('Ada Lovelace');
        expect(formData.get('attachments')).toBe(attachment);
        expect(mocks.deleteMailDraft).toHaveBeenCalledWith('draft-existing');
        expect(onDraftSaved).toHaveBeenCalledOnce();
        expect(onSent).toHaveBeenCalledOnce();
        expect(onClose).toHaveBeenCalledOnce();
    });

    it.each(['trash', 'close'])('requires confirmation before %s closes a non-empty draft', async source => {
        const onClose = vi.fn();
        const { container } = renderComposer({ initialSubject: 'Unsaved work', onClose });
        const trigger = container.querySelector<HTMLButtonElement>(source === 'trash'
            ? '[title="mail.discard_draft"]' : '[aria-label="common.close"]');
        if (!trigger) throw new Error('Missing close control');
        await act(async () => { trigger.click(); await Promise.resolve(); });
        expect(onClose).not.toHaveBeenCalled();
        expect(document.body.querySelector('[role="dialog"]')).not.toBeNull();
        await act(async () => { buttonContaining(closeConfirmation(), 'mail.close_cancel').click(); await Promise.resolve(); });
        expect(onClose).not.toHaveBeenCalled();
        expect(document.body.querySelector('[role="dialog"]')).toBeNull();
        await act(async () => { trigger.click(); await Promise.resolve(); });
        await act(async () => { buttonContaining(closeConfirmation(), 'mail.close_discard').click(); await Promise.resolve(); });
        expect(onClose).toHaveBeenCalledOnce();
    });

    it.each(['', 'copy@example.test'])('checks CC-only drafts before discarding (%s)', async initialCc => {
        const onClose = vi.fn();
        const { container } = renderComposer({ initialCc, onClose });
        await act(async () => {
            container.querySelector<HTMLButtonElement>('[title="mail.discard_draft"]')?.click();
            await Promise.resolve();
        });
        if (initialCc) {
            expect(onClose).not.toHaveBeenCalled();
            expect(document.body.querySelector('[role="dialog"]')).not.toBeNull();
        } else {
            expect(onClose).toHaveBeenCalledOnce();
        }
    });

    it('does not send visually empty editor HTML to AI', async () => {
        const { container } = renderComposer({});
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Missing body');
        await act(async () => { changeValue(body, '<p>&nbsp;</p>'); await Promise.resolve(); });
        await act(async () => {
            buttonContaining(container, 'mail.ai_draft').click();
            await Promise.resolve();
        });
        expect(mocks.generateMailDraft).not.toHaveBeenCalled();
        expect(mocks.toast.error).toHaveBeenCalledWith('mail.ai_needs_context');
    });

    it('generates the body through the typed API and replies through multipart', async () => {
        const { container } = renderComposer({
            initialSubject: 'Meeting',
            initialTo: 'charles@example.test',
            mode: 'reply',
            replyToMessageId: 'message/42',
            sourceFolder: 'Sent Items',
        });
        const body = container.querySelector<HTMLTextAreaElement>('textarea[aria-label="mail-body"]');
        if (!body) throw new Error('Mail body input is missing.');

        await act(async () => {
            changeValue(body, 'Original context');
            buttonContaining(container, 'mail.ai_draft')
                .dispatchEvent(new MouseEvent('click', { bubbles: true }));
            await Promise.resolve();
            await Promise.resolve();
        });
        expect(mocks.generateMailDraft).toHaveBeenCalledWith(
            'Original context',
            'Create a professional draft about: Meeting',
        );

        await dispatchSend(container);

        await sendNow();
        expect(mocks.replyMailMultipart).toHaveBeenCalledOnce();
        const replyCall = mocks.replyMailMultipart.mock.calls.at(0);
        if (!replyCall) throw new Error('Multipart reply call is missing.');
        const [messageId, email, folder, formData] = replyCall;
        expect(messageId).toBe('message/42');
        expect(email).toBe('smtp@example.test');
        expect(folder).toBe('Sent Items');
        expect(formData.get('body')).toBe('Generated reply');
        expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
    });
});

vi.mock('../../../shared/api/useIntegrationsData', () => ({
    useIntegrations: () => ({ data: {
        mail_accounts: [{ email: 'one@example.test' }, { email: 'two@example.test' }],
        default_mail: 'two@example.test',
    } }),
}));

it('opens a message from Contacts with the default sender and chosen recipient', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    const root = createRoot(container);
    mountedRoots.push({ container, root });
    act(() => { root.render(<ContactMailComposer to="friend@example.test" close={vi.fn()} />); });
    expect(container.querySelector<HTMLInputElement>('input[aria-label="mail.to_label"]')?.value).toBe('friend@example.test');
    expect(container.querySelector('select')?.value).toBe('two@example.test');
    expect(mocks.sendMailMultipart).not.toHaveBeenCalled();
});
