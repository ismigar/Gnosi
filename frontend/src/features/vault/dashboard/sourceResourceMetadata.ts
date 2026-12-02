import { REFERENCE_CREATOR_ROLES } from '../../../generated/referenceCatalog';
import { bibliographicValues, isMetadata } from '../../../shared/citations/bibliographicMetadata';
import { normalizeReferenceFieldName, referenceFieldName, referenceFieldValue } from '../../../shared/citations/referenceFieldNames';
import { getFieldConfig, getFieldType, getMetaValue, getSchemaFieldNames, type VaultSchema } from '../../../shared/records/model/schemaUtils';
import { parseAuthorsString } from '../../../shared/resources/fileResource';
import { authorSortLabel, dedupeAuthors } from '../properties/autoriaUtils';
import type { Metadata } from './types';

const creatorColumns = new Map(Object.entries(REFERENCE_CREATOR_ROLES).map(([name, role]) => [role, name]));

function registeredAliases(schema: VaultSchema, name: string): string[] {
    const aliases = getFieldConfig(schema, name).aliases;
    return Array.isArray(aliases) ? aliases.filter((alias): alias is string => typeof alias === 'string') : [];
}

function fieldOwners(entries: Iterable<readonly [string, string]>): Map<string, string | null> {
    const owners = new Map<string, string | null>();
    for (const [key, name] of entries) {
        const previous = owners.get(key);
        owners.set(key, previous === undefined || previous === name ? name : null);
    }
    return owners;
}

export function tableFields(schema: VaultSchema, metadata: Metadata): Metadata {
    const names = getSchemaFieldNames(schema);
    const aliases = names.flatMap(name => registeredAliases(schema, name).map(alias => [alias, name] as const));
    const exactAliases = fieldOwners(aliases);
    const normalizedNames = fieldOwners(names.map(name => [normalizeReferenceFieldName(name), name]));
    const normalizedAliases = fieldOwners(aliases.map(([alias, name]) => [normalizeReferenceFieldName(alias), name]));
    const matches = new Map<string, string[]>();
    for (const key of Object.keys(metadata)) {
        if (names.includes(key)) continue;
        const normalized = normalizeReferenceFieldName(key);
        const owner = exactAliases.has(key) ? exactAliases.get(key) :
            normalizedNames.has(normalized) ? normalizedNames.get(normalized) : normalizedAliases.get(normalized);
        if (owner) matches.set(owner, [...(matches.get(owner) ?? []), key]);
    }
    return Object.fromEntries(names.flatMap(name => {
        const candidates = matches.get(name) ?? [];
        const alias = candidates.find(candidate => exactAliases.get(candidate) === name) ??
            (candidates.length === 1 ? candidates[0] : undefined);
        const direct = getMetaValue({ metadata }, schema, name);
        const value = direct === undefined && alias ? metadata[alias] : direct;
        return value === undefined ? [] : [[name, value]];
    }));
}

export function canonicalColumn(schema: VaultSchema, name: string): string | undefined {
    const type = getFieldType(schema, name);
    if (type === 'title') return 'Title';
    if (type === 'status') return undefined;
    const role = getFieldConfig(schema, name).citation_role;
    const explicitRole = type === 'autoria' && typeof role === 'string' ? creatorColumns.get(role) : undefined;
    return explicitRole ?? referenceFieldName(name) ?? registeredAliases(schema, name).map(referenceFieldName).find(Boolean);
}

export function sourceTableFields(
    schema: VaultSchema,
    suggested: Metadata,
    keepUnmapped = false,
): Metadata {
    const extras = suggested['Zotero Extras'];
    const values = { ...(isMetadata(extras) ? extras : {}), ...bibliographicValues(suggested) };
    let fields = tableFields(schema, values);
    const columns = new Map(getSchemaFieldNames(schema).map(name => [name, canonicalColumn(schema, name)]));
    if (getFieldType(schema, 'Autoria') === 'autoria' && columns.get('Autoria') === 'Autoría') {
        for (const [name, canonical] of columns) {
            if (name !== 'Autoria' && canonical === 'Autoría') {
                columns.delete(name);
            }
        }
        fields = Object.fromEntries(Object.entries(fields).filter(([name]) => columns.has(name)));
        // Prefer the provider's structured author when both representations exist.
        const structured = referenceFieldValue(values, 'Autoría');
        if (Array.isArray(structured) && structured.length && !Array.isArray(fields.Autoria)) {
            fields.Autoria = structured;
        }
    }
    const names = [...columns.keys()];
    const unlabelledCreators = names.filter(name => getFieldType(schema, name) === 'autoria' && !columns.get(name));
    if (![...columns.values()].includes('Autoría') && unlabelledCreators.length === 1 && unlabelledCreators[0]) {
        columns.set(unlabelledCreators[0], 'Autoría');
    }

    for (const [name, canonical] of columns) {
        if (canonical && !Object.hasOwn(fields, name)) {
            const equivalent = names.filter(candidate => columns.get(candidate) === canonical);
            const preferred = equivalent.includes(canonical) ? canonical :
                (equivalent.length === 1 ? equivalent[0] : undefined);
            const value = name === preferred ? referenceFieldValue(values, canonical) : undefined;
            if (value !== undefined) fields[name] = value;
        }
        if (!canonical || !Object.hasOwn(REFERENCE_CREATOR_ROLES, canonical)) continue;
        const value = fields[name];
        if (getFieldType(schema, name) === 'autoria' && typeof value === 'string') {
            fields[name] = parseAuthorsString(value);
        } else if (getFieldType(schema, name) === 'text' && Array.isArray(value)) {
            fields[name] = dedupeAuthors([value]).map(authorSortLabel).join('; ');
        }
    }
    if (!keepUnmapped) return fields;

    const projectedNames = new Set(Object.keys(fields).map(name => columns.get(name) ?? name));
    const remaining = Object.fromEntries(Object.entries(suggested).filter(([name]) =>
        !projectedNames.has(referenceFieldName(name) ?? name) && !Object.hasOwn(fields, name)));
    return { ...remaining, ...fields };
}
