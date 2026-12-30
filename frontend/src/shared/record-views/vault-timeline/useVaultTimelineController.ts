import { logError } from '../../notifications/notifyError';
import { planTimelineMove, timelineMoveTarget, type TimelineMove, type TimelinePlacement } from './timelineMoves';
import { useCallback, useEffect, useId, useMemo, useRef, useState } from 'react';

import { calendarScale, scaleWidth } from './timelineScale';

import { observeElementResize } from '../../platform/browser-events';
import { useLocaleSettings } from '../../i18n/useLocaleSettings';
import { useVaultSelection } from '../../records/hooks/useVaultSelection';
import { useVaultSelectionShortcuts } from '../../records/hooks/useVaultSelectionShortcuts';
import {
    useVaultViewData,
    type VaultViewConfig,
} from '../../records/hooks/useVaultViewData';
import { usePlugins } from '../../plugins/usePlugins';
import { requireFilterNodes } from '../../filtering/filterContracts';
import { formatDate, resolveFieldFormat } from '../../records/model/formatUtils';
import {
    getFieldConfig,
    getFieldType,
    getSchemaFieldEntries,
    getSchemaFieldNames,
    resolveViewFilters,
    resolveViewSorts,
} from '../../records/model/schemaUtils';
import { parsePeriod } from '../../dates/projectPlanning';
import { useTitlePreview } from '../../editor/useTitlePreview';

import {
    buildBarColorResolver,
    buildTimelineChart,
    predecessorCandidates,
    resolveParentId,
    predecessorsFor,
    resolveTimelineDateFields,
    resolvePredecessorField,
    timelinePosition,
    timelineUnitFromConfig,
} from './timelineModel';
import {
    planningSettingsFrom,
    useTimelineScheduling,
} from './useTimelineScheduling';
import type {
    TimelineController,
    TimelineRecord,
    TimelineSchemaReaders,
    TimelineZoom,
    VaultTimelineProps,
} from './types';


const readers: TimelineSchemaReaders = {
    fieldConfig: (schema, field) => getFieldConfig(schema, String(field)),
    fieldEntries: getSchemaFieldEntries,
    fieldNames: getSchemaFieldNames,
    fieldType: (schema, field) => getFieldType(schema, String(field)),
    filters: (view) => requireFilterNodes(resolveViewFilters(view)),
    sorts: resolveViewSorts,
};


export function useVaultTimelineController({
    activeView = {},
    allNotes,
    notes = [],
    onDeletePage,
    onDeleteSelected,
    onNoteSelect,
    onUpdateNote,
    schema = {},
    searchTerm: externalSearchTerm,
}: VaultTimelineProps): TimelineController {
    const { isEnabled, getPluginSettings } = usePlugins();
    const localeSettings = useLocaleSettings();
    const scrollContainerId = useId();
    const [zoomLevel, changeZoom] = useState<TimelineZoom>('month');
    const [fitted, setFitted] = useState(true);
    const [desktopWidth, setDesktopWidth] = useState(320);
    const [compactWidth, setCompactWidth] = useState<number>();
    const [scrollLeft, setScrollLeft] = useState(0);
    const [viewportWidth, setViewportWidth] = useState(1000);
    // Resizing one pane must not carry a wide title column into a narrow pane.
    const narrow = viewportWidth < 560;
    const columnMin = narrow ? Math.min(128, Math.round(viewportWidth * 0.4)) : 220;
    const columnMax = narrow ? Math.min(260, Math.round(viewportWidth * 0.55)) : Math.min(640, viewportWidth - 192);
    const preferredWidth = narrow ? compactWidth ?? Math.round(viewportWidth * 0.46) : desktopWidth;
    const columnWidth = Math.max(columnMin, Math.min(columnMax, preferredWidth));
    const setColumnWidth = (width: number) => {
        const next = Math.max(columnMin, Math.min(columnMax, width));
        if (narrow) setCompactWidth(next);
        else setDesktopWidth(next);
    };
    const [focusDate, setFocusDate] = useState<Date | null>(null);
    const [collapsedIds, setCollapsedIds] = useState<ReadonlySet<string>>(new Set());
    useEffect(() => {
        const element = document.getElementById(scrollContainerId);
        if (!element || typeof ResizeObserver === 'undefined') return;
        return observeElementResize(element, entries => {
            const width = entries[0]?.contentRect.width;
            if (width) setViewportWidth(width);
        });
    }, [scrollContainerId]);
    const setZoomLevel = useCallback((zoom: TimelineZoom) => { changeZoom(zoom); setFitted(false); }, []);
    const toggleCollapsed = useCallback((id: string) => {
        setCollapsedIds(current => {
            const next = new Set(current);
            if (next.has(id)) next.delete(id); else next.add(id);
            return next;
        });
    }, []);
    const [selectingPredecessorFor, setSelectingPredecessorFor] = useState<
        string | null
    >(null);
    const [internalSearchTerm, setInternalSearchTerm] = useState('');
    const searchTerm = externalSearchTerm ?? internalSearchTerm;
    const setSearchTerm = externalSearchTerm === undefined
        ? setInternalSearchTerm
        : (): void => undefined;
    const hasExplicitSorts = useMemo(
        () => readers.sorts(activeView).length > 0,
        [activeView],
    );
    const view = useMemo<VaultViewConfig>(() => ({
        filters: readers.filters(activeView),
        search: searchTerm,
        sorts: readers.sorts(activeView, {
            field: 'last_modified',
            direction: 'desc',
        }),
    }), [activeView, searchTerm]);
    const { sortedPages } = useVaultViewData({
        pages: notes,
        schema,
        view,
        searchTerm,
    });
    const sortedNotes = sortedPages;
    const selection = useVaultSelection(sortedNotes);
    const titlePreview = useTitlePreview({ onOpenPage: onNoteSelect });

    const handleBulkDelete = useCallback((): void => {
        if (selection.selectedIds.size === 0) return;
        if (onDeleteSelected) {
            onDeleteSelected(new Set(selection.selectedIds));
            selection.clearSelection();
            return;
        }
        if (onDeletePage) {
            for (const id of selection.selectedIds) {
                const note = notes.find((candidate) => candidate.id === id);
                if (note) onDeletePage(id, note.title);
            }
            selection.clearSelection();
        }
    }, [notes, onDeletePage, onDeleteSelected, selection]);

    useVaultSelectionShortcuts({
        selectAll: selection.selectAll,
        clearSelection: selection.clearSelection,
        onDeleteSelected: handleBulkDelete,
    });

    const { dateField, endDateField } = useMemo(() => resolveTimelineDateFields(
        schema,
        activeView.dateField,
        activeView.endDateField,
        readers,
    ), [activeView.dateField, activeView.endDateField, schema]);
    const fieldConfig = readers.fieldConfig(schema, dateField);
    const timelineUnit = timelineUnitFromConfig(fieldConfig);
    const enhancedPeriod = isEnabled('project-planning')
        && ['date', 'datetime', 'period'].includes(readers.fieldType(schema, dateField));
    const planningSettings = planningSettingsFrom(
        getPluginSettings('project-planning'),
    );
    const skipNonWorkingDays = fieldConfig.skip_non_working_days !== false;
    const predecessorField = resolvePredecessorField(schema, activeView.predecessorField, readers);
    const getPredecessors = useCallback(
        (note: TimelineRecord) => predecessorsFor(note, enhancedPeriod, dateField, predecessorField),
        [dateField, enhancedPeriod, predecessorField],
    );
    const chart = useMemo(() => buildTimelineChart({
        dateField,
        endDateField,
        hasExplicitSorts,
        notes: sortedNotes,
        readers,
        schema,
        timelineUnit,
    }), [
        dateField,
        endDateField,
        hasExplicitSorts,
        schema,
        sortedNotes,
        timelineUnit,
    ]);
    const schedulingNotes = allNotes ?? notes;
    const allChart = useMemo(() => buildTimelineChart({ dateField, endDateField, hasExplicitSorts: false,
        notes: schedulingNotes, readers, schema, timelineUnit }), [dateField, endDateField, schedulingNotes, schema, timelineUnit]);
    const [movingRow, setMovingRow] = useState(false);
    const [moveError, setMoveError] = useState(false);
    const moveLock = useRef(false);
    const moveNotes = useMemo(() => {
        const all = buildTimelineChart({ dateField, endDateField, hasExplicitSorts,
            notes, readers, schema, timelineUnit }).chartData;
        const included = new Set(all.map(note => note.id));
        return [...all, ...notes.filter(note => !included.has(note.id))];
    }, [dateField, endDateField, hasExplicitSorts, notes, schema, timelineUnit]);
    const parentOf = useCallback((note: TimelineRecord) => resolveParentId(note, schema, readers), [schema]);
    const canMoveRow = useCallback((id: string, action?: TimelineMove) => (
        Boolean(onUpdateNote) && !hasExplicitSorts && !movingRow
        && (!action || Boolean(timelineMoveTarget(moveNotes, parentOf, id, action)))
    ), [onUpdateNote, hasExplicitSorts, movingRow, moveNotes, parentOf]);
    const dropRow = useCallback(async (id: string, targetId: string, placement: TimelinePlacement) => {
        if (!onUpdateNote || hasExplicitSorts || moveLock.current) return;
        const changes = planTimelineMove(moveNotes, parentOf, id, targetId, placement);
        if (!changes.length) return;
        moveLock.current = true;
        setMovingRow(true);
        setMoveError(false);
        try {
            for (const change of changes) await onUpdateNote(change.id, change.patch);
        } catch (error) {
            setMoveError(true);
            logError('timeline-row-move', error);
        } finally {
            moveLock.current = false;
            setMovingRow(false);
        }
    }, [onUpdateNote, hasExplicitSorts, moveNotes, parentOf]);
    const moveRow = useCallback(async (id: string, action: TimelineMove) => {
        const target = timelineMoveTarget(moveNotes, parentOf, id, action);
        if (target) await dropRow(id, target.id, target.placement);
    }, [moveNotes, parentOf, dropRow]);
    const scheduleOptions = useMemo(() => ({
        chartData: allChart.chartData,
        dateField,
        endDateField,
        enhancedPeriod,
        notes: schedulingNotes,
        onUpdateNote,
        planningSettings,
        predecessors: getPredecessors,
        predecessorField,
        readers,
        schema,
        skipNonWorkingDays,
        timelineUnit,
    }), [
        allChart.chartData,
        dateField,
        endDateField,
        enhancedPeriod,
        getPredecessors,
        schedulingNotes,
        onUpdateNote,
        planningSettings,
        predecessorField,
        schema,
        skipNonWorkingDays,
        timelineUnit,
    ]);
    const scheduling = useTimelineScheduling(scheduleOptions);
    const handleAddPredecessor = useCallback(async (
        noteId: string,
        predecessorId: string,
    ): Promise<void> => {
        await scheduling.addPredecessor(noteId, predecessorId);
        setSelectingPredecessorFor(null);
    }, [scheduling]);

    const fieldFormat = useMemo(
        () => resolveFieldFormat(fieldConfig, localeSettings),
        [fieldConfig, localeSettings],
    );
    const shortDates = useMemo(() => new Intl.DateTimeFormat(localeSettings.dateLocale,
        timelineUnit === 'years' ? { year: 'numeric' }
            : timelineUnit === 'hours' ? { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }
                : { day: 'numeric', month: 'short' }), [localeSettings.dateLocale, timelineUnit]);
    const formatTimelineDate = useCallback((date: Date): string => {
        const day = formatDate(date, {
            dateFormat: fieldFormat.dateFormat,
            type: 'date',
            locale: fieldFormat.dateLocale,
        });
        if (timelineUnit !== 'hours') return day;
        return `${day} ${date.toLocaleTimeString(localeSettings.dateLocale, { hour: '2-digit', minute: '2-digit' })}`;
    }, [fieldFormat, localeSettings.dateLocale, timelineUnit]);
    const colorField = activeView.colorField || readers.fieldEntries(schema).find(([, type]) => type === 'status')?.[0] || '';
    const getBarColor = useMemo(
        () => buildBarColorResolver(schema, colorField, readers),
        [colorField, schema],
    );
    const timeScale = useMemo(() => calendarScale(chart.timeScale, timelineUnit, zoomLevel,
        localeSettings.dateLocale, fitted, focusDate, viewportWidth - columnWidth), [chart.timeScale, timelineUnit, zoomLevel, localeSettings.dateLocale, fitted, focusDate, viewportWidth, columnWidth]);
    const visibleNotes = useMemo(() => {
        let hiddenDepth: number | null = null;
        const visible = [];
        for (const note of chart.chartData) {
            if (hiddenDepth !== null && note.depth > hiddenDepth) continue;
            hiddenDepth = collapsedIds.has(note.id) ? note.depth : null;
            visible.push(note);
        }
        return visible;
    }, [chart.chartData, collapsedIds]);
    const dateValueForProgress = (note: TimelineRecord) => dateField ? note.metadata?.[dateField] : null;
    const calculatePosition = useCallback((date: Date): number => (
        timeScale
            ? timelinePosition(date, timeScale.start, timeScale.end)
            : 0
    ), [timeScale]);
    const candidates = useMemo(() => predecessorCandidates(
        selectingPredecessorFor,
        allChart.chartData,
        getPredecessors,
    ), [allChart.chartData, getPredecessors, selectingPredecessorFor]);
    const scroll = useCallback((direction: 'left' | 'right'): void => {
        const step = Math.min(300, (viewportWidth - columnWidth) * 0.9);
        document.getElementById(scrollContainerId)?.scrollBy({
            left: direction === 'left' ? -step : step,
            behavior: 'smooth',
        });
    }, [columnWidth, scrollContainerId, viewportWidth]);
    const scaleMinWidth = `${String(scaleWidth(timeScale, timelineUnit, zoomLevel, viewportWidth - columnWidth, fitted))}px`;
    const goToDate = useCallback((date: Date) => { setFocusDate(new Date(date)); setFitted(false); }, []);
    useEffect(() => {
        if (!focusDate || !timeScale) return;
        const frame = requestAnimationFrame(() => {
            const element = document.getElementById(scrollContainerId);
            if (!element) return;
            const position = timelinePosition(focusDate, timeScale.start, timeScale.end);
            element.scrollTo({ left: Math.max(0, position / 100 * Number.parseFloat(scaleMinWidth) - (element.clientWidth - columnWidth) / 2), behavior: 'smooth' });
        });
        return () => { cancelAnimationFrame(frame); };
    }, [focusDate, timeScale, scrollContainerId, scaleMinWidth, columnWidth]);
    const fitProject = useCallback(() => {
        setFitted(true); setFocusDate(null);
        document.getElementById(scrollContainerId)?.scrollTo({ left: 0, behavior: 'smooth' });
    }, [scrollContainerId]);

    return {
        movingRow, moveError, canMoveRow, moveRow, dropRow,
        canEditDates: Boolean(onUpdateNote && dateField && (['date', 'datetime', 'period'].includes(readers.fieldType(schema, dateField)) || (endDateField && endDateField !== dateField))),
        canEditDependencies: Boolean(onUpdateNote),
        scrollLeft, setScrollLeft, viewportWidth, columnWidth, columnMin, columnMax, setColumnWidth, visibleNotes, collapsedIds, toggleCollapsed,
        fitProject, goToDate, goToToday: () => { goToDate(new Date()); },
        removePredecessor: scheduling.removePredecessor,
        updateDates: scheduling.updateDates, undo: scheduling.undo,
        canUndo: scheduling.canUndo, saving: scheduling.saving || movingRow, timelineUnit,
        activeFiltersCount: readers.filters(activeView).length,
        activeSortsCount: readers.sorts(activeView).length,
        calculatePosition,
        chartData: chart.chartData,
        clearSelection: selection.clearSelection,
        externalSearch: externalSearchTerm !== undefined,
        formatTimelineDate,
        formatShortDate: date => shortDates.format(date),
        formatShortRange: (start, end) => shortDates.formatRange(start, end),
        getBarColor,
        getProgress: note => parsePeriod(dateValueForProgress(note)).percentComplete,
        getStatus: note => { const value = typeof colorField === 'string' ? note.metadata?.[colorField] : null; return typeof value === 'string' ? value : ''; },
        getPredecessors,
        handleAddPredecessor,
        handleBulkDelete,
        isSelected: selection.isSelected,
        predecessorCandidates: candidates,
        scaleMinWidth,
        scroll,
        scrollContainerId,
        searchTerm,
        selectAll: selection.selectAll,
        selectedIds: selection.selectedIds,
        selectingPredecessorFor,
        setSearchTerm,
        setSelectingPredecessorFor,
        setZoomLevel,
        sortedNotes,
        timeScale,
        titlePreview,
        toggleSelect: selection.toggleSelect,
        zoomLevel,
    };
}
