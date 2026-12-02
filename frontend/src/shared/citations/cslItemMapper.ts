import { bibliographicDetails, bibliographicValues, creatorRoles } from './bibliographicMetadata';
import { withReferenceFieldNames } from './referenceFieldNames';
import {
    LABEL_TO_ZOTERO_TYPE,
    ZOTERO_TO_CSL_TYPE,
} from './zoteroSchema';

type MetadataRecord = Readonly<Record<string, unknown>>;

export interface CslName {
    readonly family?: string;
    readonly given?: string;
    readonly literal?: string;
}

export interface CslItem {
    readonly [key: string]: unknown;
    readonly author?: readonly CslName[];
    readonly id: string;
    readonly title: string;
    readonly type: string;
}

export type CslItemMap = Readonly<Record<string, CslItem>>;

export interface VaultResourcePage {
    readonly metadata?: unknown;
    readonly title?: unknown;
}

interface StructuredAuthor {
    readonly cognom1?: string;
    readonly cognom2?: string;
    readonly nom?: string;
}

const zoteroToCslType: Readonly<Record<string, string>> = ZOTERO_TO_CSL_TYPE;
const labelToZoteroType: Readonly<
    Record<string, Readonly<Record<string, string>>>
> = LABEL_TO_ZOTERO_TYPE;

const LEGACY_TYPE_ALIASES: Readonly<Record<string, string>> = {
    'Article científic': 'article-journal',
    'Article de revista': 'article-journal',
    'Article divulgatiu': 'article-magazine',
    Tesis: 'thesis',
    Manual: 'book',
    'Secció de Llibre': 'chapter',
    Ponència: 'paper-conference',
    Curs: 'document',
    Relat: 'document',
    Document: 'document',
    Vídeo: 'motion_picture',
    'Entrevista/testimoni': 'interview',
};

function isRecord(value: unknown): value is MetadataRecord {
    return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function scalarText(value: unknown): string {
    if (typeof value === 'string') return value;
    if (
        typeof value === 'number'
        || typeof value === 'bigint'
        || typeof value === 'boolean'
    ) {
        return String(value);
    }
    return '';
}

export function resolveCslType(raw: unknown): string {
    if (typeof raw !== 'string' || !raw) return 'document';
    const canonical = zoteroToCslType[raw];
    if (canonical) return canonical;
    for (const labels of Object.values(labelToZoteroType)) {
        const zoteroType = labels[raw];
        if (!zoteroType) continue;
        const resolved = zoteroToCslType[zoteroType];
        if (resolved) return resolved;
    }
    return 'document';
}

function parseAuthors(authors: unknown): CslName[] {
    if (typeof authors !== 'string' || !authors) return [];
    const parts = authors.includes(';')
        ? authors.split(';').map((part) => part.trim()).filter(Boolean)
        : [authors.trim()];
    const output: CslName[] = [];
    for (const part of parts) {
        if (/,\s/.test(part) && part.split(',').length === 2) {
            const [family = '', given = ''] = part
                .split(',')
                .map((namePart) => namePart.trim());
            if (family) output.push({ family, given });
            continue;
        }
        if (part.includes(',')) {
            for (const author of part.split(',').map((value) => value.trim()).filter(Boolean)) {
                const tokens = author.split(/\s+/);
                const family = tokens.at(-1);
                if (!family) continue;
                output.push(tokens.length === 1
                    ? { family }
                    : { family, given: tokens.slice(0, -1).join(' ') });
            }
            continue;
        }
        const tokens = part.split(/\s+/);
        const family = tokens.at(-1);
        if (!family) continue;
        output.push(tokens.length === 1
            ? { family }
            : { family, given: tokens.slice(0, -1).join(' ') });
    }
    return output;
}

function isStructuredAuthor(value: unknown): value is StructuredAuthor {
    if (!isRecord(value)) return false;
    return (
        typeof value.cognom1 === 'string'
        || typeof value.cognom2 === 'string'
        || typeof value.nom === 'string'
    );
}

const authorPriorities = new Map([['Autoria', 0], ['Autoría', 1], ['Authors', 2]]);

function findStructuredAuthors(metadata: MetadataRecord): StructuredAuthor[] | null {
    const roles = creatorRoles(metadata);
    const entries = Object.entries(metadata).sort(([a], [b]) =>
        (authorPriorities.get(a) ?? 3) - (authorPriorities.get(b) ?? 3));
    for (const [name, value] of entries) {
        if ((roles[name] ?? 'author') !== 'author') continue;
        if (!Array.isArray(value)) continue;
        const structured = value.filter(isStructuredAuthor);
        if (structured.length > 0) return structured;
    }
    return null;
}

function structuredAuthorsToCsl(authors: readonly StructuredAuthor[]): CslName[] {
    const output: CslName[] = [];
    for (const author of authors) {
        const family = [author.cognom1, author.cognom2]
            .map((surname) => surname?.trim() ?? '')
            .filter(Boolean)
            .join(' ');
        const given = author.nom?.trim() ?? '';
        if (!family && !given) continue;
        if (!family) output.push({ literal: given });
        else output.push({ family, ...(given ? { given } : {}) });
    }
    return output;
}

export function recursosPageToCsl(page: VaultResourcePage | null, resolvedCitationKey?: string): CslItem | null {
    if (!page) return null;
    const metadata = bibliographicValues(withReferenceFieldNames(isRecord(page.metadata) ? page.metadata : {}));
    const id = resolvedCitationKey || scalarText(metadata['Citation Key']);
    if (!id) return null;
    const typeRaw = scalarText(metadata['Item Type']);
    const type = LEGACY_TYPE_ALIASES[typeRaw] || resolveCslType(typeRaw);
    const title = scalarText(page.title) || scalarText(metadata.Title);
    const item: Record<string, unknown> & {
        author?: readonly CslName[];
        id: string;
        title: string;
        type: string;
    } = { id, title, type };

    const structured = findStructuredAuthors(metadata);
    const authors = structured
        ? structuredAuthorsToCsl(structured)
        : parseAuthors(metadata.Autoria || metadata['Autoría'] || metadata.Authors);
    if (authors.length > 0) item.author = authors;

    Object.assign(item, bibliographicDetails(metadata));
    for (const [column, role] of Object.entries(creatorRoles(metadata))) {
        if (role === 'author') continue;
        const value = metadata[column];
        if (!Array.isArray(value)) continue;
        const people = structuredAuthorsToCsl(value.filter(isStructuredAuthor));
        if (people.length > 0) item[role] = people;
    }
    item.title = title;
    return item;
}
