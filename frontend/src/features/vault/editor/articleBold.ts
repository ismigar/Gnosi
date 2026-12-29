import { budget, fitBold, words } from './boldBudget';
import { blocksToRichMarkdown } from '../../../shared/editor/markdown-mapper';
import type { GnosiEditor } from './block-editor/schema';

export interface BoldSelection {
    readonly preview: string;
    readonly passages: readonly string[];
}

// Fold vowel accents and typographic apostrophes for lookup. Keep UTF-16 offsets into the untouched
// source, since a decomposed vowel can occupy two code units.
function accentIndex(text: string) {
    const offsets: number[] = [];
    let cursor = 0;
    const vowels = /[aeiouAEIOU][\u0300\u0301\u0302\u0308]|[àáâäèéêëìíîïòóôöùúûüÀÁÂÄÈÉÊËÌÍÎÏÒÓÔÖÙÚÛÜ]/gu;
    const folded = text.replaceAll("’", "'").replace(vowels, (vowel: string, index: number) => {
        if (vowel.length > 1) {
            while (cursor <= index) offsets.push(cursor++);
            cursor = index + vowel.length;
        }
        return vowel.normalize('NFD').charAt(0);
    });
    const original = (index: number) => offsets[index] ?? index + text.length - folded.length;
    return { folded, original };
}

// Look for a single substituted word only after both literal lookups fail.
// Keep punctuation, spacing and the remaining words as anchors. Count all
// candidates before applying the menu filter, so repeated contexts fail closed.
const wordPattern = /[\p{L}\p{M}\p{N}]+(?:['·-][\p{L}\p{M}\p{N}]+)*/gu;
type Token = RegExpMatchArray & { index: number };

function substitutedWord(text: string, key: string, tokens: Token[]): [number, number] | undefined {
    const terms = [...key.matchAll(wordPattern)];
    const first = terms[0];
    const last = terms.at(-1);
    if (!first || !last || terms.length < 6 || terms.length > 36) return undefined;
    const tail = key.slice(last.index + last[0].length);
    let found: [number, number] | undefined;
    for (let i = 0; i <= tokens.length - terms.length; i++) {
        const head = tokens[i];
        if (!head) continue;
        const start = head.index - first.index;
        if (start < 0) continue;
        let offset = start;
        let previous = 0;
        let changed = false;
        const matches = terms.every((term, j) => {
            const token = tokens[i + j];
            if (!token || token.index - offset !== term.index - previous
                || text.slice(offset, token.index) !== key.slice(previous, term.index)) return false;
            if (term[0] !== token[0]) {
                if (changed || /\p{N}/u.test(term[0] + token[0])) return false;
                changed = true;
            }
            offset = token.index + token[0].length;
            previous = term.index + term[0].length;
            return true;
        });
        if (!matches || !text.startsWith(tail, offset)) continue;
        if (found) return undefined;
        found = [start, offset + tail.length];
    }
    return found;
}

// A provider reply supplies search terms only. Preview and marks always use source slices.
export function planBold(source: string, reply: string, limitWords = false, choices?: readonly string[]): BoldSelection | null {
    let value: unknown;
    try {
        value = JSON.parse(reply.trim().replace(/^```(?:json)?\s*\n([\s\S]*)\n```$/i, '$1'));
    } catch { return null; }
    if (!value || typeof value !== 'object' || !('passages' in value)
        || !Array.isArray(value.passages) || value.passages.length > 100) return null;
    const segments = new Intl.Segmenter(undefined, { granularity: 'grapheme' }).segment(source);
    let accents: ReturnType<typeof accentIndex> | undefined;
    let tokens: Token[] | undefined;
    const maxWords = limitWords ? Math.min(choices ? 36 : 20, budget(source).max) : Infinity;
    const matches: { start: number; end: number }[] = [];
    const allowed = choices && new Set(choices);
    for (const entry of value.passages as unknown[]) {
        if (typeof entry !== 'string') continue;
        // A numbered answer is a reference, never replacement text. Some
        // providers also echo the line (occasionally with spelling changes).
        const label = choices && /^S([1-9]\d*)(?: |$)/u.exec(entry);
        const referenced = label ? choices[Number(label[1]) - 1] : undefined;
        if (label && !referenced) continue;
        const phrase = label ? entry.slice(label[0].length) || referenced : entry;
        if (typeof phrase !== 'string' || !phrase || phrase !== phrase.trim() || /[\r\n*`<>[\]\\]/u.test(phrase)) continue;
        if (limitWords && words(phrase) > maxWords) continue;
        let start = source.indexOf(phrase);
        let end = start + phrase.length;
        if (start < 0 || (end < source.length && segments.containing(end)?.index !== end)) {
            accents ??= accentIndex(source);
            const key = accentIndex(phrase).folded;
            const index = accents.folded.indexOf(key);
            if (index >= 0) {
                if (accents.folded.lastIndexOf(key) !== index) continue;
                start = accents.original(index);
                end = accents.original(index + key.length);
            } else {
                if (!limitWords || words(key) < 6 || words(key) > 36) continue;
                tokens ??= [...accents.folded.matchAll(wordPattern)];
                const range = substitutedWord(accents.folded, key, tokens);
                if (!range) continue;
                start = accents.original(range[0]);
                end = accents.original(range[1]);
            }
        } else if (source.lastIndexOf(phrase) !== start) continue;
        if (segments.containing(start)?.index !== start
            || (end < source.length && segments.containing(end)?.index !== end)) continue;
        if (/[\p{L}\p{M}\p{N}*\\]/u.test(source[start - 1] ?? '')
            || /[\p{L}\p{M}\p{N}*]/u.test(source[end] ?? '')) continue;
        const original = source.slice(start, end);
        if (referenced && original !== referenced) continue;
        if (allowed && !allowed.has(original)) continue;
        if (allowed && /[,;:]$/u.test(original)) end--;
        if (!matches.some(range => start <= range.end && end >= range.start)) matches.push({ start, end });
    }
    const selected = limitWords ? fitBold(source, matches, !!choices) : matches;
    if (!selected.length) return null;
    let preview = '';
    let cursor = 0;
    const passages: string[] = [];
    for (const { start, end } of selected.sort((a, b) => a.start - b.start)) {
        const original = source.slice(start, end);
        passages.push(original);
        preview += source.slice(cursor, start) + '**' + original + '**';
        cursor = end;
    }
    return { preview: preview + source.slice(cursor), passages };
}

// Resolve the reviewed passages again in the live document. Use mark steps
// only, so links, block IDs, text, inline objects and whitespace stay intact.
export function markBold(editor: GnosiEditor, { passages, preview }: BoldSelection, error: string): boolean {
    return editor.transact(tr => {
        const bold = tr.doc.type.schema.marks.bold;
        if (!bold || !passages.length) return false;
        const ranges: { from: number; to: number }[] = [];
        for (const passage of passages) {
            const found: typeof ranges = [];
            tr.doc.descendants((node, pos, parent) => {
                if (!node.isText || !node.text || node.marks.length || parent?.type.spec.code
                    || !parent?.type.allowsMarkType(bold)) return;
                const index = node.text.indexOf(passage);
                if (index >= 0 && node.text.lastIndexOf(passage) === index) {
                    found.push({ from: pos + index, to: pos + index + passage.length });
                }
            });
            if (found.length !== 1 || !found[0]) return false;
            ranges.push(found[0]);
        }
        for (const { from, to } of ranges) tr.addMark(from, to, bold.create());
        // BlockNote exposes the pending transaction through editor.document.
        // Throwing here discards it before dispatch if serialization drifted.
        if (blocksToRichMarkdown(editor.document) !== preview) throw new Error(error);
        return true;
    });
}
