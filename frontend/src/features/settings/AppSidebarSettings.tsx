import { useMemo, useState } from 'react';
import { closestCenter, DndContext, KeyboardSensor, PointerSensor, pointerWithin, useSensor, useSensors, type CollisionDetection } from '@dnd-kit/core';
import { SortableContext, sortableKeyboardCoordinates, useSortable, verticalListSortingStrategy } from '@dnd-kit/sortable';
import { CSS } from '@dnd-kit/utilities';
import { GripVertical, PanelLeft, Pin, PinOff, Search } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { useTranslation } from 'react-i18next';

export interface AppSidebarItem {
    readonly icon: LucideIcon;
    readonly labelKey: string;
    readonly to: string;
}

export interface AppSidebarSettingsProps {
    readonly items: readonly AppSidebarItem[];
    readonly onMovePinned: (route: string, target: string) => void;
    readonly onTogglePinned: (route: string) => void;
    readonly pinnedRoutes: readonly string[];
}

const detectCollision: CollisionDetection = (args) => (
    args.pointerCoordinates ? pointerWithin(args) : closestCenter(args)
);

function ApplicationRow({ item, pinned, sortable, onTogglePinned }: {
    readonly item: AppSidebarItem;
    readonly pinned: boolean;
    readonly sortable: boolean;
    readonly onTogglePinned: AppSidebarSettingsProps['onTogglePinned'];
}) {
    const { t } = useTranslation();
    const { to, icon: Icon, labelKey } = item;
    const label = t(labelKey);
    const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
        useSortable({ id: to, disabled: !sortable });

    return (
        <div ref={setNodeRef} className="app-menu-settings__row" data-dragging={isDragging || undefined}
            style={{ transform: CSS.Translate.toString(transform), transition }}>
            <span className="app-menu-settings__identity">
                <span className="app-menu-settings__icon"><Icon size={18} strokeWidth={1.6} /></span>
                <span>{label}</span>
            </span>
            <span className="app-menu-settings__status">
                {pinned ? t('settings.menu.pinned', 'Pinned') : t('settings.menu.quick_access_only', 'Quick access')}
            </span>
            <span className="app-menu-settings__actions">
                {sortable && (
                    <button type="button" ref={setActivatorNodeRef} className="app-menu-settings__grip"
                        {...attributes} {...listeners}
                        aria-label={t('sidebar.reorder_application', 'Reorder {{application}}', { application: label })}
                        title={t('views_header.drag_to_reorder', 'Drag to reorder')}>
                        <GripVertical size={18} aria-hidden="true" />
                    </button>
                )}
                <button type="button" onClick={() => { onTogglePinned(to); }} aria-pressed={pinned} aria-label={pinned ? t('sidebar.unpin_application', 'Unpin {{application}}', { application: label }) : t('sidebar.pin_application', 'Pin {{application}}', { application: label })}>
                    {pinned ? <PinOff size={17} /> : <Pin size={17} />}
                </button>
            </span>
        </div>
    );
}

export function AppSidebarSettings({ items, pinnedRoutes, onTogglePinned, onMovePinned }: AppSidebarSettingsProps) {
    const { t } = useTranslation();
    const [query, setQuery] = useState('');
    const normalizedQuery = query.trim().toLocaleLowerCase();
    const filteredItems = useMemo(() => items.filter((item) => (
        !normalizedQuery || t(item.labelKey).toLocaleLowerCase().includes(normalizedQuery)
    )), [items, normalizedQuery, t]);
    const visibleByRoute = new Map(filteredItems.map((item) => [item.to, item]));
    const pinnedItems = pinnedRoutes.flatMap((route) => {
        const item = visibleByRoute.get(route);
        return item && route !== '/websites' ? [item] : [];
    });
    const remainingItems = filteredItems.filter(({ to }) => to === '/websites' || !pinnedRoutes.includes(to));
    const sortableRoutes = pinnedItems.map(({ to }) => to);
    const sensors = useSensors(
        useSensor(PointerSensor, { activationConstraint: { distance: 5 } }),
        useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
    );

    return (
        <section className="app-menu-settings" aria-labelledby="app-menu-settings-title">
            <header className="app-menu-settings__header">
                <span className="settings-section-icon-wrap" aria-hidden="true">
                    <PanelLeft size={20} strokeWidth={2} />
                </span>
                <div>
                    <h2 id="app-menu-settings-title">{t('settings.menu.title', 'Application menu')}</h2>
                    <p>{t('settings.menu.description', 'Choose which applications stay pinned and drag their handles to reorder them. Unpinned applications remain available from Quick access.')}</p>
                </div>
            </header>

            <label className="app-menu-settings__search">
                <Search size={17} aria-hidden="true" />
                <span className="sr-only">{t('sidebar.search_applications', 'Search applications')}</span>
                <input value={query} onChange={(event) => { setQuery(event.target.value); }}
                    placeholder={t('sidebar.search_applications', 'Search applications')} />
            </label>

            <div className="app-menu-settings__list">
                <DndContext sensors={sensors} collisionDetection={detectCollision}
                    accessibility={{ screenReaderInstructions: { draggable: t('sidebar.reorder_keyboard_help') }, announcements: {
                        onDragStart: () => t('sidebar.reorder_started'),
                        onDragOver: ({ over }) => over
                            ? t('home_canvas.drag_position', { position: pinnedRoutes.indexOf(String(over.id)) + 1 }) : undefined,
                        onDragEnd: ({ active, over }) => over && active.id !== over.id ? t('sidebar.reorder_completed') : undefined,
                        onDragCancel: () => t('common.cancel'),
                    } }}
                    onDragEnd={({ active, over }) => {
                        if (over && active.id !== over.id && sortableRoutes.includes(String(active.id)) && sortableRoutes.includes(String(over.id))) {
                            onMovePinned(String(active.id), String(over.id));
                        }
                    }}>
                    <SortableContext items={sortableRoutes} strategy={verticalListSortingStrategy}>
                        {pinnedItems.map((item) => (
                            <ApplicationRow key={item.to} item={item} pinned sortable={sortableRoutes.length > 1}
                                onTogglePinned={onTogglePinned} />
                        ))}
                    </SortableContext>
                </DndContext>
                {remainingItems.map((item) => (
                    <ApplicationRow key={item.to} item={item} pinned={pinnedRoutes.includes(item.to)}
                        sortable={false} onTogglePinned={onTogglePinned} />
                ))}
                {filteredItems.length === 0 && (
                    <p className="app-menu-settings__empty">{t('sidebar.no_matching_applications', 'No matching applications.')}</p>
                )}
            </div>
        </section>
    );
}

export default AppSidebarSettings;
