// Outlook embeds shared CDN images in notifications to other mail clients.
// Match the entire static URL, never the sender-controlled alt text or a host suffix.
export const mailReactions = [
  ['like', '👍'],
  ['heart', '❤️'],
  ['celebrate', '🎉'],
  ['laugh', '😂'],
  ['surprised', '😮'],
  ['sad', '😢'],
] as const;

export type MailReaction = typeof mailReactions[number][1];

const outlookIcons = new Map<string, MailReaction>(mailReactions.map(([name, emoji]) => [
  'https://outlook-1.cdn.office.net/assets/reaction/' + name + '.png', emoji,
]));

export function renderOutlookReaction(image: HTMLImageElement, source: string): boolean {
  const emoji = outlookIcons.get(source);
  if (!emoji) return false;
  const icon = image.ownerDocument.createElement('span');
  icon.textContent = emoji;
  icon.setAttribute('role', 'img');
  icon.setAttribute('aria-label', emoji);
  icon.style.cssText = 'font-size: 24px; line-height: 1; vertical-align: middle';
  image.replaceWith(icon);
  return true;
}
