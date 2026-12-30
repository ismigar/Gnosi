export const readerScrollKeys = ['ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End', ' '];

export function scrollReader(target: Element, event: KeyboardEvent) {
  event.preventDefault();
  const page = target.clientHeight * 0.8;
  switch (event.key) {
    case 'Home': target.scrollTop = 0; break;
    case 'End': target.scrollTop = target.scrollHeight; break;
    case 'ArrowUp': target.scrollTop -= 80; break;
    case 'ArrowDown': target.scrollTop += 80; break;
    case 'PageUp': target.scrollTop -= page; break;
    default: target.scrollTop += event.shiftKey ? -page : page;
  }
}
