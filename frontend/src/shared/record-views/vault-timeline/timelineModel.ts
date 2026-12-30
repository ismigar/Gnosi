import { unifiedDate, dateBoundary } from '../../dates/unifiedDate';
import { formatVaultDate, parseVaultDate } from '../../records/model/dateUtils';
import { normalizeOptions, optionColorHex } from '../../records/model/optionCatalogUtils';
import { parsePeriod } from '../../dates/projectPlanning';

import type {
    TimelineChartModel,
    TimelineChartNote,
    TimelineFieldConfig,
    TimelineNote,
    TimelineRecord,
    TimelineSchema,
    TimelineSchemaReaders,
    TimelineUnit,
} from './types';


const DAY_MS = 24 * 60 * 60 * 1000;
const PARENT_FIELD_ALIASES = new Set([
    'itemprincipal', 'parentitem', 'parent', 'pare', 'mare',
    'tascamare', 'tareapadre', 'tascaprincipal', 'tareaprincipal', 'parenttask',
]);


function stringifyLegacy(value: unknown): string {
    return Reflect.apply(String, undefined, [value]);
}


function schemaFieldKey(value: unknown): string {
    const values = [value];
    return Reflect.apply(values.join, values, ['']);
}


function foldKey(value: unknown): string {
    return stringifyLegacy(value ?? '')
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/[^a-z0-9]/g, '');
}


function isUnknownArray(value: unknown): value is readonly unknown[] {
    return Array.isArray(value);
}


export function timelineUnitFromConfig(
    config: TimelineFieldConfig,
): TimelineUnit {
    const unit = config.period_unit;
    return unit === 'hours' || unit === 'years' ? unit : 'days';
}


export function resolveTimelineDateFields(
    schema: TimelineSchema,
    dateField: unknown,
    endDateField: unknown,
    readers: TimelineSchemaReaders,
): { readonly dateField?: string; readonly endDateField?: string } {
    const names = readers.fieldNames(schema);
    const resolvedDate = typeof dateField === 'string' && dateField && names.includes(dateField)
        ? dateField
        : readers.fieldEntries(schema).find(([, type]) => type === 'date')?.[0]
            ?? readers.fieldEntries(schema).find(
                ([, type]) => type === 'datetime' || type === 'period',
            )?.[0];
    const endKeys = ['due_date', 'end_date', 'data de venciment', 'venciment'];
    const dateLike = ['date', 'datetime', 'period'];
    const resolvedEnd = typeof endDateField === 'string' && endDateField && names.includes(endDateField)
        ? endDateField
        : names.find((field) => (
            endKeys.includes(field.toLowerCase())
            && dateLike.includes(readers.fieldType(schema, field))
        ));
    return { dateField: resolvedDate, endDateField: resolvedEnd };
}


export function predecessorsFor(
    note: TimelineRecord,
    enhancedPeriod: boolean,
    dateField: string | undefined,
    predecessorField = 'predecessor_ids',
): readonly string[] {
    if (enhancedPeriod && dateField) {
        const value = note.metadata?.[dateField] ?? '';
        const period = parsePeriod(value);
        if (period.version >= 2 || period.dependencies.length || period.predecessorIds.length) {
            return [...new Set([...period.predecessorIds, ...period.dependencies.map(dependency => dependency.predecessorId)])];
        }
    }
    const values = [note.metadata?.[predecessorField], ...(predecessorField === 'predecessor_ids' ? [] : [note.metadata?.predecessor_ids])];
    return [...new Set(values.flatMap(value => Array.isArray(value) ? value.filter((entry): entry is string => typeof entry === 'string' && Boolean(entry)) : []))];
}


export function resolvePredecessorField(schema: TimelineSchema, configured: unknown, readers: TimelineSchemaReaders): string {
    if (typeof configured === 'string' && readers.fieldType(schema, configured) === 'relation') return configured;
    const aliases = new Set(['predecessors', 'predecessor', 'predecessores', 'predecessora', 'predecessors', 'antecessores', 'antecessora', 'antecesores', 'predecesseurs']);
    return readers.fieldEntries(schema).find(([field, type]) => type === 'relation' && aliases.has(foldKey(field)))?.[0] ?? 'predecessor_ids';
}

export function buildTimelineTicks(
    start: Date,
    end: Date,
    unit: TimelineUnit,
) {
    const ticks: { at: Date; label: string }[] = [];
    if (unit === 'years') {
        const firstYear = start.getFullYear();
        const lastYear = end.getFullYear() + 1;
        const step = Math.max(1, Math.ceil((lastYear - firstYear) / 12));
        for (let year = firstYear; year <= lastYear; year += step) {
            const tick = new Date(0);
            tick.setFullYear(year, 0, 1);
            ticks.push({
                at: tick,
                label: year < 0 ? `${String(Math.abs(year))} BCE` : String(year),
            });
        }
        return ticks;
    }
    const span = Math.max(1, end.getTime() - start.getTime());
    const nominal = unit === 'hours' ? 60 * 60 * 1000 : DAY_MS;
    const step = Math.max(nominal, Math.ceil(span / 12 / nominal) * nominal);
    for (let offset = 0; offset <= span + step; offset += step) {
        const at = new Date(start.getTime() + offset);
        ticks.push({
            at,
            label: formatVaultDate(at, { withTime: unit === 'hours' }),
        });
    }
    return ticks;
}


export function resolveParentId(
    note: TimelineRecord,
    schema: TimelineSchema,
    readers: TimelineSchemaReaders,
): string | null {
    const metadata = note.metadata ?? {};
    if (Object.prototype.hasOwnProperty.call(metadata, 'parent_id')) {
        return metadata.parent_id ? stringifyLegacy(metadata.parent_id) : null;
    }
    const direct = metadata.parent_id
        || note.parent_id
        || metadata.source_parent_id;
    if (direct) return stringifyLegacy(direct);
    for (const [field, type] of readers.fieldEntries(schema)) {
        if (type !== 'relation' || !PARENT_FIELD_ALIASES.has(foldKey(field))) {
            continue;
        }
        const value = metadata[field];
        const first = isUnknownArray(value) ? value[0] : value;
        if (first) return stringifyLegacy(first);
    }
    return null;
}


function normalizedMetadataKey(value: unknown): string {
    return stringifyLegacy(value).toLowerCase().replace(/[^a-z0-9]/gi, '');
}


function dateRangeForNote(
    note: TimelineNote,
    schema: TimelineSchema,
    dateField: string | undefined,
    endDateField: string | undefined,
    readers: TimelineSchemaReaders,
): { readonly end: Date; readonly start: Date; readonly hasDates: boolean } | null {
    let hasDates = !dateField;
    let startValue: unknown = note.last_modified;
    let endValue: unknown = null;
    if (dateField) {
        const aliases: Readonly<Record<string, string>> = {
            dateadded: 'created_time',
            datemodified: 'last_edited_time',
        };
        const schemaKey = normalizedMetadataKey(dateField);
        const targetKey = normalizedMetadataKey(aliases[schemaKey] ?? schemaKey);
        const metadataKey = Object.keys(note.metadata ?? {}).find(
            (key) => normalizedMetadataKey(key) === targetKey,
        ) ?? dateField;
        const rawStart = note.metadata?.[metadataKey];
        if (readers.fieldType(schema, dateField) === 'period' || (rawStart && typeof rawStart === 'object' && 'start' in rawStart)) {
            const date = unifiedDate(rawStart, readers.fieldType(schema, dateField));
            const period = { start: dateBoundary(date, 'start'), end: date.kind === 'point' ? '' : dateBoundary(date, 'end') };
            if (period.start && !Number.isNaN(parseVaultDate(period.start).getTime())) {
                startValue = period.start;
                hasDates = true;
            }
            if (period.end && !Number.isNaN(parseVaultDate(period.end).getTime())) {
                endValue = period.end;
            }
            if (date.kind === 'point') endValue = period.start;
        } else {
            if (rawStart && !Number.isNaN(parseVaultDateValue(rawStart).getTime())) {
                startValue = rawStart;
                hasDates = true;
            }
            const rawEnd = endDateField ? note.metadata?.[endDateField] : undefined;
            if (endDateField && rawEnd) {
                const endType = readers.fieldType(schema, endDateField);
                const period = endType === 'period'
                    ? parsePeriod(rawEnd)
                    : null;
                endValue = period ? period.end || period.start : rawEnd;
            }
        }
    }
    const start = parseVaultDateValue(startValue);
    if (Number.isNaN(start.getTime())) return null;
    let end = endValue
        ? parseVaultDateValue(endValue)
        : new Date(start.getTime() + DAY_MS);
    if (Number.isNaN(end.getTime()) || end < start) {
        end = new Date(start.getTime() + DAY_MS);
    }
    return { start, end, hasDates };
}


function parseVaultDateValue(value: unknown): Date {
    if (
        typeof value === 'string'
        || typeof value === 'number'
        || value === null
        || value === undefined
    ) {
        return parseVaultDate(value);
    }
    return parseVaultDate(stringifyLegacy(value));
}


function addHierarchy(
    processedNotes: readonly TimelineChartNote[],
    schema: TimelineSchema,
    readers: TimelineSchemaReaders,
    hasExplicitSorts: boolean,
): TimelineChartNote[] {
    const byId = new Map(processedNotes.map((note) => [note.id, note]));
    const children = new Map<string, TimelineChartNote[]>();
    const roots: TimelineChartNote[] = [];
    for (const note of processedNotes) {
        const parentId = resolveParentId(note, schema, readers);
        if (parentId && parentId !== note.id && byId.has(parentId)) {
            const siblings = children.get(parentId) ?? [];
            siblings.push(note);
            children.set(parentId, siblings);
        } else roots.push(note);
    }

    const summarized = new Map<string, TimelineChartNote>();
    const summarize = (note: TimelineChartNote, seen: Set<string>) => {
        if (seen.has(note.id)) return { start: note.start, end: note.end };
        seen.add(note.id);
        let start = note.hasDates === false ? new Date(8640000000000000) : note.start;
        let end = note.hasDates === false ? new Date(-8640000000000000) : note.end;
        const descendants = children.get(note.id) ?? [];
        for (const child of descendants) {
            const span = summarize(child, seen);
            if (span.start < start) start = span.start;
            if (span.end > end) end = span.end;
        }
        summarized.set(note.id, {
            ...note,
            isParent: descendants.length > 0,
            summaryEnd: end.getTime() === -8640000000000000 ? note.end : end,
            summaryStart: start.getTime() === 8640000000000000 ? note.start : start,
            hasDates: note.hasDates !== false || descendants.some(child => summarized.get(child.id)?.hasDates),
        });
        return { start, end };
    };
    for (const root of roots) summarize(root, new Set());

    const manualOrder = (first: TimelineChartNote, second: TimelineChartNote): number => {
        const a = first.metadata?.timeline_order;
        const b = second.metadata?.timeline_order;
        return (typeof a === 'number' && Number.isFinite(a) ? a : Number.MAX_SAFE_INTEGER)
            - (typeof b === 'number' && Number.isFinite(b) ? b : Number.MAX_SAFE_INTEGER);
    };
    const orderedRoots = hasExplicitSorts ? roots : [...roots].sort((first, second) => {
        const manual = manualOrder(first, second);
        if (manual) return manual;
        const firstStart = summarized.get(first.id)?.summaryStart ?? first.start;
        const secondStart = summarized.get(second.id)?.summaryStart ?? second.start;
        return firstStart.getTime() - secondStart.getTime();
    });
    const flat: TimelineChartNote[] = [];
    const seen = new Set<string>();
    const pushTree = (note: TimelineChartNote, depth: number): void => {
        if (seen.has(note.id)) return;
        seen.add(note.id);
        flat.push({ ...(summarized.get(note.id) ?? note), depth });
        const descendants = [...(children.get(note.id) ?? [])]
            .sort((first, second) => hasExplicitSorts ? 0 : manualOrder(first, second) || first.start.getTime() - second.start.getTime());
        for (const child of descendants) pushTree(child, depth + 1);
    };
    for (const root of orderedRoots) pushTree(root, 0);
    // Keep malformed/cyclic parent relations visible instead of losing records.
    for (const note of processedNotes) if (!seen.has(note.id)) pushTree(note, 0);
    return flat;
}


export function buildTimelineChart({
    dateField,
    endDateField,
    hasExplicitSorts,
    notes,
    readers,
    schema,
    timelineUnit,
}: {
    readonly dateField: string | undefined;
    readonly endDateField: string | undefined;
    readonly hasExplicitSorts: boolean;
    readonly notes: readonly TimelineNote[];
    readonly readers: TimelineSchemaReaders;
    readonly schema: TimelineSchema;
    readonly timelineUnit: TimelineUnit;
}): TimelineChartModel {
    const processed = notes.flatMap((note) => {
        const range = dateRangeForNote(note, schema, dateField, endDateField, readers);
        const fallback = new Date();
        return [{ ...note, ...(range ?? { start: fallback, end: fallback, hasDates: false }), depth: 0 }];
    });
    if (processed.length === 0) return { chartData: [], timeScale: null };
    const dated = processed.filter(note => note.hasDates);
    const minDate = new Date(dated.length ? Math.min(...dated.map(({ start }) => start.getTime())) : Date.now());
    const maxDate = new Date(dated.length ? Math.max(...dated.map(({ end }) => end.getTime())) : minDate);
    const chartEnd = new Date(maxDate.getTime());
    const padding = timelineUnit === 'hours' ? 60 * 60 * 1000
        : timelineUnit === 'days' ? DAY_MS : 365 * DAY_MS;
    chartEnd.setTime(chartEnd.getTime() + padding);
    return {
        chartData: addHierarchy(processed, schema, readers, hasExplicitSorts),
        timeScale: {
            end: chartEnd,
            start: minDate,
            ticks: buildTimelineTicks(minDate, chartEnd, timelineUnit),
        },
    };
}


export function buildBarColorResolver(
    schema: TimelineSchema,
    colorField: unknown,
    readers: TimelineSchemaReaders,
): (note: TimelineChartNote) => string {
    if (!colorField) return () => 'var(--gnosi-action-bg)';
    // Match the schema reader's native template-string coercion (including
    // throwing for symbols), without constraining imported view extensions.
    const options = readers.fieldConfig(schema, schemaFieldKey(colorField)).options;
    const colorMap = new Map(
        (Array.isArray(options) ? normalizeOptions(options) : [])
            .map((option) => [option.name, optionColorHex(option.color)]),
    );
    return (note) => {
        const value = note.metadata?.[schemaFieldKey(colorField)];
        return typeof value === 'string' && colorMap.has(value)
            ? colorMap.get(value) ?? 'var(--gnosi-action-bg)'
            : 'var(--gnosi-action-bg)';
    };
}


export function timelinePosition(
    date: Date,
    start: Date,
    end: Date,
): number {
    return ((date.getTime() - start.getTime())
        / (end.getTime() - start.getTime())) * 100;
}


export function predecessorCandidates(
    rootId: string | null,
    notes: readonly TimelineChartNote[],
    predecessors: (note: TimelineRecord) => readonly string[],
): TimelineChartNote[] {
    if (!rootId) return [];
    const excluded = new Set<string>();
    const stack = [rootId];
    while (stack.length > 0) {
        const current = stack.pop();
        if (!current) continue;
        for (const note of notes) {
            if (!excluded.has(note.id) && predecessors(note).includes(current)) {
                excluded.add(note.id);
                stack.push(note.id);
            }
        }
    }
    return notes.filter((note) => note.id !== rootId && !excluded.has(note.id));
}
