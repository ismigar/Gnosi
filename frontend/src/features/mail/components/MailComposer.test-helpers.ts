import { act } from 'react';

export function changeValue(
    element: HTMLInputElement | HTMLTextAreaElement,
    value: string,
): void {
    const prototype = element instanceof HTMLTextAreaElement
        ? HTMLTextAreaElement.prototype
        : HTMLInputElement.prototype;
    const descriptor = Object.getOwnPropertyDescriptor(prototype, 'value');
    if (!descriptor?.set) throw new Error('Native input value setter is missing.');
    const setValue = descriptor.set.bind(element);
    setValue(value);
    element.dispatchEvent(new Event('input', { bubbles: true }));
}

export function closeConfirmation(): HTMLElement {
    const dialog = document.body.querySelector<HTMLElement>('[role="dialog"]');
    if (!dialog) throw new Error('Missing draft close confirmation');
    return dialog;
}

export function buttonContaining(container: HTMLElement, text: string): HTMLButtonElement {
    const button = [...container.querySelectorAll<HTMLButtonElement>('button')]
        .find((candidate) => candidate.textContent.includes(text));
    if (!button) throw new Error(`Button containing ${text} is missing.`);
    return button;
}

export async function dispatchSend(container: HTMLElement): Promise<void> {
    await act(async () => {
        buttonContaining(container, 'mail.send_btn')
            .dispatchEvent(new MouseEvent('click', { bubbles: true }));
        await Promise.resolve();
        await Promise.resolve();
    });
}
