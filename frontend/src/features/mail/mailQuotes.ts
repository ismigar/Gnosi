/** Keep indentation and colour even in a recipient's client without Gnosi CSS. */
const quoteColors = ['#0066ff', '#9333ea', '#059669', '#d97706'] as const;

function quoteColor(depth: number): string {
  return quoteColors[depth % quoteColors.length] ?? quoteColors[0];
}

export const quoteHeaderGap = '8px';

export function quoteHtml(content: string, depth = 0): string {
  // A soft break separates the labels. Keep the space below them out of the text.
  if (/^<p><strong>[^<]+<\/strong>[^<]*<br\s*\/?><strong>/i.test(content)) {
    content = content.replace('<p>', `<p style="margin:0 0 ${quoteHeaderGap}">`);
  }
  const color = quoteColor(depth);
  return `<blockquote type="cite" style="border-left:3px solid ${color};margin:8px 0;padding-left:12px;overflow-wrap:anywhere">${content}</blockquote>`;
}

/** Preserve the nesting of plain-text replies without interpreting their text as markup. */
export function plainQuotedBody(escaped: string): string {
  const lines: string[] = [];
  let depth = 0;
  let previous = -1;
  for (const line of escaped.split(/\r?\n/)) {
    const prefix = /^(?:&gt;[ \t]?){1,32}/.exec(line)?.[0] ?? '';
    const next = prefix.match(/&gt;/g)?.length ?? 0;
    while (depth > next) {
      lines.push('</blockquote>');
      depth--;
    }
    while (depth < next) {
      lines.push('<blockquote type="cite">');
      depth++;
    }
    if (previous === next) lines.push('<br>');
    lines.push(line.slice(prefix.length));
    previous = next;
  }
  return lines.join('') + '</blockquote>'.repeat(depth);
}

function wrapRemainder(start: Element): void {
  const quote = start.ownerDocument.createElement('blockquote');
  quote.setAttribute('type', 'cite');
  start.before(quote);
  while (quote.nextSibling) quote.append(quote.nextSibling);
}

/** Restore only the old structured Gnosi attribution, never arbitrary pipes in prose. */
function upgradeHeader(header: Element): boolean {
  const labels = header.querySelectorAll(':scope > strong');
  if (labels.length !== 3 || header.firstElementChild !== labels[0]
    || !/^(?:De|From)\s*:/i.test(labels[0].textContent)
    || !/^(?:Data|Date|Fecha)\s*:/i.test(labels[1]?.textContent ?? '')
    || !/^(?:Assumpte|Subject|Asunto|Objet)\s*:/i.test(labels[2]?.textContent ?? '')) return false;
  const separators = Array.from(labels).slice(1).map(label => label.previousSibling);
  if (!separators.every(node => node?.nodeType === Node.TEXT_NODE && /\s+\|\s*$/.test(node.textContent ?? ''))) return false;
  separators.forEach((node, index) => {
    if (node) node.textContent = node.textContent?.replace(/\s+\|\s*$/, '') ?? '';
    labels[index + 1]?.before(header.ownerDocument.createElement('br'));
  });
  header.nextElementSibling?.remove();
  return true;
}

function importedReplyHeader(element: Element): boolean {
  if (/(?:^|_)divRplyFwdMsg$/i.test(element.id)) return true;
  if (element.previousElementSibling?.tagName !== 'HR') return false;
  const labels = Array.from(element.querySelectorAll('b,strong'), node => node.textContent.trim());
  return /^(?:From|De)\s*:/i.test(labels[0] ?? '')
    && labels.some(label => /^(?:Date|Data|Sent|Enviat|Enviado|Envoyé)\s*:/i.test(label))
    && labels.some(label => /^(?:Subject|Assumpte|Asunto|Objet)\s*:/i.test(label));
}

/** Remove indentation copied from mail clients, including inside inline formatting. */
function alignQuotedParagraphs(quote: Element): void {
  // BlockNote also converts divs and bare text separated by breaks into paragraphs.
  const boundaries = new Set(['P', 'DIV', 'BR', 'BLOCKQUOTE', 'HR']);
  const walker = quote.ownerDocument.createTreeWalker(quote, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  let atStart = true;
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    // A bare text node can follow the closing tag of a header or paragraph.
    // BlockNote joins inline siblings following a div, so keep their word separator.
    const previous = node.previousSibling?.nodeName ?? '';
    if (boundaries.has(node.nodeName) || (previous !== 'DIV' && boundaries.has(previous))) atStart = true;
    if (['IMG', 'CODE', 'PRE'].includes(node.nodeName)) atStart = false;
    if (atStart && node.nodeType === Node.TEXT_NODE && !node.parentElement?.closest('pre, code')) {
      node.textContent = node.textContent?.replace(/^[ \t\n\r\u00a0]+/, '') ?? '';
      if (node.textContent) atStart = false;
    }
  }
}

/** Outlook uses a header followed by siblings instead of a containing blockquote. */
export function normalizeMailQuotes(root: ParentNode, mode: 'editor' | 'reader' = 'editor'): void {
  for (const header of Array.from(root.querySelectorAll('p, div')).reverse()) {
    if (header.nextElementSibling?.tagName === 'HR' && upgradeHeader(header)) {
      wrapRemainder(header);
    } else if (importedReplyHeader(header) && header.nextSibling) {
      wrapRemainder(header);
    }
  }
  for (const quote of root.querySelectorAll('blockquote')) {
    const header = quote.firstElementChild;
    const hasHeader = header?.matches('p') && header.querySelector('strong ~ br ~ strong');
    // A standalone blockquote in a layout cell is also used as an editorial
    // inset. Preserve it in the reader unless it is part of a reply.
    if (mode === 'reader' && !hasHeader && quote.closest('td, th')
      && !quote.closest('blockquote[type="cite" i], blockquote[cite], .gmail_quote, .yahoo_quoted, blockquote blockquote')
      && !quote.querySelector('blockquote')) continue;
    if (hasHeader) {
      (header as HTMLParagraphElement).style.marginBottom = quoteHeaderGap;
    }
    let depth = 0;
    for (let parent = quote.parentElement?.closest('blockquote'); parent; parent = parent.parentElement?.closest('blockquote')) depth++;
    if (depth === 0) alignQuotedParagraphs(quote);
    quote.style.borderLeft = `3px solid ${quoteColor(depth)}`;
    quote.style.paddingLeft = '12px';
    quote.style.margin = '8px 0';
    quote.style.overflowWrap = 'anywhere';
  }
}
