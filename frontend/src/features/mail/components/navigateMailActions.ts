import type { KeyboardEvent } from 'react';


export function navigateMailActions(event: KeyboardEvent<HTMLDivElement>): void {
  if (event.defaultPrevented || event.nativeEvent.isComposing || event.altKey || event.ctrlKey
    || event.metaKey || event.shiftKey || event.target instanceof HTMLInputElement
    || !event.currentTarget.contains(event.target as Node)) return;
  const { key } = event;
  if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(key)) return;
  const items = Array.from(event.currentTarget.querySelectorAll<HTMLButtonElement>('button:enabled'));
  if (!items.length) return;
  event.preventDefault();
  event.stopPropagation();
  const index = items.findIndex((item) => item === document.activeElement);
  if (key === 'Home') items[0]?.focus();
  else if (key === 'End') items.at(-1)?.focus();
  else if (key === 'ArrowUp') items.at(index <= 0 ? -1 : index - 1)?.focus();
  else items[(index + 1) % items.length]?.focus();
}
