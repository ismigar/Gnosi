import { formatLocalDate } from './calendarPageModel';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { DigitalBrainCalendar } from '../components/DigitalBrainCalendar';
import { CalendarSidebarLeft } from '../components/CalendarSidebarLeft';
import { CalendarSidebarRight } from '../components/CalendarSidebarRight';
import type { CalendarPageController } from './useCalendarPage';

export function CalendarPageWorkspace({ controller }: {controller: CalendarPageController}) {
 const { t, isCompact, showLeftSidebar, showRightSidebar, setShowLeftSidebar, setShowRightSidebar, calendarRef, calendarConfigs, selectedCalendars, toggleCalendar, renameCalendar, updateColor, setDefaultCalendar, integrations, undatedNotes, handleEventClick, loading, refreshing, localSourcesError, externalEventsLoading, externalSourcesUpdating, externalEventsError, pages, externalEvents, searchQuery, handleContextMenu, fetchPages, fetchExternalEvents, setCurrentTitle, setDateRange, handleCreateEventAtDate, colorMap, setSearchQuery, eventPanel, closePanel, handleEventSaved, handleRsvp, setIsGlobalSearchOpen, defaultCalendarId, activeView } = controller;
 return <>            <div className="calendar-workspace">
                {isCompact && (showLeftSidebar || showRightSidebar) && (
                    <button
                        type="button"
                        className="calendar-workspace__backdrop"
                        onClick={() => {
                            setShowLeftSidebar(false);
                            setShowRightSidebar(false);
                        }}
                        aria-label={t('common.close', 'Close')}
                    />
                )}
                {/* Barra Esquerra Col·lapsable */}
                <div className={`calendar-workspace__sidebar calendar-workspace__sidebar--left ${showLeftSidebar ? 'is-open' : ''}`}
                     inert={!showLeftSidebar}>
                    <div className="calendar-workspace__sidebar-content calendar-workspace__sidebar-content--left">
<CalendarSidebarLeft
                            calendarRef={calendarRef}
                            availableCalendars={[...new Set(calendarConfigs.map(c => c.source))]}
                            selectedCalendars={selectedCalendars}
                            onToggleCalendar={toggleCalendar}
                            onRenameCalendar={(...args) => { void renameCalendar(...args); }}
                            onUpdateColor={(...args) => { void updateColor(...args); }}
                            onToggleSidebar={() => { setShowLeftSidebar(false); }}
                            onSetDefaultCalendar={(source) => { void setDefaultCalendar(source); }}
                            defaultCalendar={integrations.default_calendar}
                            calendarConfigs={calendarConfigs}
                            undatedNotes={undatedNotes}
                            onNoteClick={(id) => { void handleEventClick(id); }}
                        />
                    </div>
                </div>

                <div className="calendar-workspace__canvas" aria-busy={loading || refreshing || externalSourcesUpdating}>
                        <div className="h-full relative">
                            {/* Mount once so the visible range can start external reads
                                while local notes and settings are still loading. */}
                            <div className="h-full" style={loading ? { visibility: 'hidden' } : undefined} aria-hidden={loading || undefined} inert={loading}>
                            <DigitalBrainCalendar
                                allNotes={[...pages, ...externalEvents]}
                                initialView={activeView}
                                initialDate={controller.initialDate}
                                searchQuery={searchQuery}
                                selectedCalendars={selectedCalendars}

                                onEventEdit={(...args) => { void handleEventClick(...args); }}
                                onEventView={(id) => { void handleEventClick(id); }}
                                onContextMenu={handleContextMenu}
                                onRefresh={() => { void fetchPages(); }}
                                calendarRef={calendarRef}
                                onTitleChange={setCurrentTitle}
                                onDatesSet={(range) => {
                                  const date = calendarRef.current?.getApi().getDate();
                                  if (date) controller.setAnchor(formatLocalDate(date));
                                  setDateRange(prev =>
                                    prev?.start === range.start && prev.end === range.end ? prev : range
                                ); }}
                                onDateClick={(date) => {
                                    handleCreateEventAtDate(date);
                                }}
                                calendarConfigs={calendarConfigs}
                                colorMap={colorMap}
                            />
                            </div>
                            {loading ? (
                                <div className="absolute inset-0 flex items-center justify-center text-[var(--text-secondary)]" role="status" aria-live="polite">
                                    <LoadingIndicator announce={false}>{t('calendar.loading_events')}</LoadingIndicator>
                                </div>
                            ) : (externalEventsLoading || refreshing || externalSourcesUpdating) && (
                                <div className="absolute top-3 right-3 z-10 rounded-lg border border-[var(--border-primary)] bg-[var(--bg-primary)]/95 px-3 py-2 text-xs text-[var(--text-secondary)] shadow-sm" role="status" aria-live="polite">
                                    <LoadingIndicator announce={false}>{t('calendar.loading_events')}</LoadingIndicator>
                                </div>
                            )}
                            {!loading && (externalEventsError || localSourcesError) && (
                                <div className="absolute top-3 right-3 z-10 flex items-center gap-2 rounded-lg border border-[var(--danger-border)] bg-[var(--bg-primary)]/95 px-3 py-2 text-xs text-[var(--text-secondary)] shadow-sm" role="alert">
                                    <span>{t(localSourcesError ? 'calendar.error_loading_pages' : 'calendar.error_loading_event')}</span>
                                    <button type="button" className="font-semibold text-[var(--gnosi-primary)]" onClick={() => { if (localSourcesError) void fetchPages(); if (externalEventsError) void fetchExternalEvents(); }}>
                                        {t('common.retry')}
                                    </button>
                                </div>
                            )}
                        </div>
                </div>

                {/* Barra Dreta Col·lapsable */}
                <div className={`calendar-workspace__sidebar calendar-workspace__sidebar--right ${showRightSidebar ? 'is-open' : ''}`}>
                    <div className="calendar-workspace__sidebar-content calendar-workspace__sidebar-content--right">
                        <CalendarSidebarRight
                            searchQuery={searchQuery}
                            onSearchChange={setSearchQuery}
                            eventPanel={eventPanel}
                            onClosePanel={closePanel}
                            onSaved={handleEventSaved}
                            onRsvp={(status) => { void handleRsvp(status); }}
                            calendars={calendarConfigs}
                            onToggleSidebar={() => { setShowRightSidebar(false); }}
                            onOpenSearch={() => { setIsGlobalSearchOpen(true); }}
                            allNotes={pages}
                            onEventEdit={(...args) => { void handleEventClick(...args); }}
                            userEmail={integrations.calendars?.[0]?.email || ''}
                            defaultCalendarId={defaultCalendarId}
                            defaultReminders={integrations.default_reminders}
                        />
                    </div>
                </div>
            </div>

</>;
}
