import { normalizeBlockNoteColor } from './colors';
import {
    isRecord,
    isUnknownArray,
    type InlineNode,
    type MarkdownBlock,
    type MarkdownRecord,
    toBlockArray,
    toInlineArray,
} from './model';

function convertToWikilinks(content: unknown): unknown {
    const nodes = toInlineArray(content);
    if (!nodes) return content;
    const next: InlineNode[] = [];
    for (const item of nodes) {
        if (item.type === 'text' && typeof item.text === 'string') {
            const regex = /\[\[([^\][|#]+)(?:#([^\][|]+))?(?:\|([^\][]+))?\]\]/g;
            let lastIndex = 0;
            let match: RegExpExecArray | null;
            while ((match = regex.exec(item.text)) !== null) {
                const target = match[1];
                if (target === undefined) continue;
                const start = match.index;
                const fullMatch = match[0];
                const section = match[2];
                const alias = match[3];
                if (start > lastIndex) {
                    next.push({ ...item, text: item.text.slice(lastIndex, start) });
                }
                next.push({
                    type: 'wikilink',
                    props: {
                        title: alias || (section ? `${target}#${section}` : target),
                        target: target + (section ? `#${section}` : ''),
                    },
                });
                lastIndex = start + fullMatch.length;
            }
            if (lastIndex < item.text.length) {
                next.push({ ...item, text: item.text.slice(lastIndex) });
            }
        } else if (item.type === 'link') {
            next.push({ ...item, content: convertToWikilinks(item.content) });
        } else {
            next.push(item);
        }
    }
    return next;
}

function convertTableWikilinks(tableContent: MarkdownRecord): MarkdownRecord {
    const rows = isUnknownArray(tableContent.rows) ? tableContent.rows : [];
    return {
        ...tableContent,
        rows: rows.map((row) => {
            if (!isRecord(row) || !isUnknownArray(row.cells)) return row;
            return {
                ...row,
                cells: row.cells.map((cell) => {
                    if (isUnknownArray(cell)) return convertToWikilinks(cell);
                    if (isRecord(cell) && isUnknownArray(cell.content)) {
                        return { ...cell, content: convertToWikilinks(cell.content) };
                    }
                    return cell;
                }),
            };
        }),
    };
}

function processBlocksForWikilinks(blocks: unknown): MarkdownBlock[] | null {
    const parsed = toBlockArray(blocks);
    if (!parsed) return null;
    return parsed.map((block): MarkdownBlock => {
        const next = { ...block };
        if (isRecord(next.content)
            && next.content.type === 'tableContent'
            && isUnknownArray(next.content.rows)) {
            next.content = convertTableWikilinks(next.content);
        } else if (next.content) {
            next.content = convertToWikilinks(next.content);
        }
        const children = processBlocksForWikilinks(next.children);
        if (children) next.children = children;
        return next;
    });
}

const CITATION_BRACKET_RE = /\[@([a-z][a-z0-9_:-]*(?:\s*;\s*@[a-z][a-z0-9_:-]*)*)\]/gi;
const CITATION_NAKED_RE = /(^|[\s(])@([a-z][a-z0-9_:-]*)\b/g;

interface CitationToken {
    readonly end: number;
    readonly keys: string[];
    readonly start: number;
}

function citationTokens(text: string): CitationToken[] {
    const tokens: CitationToken[] = [];
    CITATION_BRACKET_RE.lastIndex = 0;
    let match: RegExpExecArray | null;
    while ((match = CITATION_BRACKET_RE.exec(text)) !== null) {
        const inner = match[1];
        if (inner === undefined) continue;
        const keys = inner.split(';')
            .map((value) => value.replace(/^\s*@?/, '').trim())
            .filter((value) => value.length > 0);
        tokens.push({ start: match.index, end: match.index + match[0].length, keys });
    }
    CITATION_NAKED_RE.lastIndex = 0;
    while ((match = CITATION_NAKED_RE.exec(text)) !== null) {
        const prefix = match[1] ?? '';
        const key = match[2];
        if (key === undefined) continue;
        const start = match.index + prefix.length;
        if (tokens.some((token) => start >= token.start && start < token.end)) continue;
        tokens.push({ start, end: start + 1 + key.length, keys: [key] });
    }
    return tokens.sort((left, right) => left.start - right.start);
}

function convertToCitations(content: unknown): unknown {
    const nodes = toInlineArray(content);
    if (!nodes) return content;
    const next: InlineNode[] = [];
    for (const item of nodes) {
        if (item.type !== 'text') {
            next.push(item.type === 'link' && isUnknownArray(item.content)
                ? { ...item, content: convertToCitations(item.content) }
                : item);
            continue;
        }
        if (typeof item.text !== 'string' || !item.text) {
            next.push(item);
            continue;
        }
        const tokens = citationTokens(item.text);
        if (tokens.length === 0) {
            next.push(item);
            continue;
        }
        let last = 0;
        for (const token of tokens) {
            if (token.start > last) next.push({ ...item, text: item.text.slice(last, token.start) });
            token.keys.forEach((key, index) => {
                if (index > 0) next.push({ ...item, text: '; ' });
                next.push({ type: 'cite', props: { citationKey: key } });
            });
            last = token.end;
        }
        if (last < item.text.length) next.push({ ...item, text: item.text.slice(last) });
    }
    return next;
}

type InlineConverter = (content: unknown) => unknown;

function processBlocks(blocks: unknown, convert: InlineConverter): MarkdownBlock[] | null {
    const parsed = toBlockArray(blocks);
    if (!parsed) return null;
    return parsed.map((block): MarkdownBlock => {
        const next = { ...block };
        if (next.content) next.content = convert(next.content);
        const children = processBlocks(next.children, convert);
        if (children) next.children = children;
        return next;
    });
}

const MENTION_RE = /@\[([^\]|]*)\|([^\]]*)\]/g;
const DATE_REFERENCE_RE = /@(\d{4}-\d{2}-\d{2})(?:T(\d{2}:\d{2}))?/g;
const INLINE_ICON_RE = /\{\{gnosi-icon:([^}\s]+)\}\}/g;

type TokenBuilder = (match: RegExpExecArray) => InlineNode;

function convertTextTokens(content: unknown, regex: RegExp, build: TokenBuilder): unknown {
    const nodes = toInlineArray(content);
    if (!nodes) return content;
    const next: InlineNode[] = [];
    for (const item of nodes) {
        if (item.type === 'link' && isUnknownArray(item.content)) {
            next.push({ ...item, content: convertTextTokens(item.content, regex, build) });
            continue;
        }
        if (item.type !== 'text' || typeof item.text !== 'string') {
            next.push(item);
            continue;
        }
        let lastIndex = 0;
        regex.lastIndex = 0;
        let found = false;
        let match: RegExpExecArray | null;
        while ((match = regex.exec(item.text)) !== null) {
            found = true;
            if (match.index > lastIndex) {
                next.push({ ...item, text: item.text.slice(lastIndex, match.index) });
            }
            next.push(build(match));
            lastIndex = match.index + match[0].length;
        }
        if (!found) {
            next.push(item);
        } else if (lastIndex < item.text.length) {
            next.push({ ...item, text: item.text.slice(lastIndex) });
        }
    }
    return next;
}

function convertMentions(content: unknown): unknown {
    return convertTextTokens(content, MENTION_RE, (match) => ({
        type: 'mention',
        props: { name: (match[1] ?? '').trim(), id: (match[2] ?? '').trim() },
    }));
}

function convertDates(content: unknown): unknown {
    return convertTextTokens(content, DATE_REFERENCE_RE, (match) => ({
        type: 'dateref',
        props: { date: match[1] ?? '', time: match[2] ?? '' },
    }));
}

function decodeInlineIcon(value: string): string {
    try {
        return decodeURIComponent(value);
    } catch {
        return value;
    }
}

function convertInlineIcons(content: unknown): unknown {
    return convertTextTokens(content, INLINE_ICON_RE, (match) => ({
        type: 'inlineIcon',
        props: { value: decodeInlineIcon(match[1] ?? '') },
    }));
}

function normalizeColorFields(record: MarkdownRecord): MarkdownRecord {
    const rawBg = record.backgroundColor;
    const rawText = record.textColor;
    const nextBg = typeof rawBg === 'string' ? normalizeBlockNoteColor(rawBg) : undefined;
    const nextText = typeof rawText === 'string' ? normalizeBlockNoteColor(rawText) : undefined;
    const bgChanged = nextBg !== undefined && nextBg !== rawBg;
    const textChanged = nextText !== undefined && nextText !== rawText;
    if (!bgChanged && !textChanged) return record;
    return {
        ...record,
        ...(bgChanged ? { backgroundColor: nextBg } : {}),
        ...(textChanged ? { textColor: nextText } : {}),
    };
}

function normalizeInlineColors(content: unknown): unknown {
    const nodes = toInlineArray(content);
    if (!nodes) return content;
    return nodes.map((item): InlineNode => {
        if (item.type === 'link' && isUnknownArray(item.content)) {
            return { ...item, content: normalizeInlineColors(item.content) };
        }
        if (item.type === 'text' && isRecord(item.styles)) {
            const normalized = normalizeColorFields(item.styles);
            return normalized === item.styles ? item : { ...item, styles: normalized };
        }
        return item;
    });
}

function normalizeTableColors(tableContent: MarkdownRecord): MarkdownRecord {
    const rows = isUnknownArray(tableContent.rows) ? tableContent.rows : [];
    return {
        ...tableContent,
        rows: rows.map((row) => {
            if (!isRecord(row) || !isUnknownArray(row.cells)) return row;
            return {
                ...row,
                cells: row.cells.map((cell) => {
                    if (isUnknownArray(cell)) return normalizeInlineColors(cell);
                    if (isRecord(cell)) {
                        const nextCell: MarkdownRecord = { ...cell };
                        if (isUnknownArray(cell.content)) {
                            nextCell.content = normalizeInlineColors(cell.content);
                        }
                        if (isRecord(cell.props)) {
                            nextCell.props = normalizeColorFields(cell.props);
                        }
                        return nextCell;
                    }
                    return cell;
                }),
            };
        }),
    };
}

function stripInlineBackground(nodes: readonly InlineNode[]): InlineNode[] {
    return nodes.map((item): InlineNode => {
        if (item.type !== 'text' || !isRecord(item.styles) || !('backgroundColor' in item.styles)) {
            return item;
        }
        const rest: MarkdownRecord = {};
        for (const [key, value] of Object.entries(item.styles)) {
            if (key !== 'backgroundColor') rest[key] = value;
        }
        return { ...item, styles: rest };
    });
}

function promoteUniformHeadingBackground(block: MarkdownBlock): MarkdownBlock {
    if (block.type !== 'heading') return block;
    const existingBg = isRecord(block.props) ? block.props.backgroundColor : undefined;
    if (typeof existingBg === 'string' && existingBg && existingBg !== 'default') {
        return block;
    }
    const nodes = toInlineArray(block.content);
    if (!nodes || nodes.length === 0) return block;

    let sharedBg: string | undefined;
    for (const item of nodes) {
        if (item.type !== 'text') return block;
        const text = typeof item.text === 'string' ? item.text : '';
        if (!text.trim()) continue;
        const bg = isRecord(item.styles) ? item.styles.backgroundColor : undefined;
        if (typeof bg !== 'string' || !bg || bg === 'default') return block;
        if (sharedBg === undefined) sharedBg = bg;
        else if (sharedBg !== bg) return block;
    }
    if (!sharedBg) return block;

    return {
        ...block,
        props: { ...(isRecord(block.props) ? block.props : {}), backgroundColor: sharedBg },
        content: stripInlineBackground(nodes),
    };
}

function normalizeBlockColors(blocks: unknown): MarkdownBlock[] | null {
    const parsed = toBlockArray(blocks);
    if (!parsed) return null;
    return parsed.map((block): MarkdownBlock => {
        let next: MarkdownBlock = { ...block };
        if (isRecord(next.props)) {
            next.props = normalizeColorFields(next.props);
        }
        if (isRecord(next.content)
            && next.content.type === 'tableContent'
            && isUnknownArray(next.content.rows)) {
            next.content = normalizeTableColors(next.content);
        } else if (next.content) {
            next.content = normalizeInlineColors(next.content);
        }
        next = promoteUniformHeadingBackground(next);
        const children = normalizeBlockColors(next.children);
        if (children) next.children = children;
        return next;
    });
}

export function processInlineSyntax(blocks: unknown): MarkdownBlock[] {
    const withWikilinks = processBlocksForWikilinks(blocks) ?? [];
    const withCitations = processBlocks(withWikilinks, convertToCitations) ?? [];
    const withMentions = processBlocks(withCitations, convertMentions) ?? [];
    const withDates = processBlocks(withMentions, convertDates) ?? [];
    const withIcons = processBlocks(withDates, convertInlineIcons) ?? [];
    return normalizeBlockColors(withIcons) ?? [];
}
