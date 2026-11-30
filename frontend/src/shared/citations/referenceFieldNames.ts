import {
    REFERENCE_CREATOR_ROLES, REFERENCE_DATE_FIELDS, REFERENCE_FIELD_LABELS,
    REFERENCE_TEXT_FIELDS, REFERENCE_ZOTERO_FIELDS,
} from '../../generated/referenceCatalog';

export function normalizeReferenceFieldName(name: string): string {
    return name.toLowerCase().normalize('NFD').replace(/[^\p{L}\p{N}]/gu, '');
}

const fields = new Set([
    ...Object.keys(REFERENCE_TEXT_FIELDS), ...Object.keys(REFERENCE_DATE_FIELDS),
    ...Object.keys(REFERENCE_CREATOR_ROLES), ...Object.keys(REFERENCE_FIELD_LABELS),
]);
const canonicalNames = new Map([...fields].map(field => [normalizeReferenceFieldName(field), field]));
const aliases = new Map<string, Set<string>>();

for (const field of fields) {
    // The CSL variable `publisher` also represents institutions. Zotero
    // distinguishes publishers and institutions as separate source fields.
    const identifiers = [field === 'Institució' ? undefined : REFERENCE_TEXT_FIELDS[field], REFERENCE_DATE_FIELDS[field], REFERENCE_CREATOR_ROLES[field]];
    for (const alias of [
        ...(REFERENCE_ZOTERO_FIELDS[field] ?? []),
        ...(REFERENCE_FIELD_LABELS[field] ?? []), ...identifiers,
    ]) {
        if (!alias) continue;
        const normalized = normalizeReferenceFieldName(alias);
        if (field === 'Estat de publicació' && normalized === 'status') continue;
        const matches = aliases.get(normalized) ?? new Set<string>();
        matches.add(field);
        aliases.set(normalized, matches);
    }
}

/** Resolves a known bibliographic name without guessing when an alias has multiple meanings. */
export function referenceFieldName(name: string): string | undefined {
    const normalized = normalizeReferenceFieldName(name);
    const canonical = canonicalNames.get(normalized);
    if (canonical) return canonical;
    const matches = aliases.get(normalized);
    return matches?.size === 1 ? matches.values().next().value : undefined;
}

export function referenceFieldValue(metadata: Readonly<Record<string, unknown>>, field: string): unknown {
    if (Object.hasOwn(metadata, field)) return metadata[field];
    const normalized = normalizeReferenceFieldName(field);
    const variants = Object.keys(metadata).filter(name => normalizeReferenceFieldName(name) === normalized);
    if (variants.length) return variants.length === 1 ? metadata[variants[0] ?? ''] : undefined;
    const matches = Object.keys(metadata).filter(name => referenceFieldName(name) === field);
    return matches.length === 1 ? metadata[matches[0] ?? ''] : undefined;
}

export function withReferenceFieldNames(metadata: Readonly<Record<string, unknown>>): Record<string, unknown> {
    const values = { ...metadata };
    const knownFields = new Set(Object.keys(metadata).map(referenceFieldName));
    for (const field of knownFields) {
        if (!field || Object.hasOwn(values, field)) continue;
        const value = referenceFieldValue(metadata, field);
        if (value !== undefined) values[field] = value;
    }
    return values;
}
