import type { BlockNoteEditor } from '@blocknote/core';

const host = /^(?:[\p{L}\p{N}](?:[\p{L}\p{N}-]*[\p{L}\p{N}])?\.)+[\p{L}]{2,}$/u;

export function completedLink(before: string) {
    const token = /\S+$/.exec(before)?.[0] ?? '';
    const word = token.replace(/^[([<"'«“]+/, '');
    let label = word.replace(/[.,;:!?"'»”>\]]+$/, '');
    while (label.endsWith(')') && label.split(')').length > label.split('(').length) {
        label = label.slice(0, -1);
    }
    if (!label || /[<>"\\]/.test(label)) return null;
    const start = before.length - word.length;
    const at = label.indexOf('@');
    if (at > 0 && /^[\p{L}\p{N}_.+%'-]+$/u.test(label.slice(0, at))
        && host.test(label.slice(at + 1))) {
        return { start, label, href: `mailto:${label}` };
    }
    const explicit = /^https?:\/\//i.test(label);
    if (!explicit && !host.test(label.split(/[/:?#]/, 1)[0] ?? '')) return null;
    const href = explicit ? label : `https://${label}`;
    if (!URL.canParse(href)) return null;
    const url = new URL(href);
    if (!url.hostname || url.username || url.password) return null;
    return { start, label, href };
}

/** Run before BlockNote splits the paragraph on Enter, keeping the delimiter outside the mark. */
export function linkBeforeCursor(editor: Pick<BlockNoteEditor, 'transact' | 'pmSchema'>): void {
    editor.transact(transaction => {
        const { $from, empty } = transaction.selection;
        const { link, code } = editor.pmSchema.marks;
        if (!empty || !link || $from.parent.type.spec.code || $from.parent.type.name === 'codeBlock') return;
        const before = $from.parent.textBetween(0, $from.parentOffset, ' ', ' ');
        const match = completedLink(before);
        if (!match) return;
        const from = $from.start() + match.start;
        const to = from + match.label.length;
        if (transaction.doc.rangeHasMark(from, to, link)
            || (code && transaction.doc.rangeHasMark(from, to, code))) return;
        transaction.addMark(from, to, link.create({ href: match.href }));
    });
}
