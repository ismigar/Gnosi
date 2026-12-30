import {useId, useState} from 'react';
import {useTranslation} from 'react-i18next';
import {KIND_OPTIONS, DATE_PRESETS, SIZE_PRESETS, SORT_OPTIONS} from './constants';
import {isoDaysAgo, type MediaFilters, type MediaSort} from './model';
import {Calendar, ChevronDown, Filter, Search, Tag, X, ArrowDown, ArrowUp, Eraser, HardDrive, BookmarkPlus, BookmarkCheck} from 'lucide-react';
interface MediaToolbarProps {
filters: MediaFilters; sort: MediaSort; onFiltersChange: (filters: MediaFilters) => void;
onSortChange: (sort: MediaSort) => void; onReset: () => void; hasActiveFilters: boolean;
activeViewId: string | null; onSaveAsView: () => void; onUpdateView: () => void;
}
export function MediaToolbar({
  filters,
  sort,
  onFiltersChange,
  onSortChange,
  onReset,
  hasActiveFilters,
  activeViewId,
  onSaveAsView,
  onUpdateView,
}: MediaToolbarProps) {
  const { t } = useTranslation();
  const [tagDraft, setTagDraft] = useState('');
  const [expanded, setExpanded] = useState(false);
  const filtersId = useId();
  const datePreset = filters.datePreset === 'all' && (filters.mtimeFrom || filters.mtimeTo) ? 'custom' : filters.datePreset;
  const hasFilters = filters.kinds.length > 0 || filters.tagsAny.length > 0 || !!filters.q.trim()
    || datePreset !== 'all' || filters.sizePreset !== 'all';

  // Multi-select OR: clicking adds/removes a type from the selection. No pill
  // active = show everything. Active pills are shown in blue, so the
  // multiple selection is visually obvious.
  const toggleKind = (key: string) => {
    const set = new Set(filters.kinds);
    if (set.has(key)) set.delete(key); else set.add(key);
    onFiltersChange({ ...filters, kinds: Array.from(set) });
  };

  const setDatePreset = (key: string) => {
    if (key === 'all') {
      onFiltersChange({ ...filters, datePreset: key, mtimeFrom: '', mtimeTo: '' });
    } else if (key === 'custom') {
      onFiltersChange({ ...filters, datePreset: key });
    } else {
      const preset = DATE_PRESETS.find(p => p.key === key);
      onFiltersChange({
        ...filters,
        datePreset: key,
        mtimeFrom: isoDaysAgo(preset?.days ?? 0),
        mtimeTo: '',
      });
    }
  };

  const setSizePreset = (key: string) => {
    onFiltersChange({ ...filters, sizePreset: key });
  };

  const addTag = () => {
    const t = tagDraft.trim().toLowerCase();
    if (!t) return;
    if (filters.tagsAny.includes(t)) { setTagDraft(''); return; }
    onFiltersChange({ ...filters, tagsAny: [...filters.tagsAny, t] });
    setTagDraft('');
  };

  const removeTag = (t: string) => {
    onFiltersChange({ ...filters, tagsAny: filters.tagsAny.filter(x => x !== t) });
  };

  const fieldClass = 'bg-[var(--bg-secondary)] border border-[var(--border-primary)] rounded-md px-2 py-1 text-xs';
  const chipClass = 'inline-flex max-w-full items-center gap-1 px-2 py-1 rounded-full bg-[var(--bg-secondary)] border border-[var(--border-primary)] text-[var(--gnosi-link)] font-medium';

  return (
    <div className="flex max-h-[45dvh] shrink-0 flex-wrap items-center gap-2 overflow-y-auto border-b border-[var(--border-primary)] bg-[var(--bg-primary)] px-3 py-2 text-xs sm:px-6">
      <button
        type="button"
        aria-expanded={expanded}
        aria-controls={filtersId}
        onClick={() => { setExpanded(open => !open); }}
        className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--border-primary)] px-2.5 py-1.5 font-semibold text-[var(--gnosi-link)] hover:bg-[var(--bg-secondary)]"
      >
        <Filter size={14} aria-hidden="true" />
        {t('view.tab_filters')}
        <ChevronDown size={14} className={expanded ? 'rotate-180' : ''} aria-hidden="true" />
      </button>

      {/* Sort */}
      <div className="flex items-center gap-1">
        <select
          value={sort.field}
          onChange={(e) => { onSortChange({ ...sort, field: e.target.value }); }}
          className={fieldClass}
          title={t('media.sort_field_title')}
          aria-label={t('media.sort_field_title')}
        >
          {SORT_OPTIONS.map(o => <option key={o.key} value={o.key}>{t(o.labelKey)}</option>)}
        </select>
        <button
          type="button"
          onClick={() => { onSortChange({ ...sort, dir: sort.dir === 'desc' ? 'asc' : 'desc' }); }}
          className="p-1 rounded-md bg-[var(--bg-secondary)] border border-[var(--border-primary)] hover:bg-[var(--bg-tertiary)]"
          title={sort.dir === 'desc' ? t('media.sort_desc') : t('media.sort_asc')}
        >
          {sort.dir === 'desc' ? <ArrowDown size={12} /> : <ArrowUp size={12} />}
        </button>
      </div>

      {/* Views + Reset */}
      {(hasActiveFilters || activeViewId) && (
        <div className="ml-auto flex flex-wrap items-center gap-2">
          {activeViewId ? (
            <button
              type="button"
              onClick={onUpdateView}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[var(--gnosi-link)] hover:bg-[var(--gnosi-primary)]/10 transition-all font-medium"
              title={t('media.update_view_title')}
            >
              <BookmarkCheck size={12} />
              <span>{t('media.update_view')}</span>
            </button>
          ) : hasActiveFilters ? (
            <button
              type="button"
              onClick={onSaveAsView}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[var(--gnosi-link)] hover:bg-[var(--gnosi-primary)]/10 transition-all font-medium"
              title={t('media.save_as_view_title')}
            >
              <BookmarkPlus size={12} />
              <span>{t('media.save_as_view')}</span>
            </button>
          ) : null}
          {(hasActiveFilters || activeViewId) && (
            <button
              type="button"
              onClick={() => { setTagDraft(''); onReset(); }}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-md text-[var(--text-secondary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-secondary)] transition-all"
              title={t('media.clear_filters_title')}
            >
              <Eraser size={12} />
              <span>{t('media.clear_filters')}</span>
            </button>
          )}
        </div>
      )}

      <div
        id={filtersId}
        role="group"
        aria-label={t('view.tab_filters')}
        className={expanded || hasFilters ? 'flex min-w-0 basis-full flex-wrap items-center gap-2' : 'hidden'}
      >
        {KIND_OPTIONS.map(({ key, labelKey, Icon }) => {
          const active = filters.kinds.includes(key);
          if (!expanded && !active) return null;
          return (
            <button
              key={key}
              type="button"
              aria-pressed={active}
              onClick={() => { toggleKind(key); }}
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full border transition-colors ${
                active
                  ? 'bg-[var(--gnosi-action-bg)] text-white border-[var(--gnosi-action-bg)]'
                  : 'bg-[var(--bg-secondary)] text-[var(--text-secondary)] border-[var(--border-primary)] hover:bg-[var(--bg-tertiary)]'
              }`}
            >
              <Icon size={12} aria-hidden="true" />
              <span className="font-medium">{t(labelKey)}</span>
            </button>
          );
        })}

        {filters.q.trim() && (
          <button type="button" className={chipClass} aria-label={`${t('common.erase')} ${filters.q}`} onClick={() => { onFiltersChange({ ...filters, q: '' }); }}>
            <Search size={12} /><span className="truncate">{filters.q}</span><X size={12} />
          </button>
        )}

        {(expanded || datePreset !== 'all') && (
          <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
            <Calendar size={14} />
            <select
              value={datePreset}
              onChange={(e) => { setDatePreset(e.target.value); }}
              aria-label={t('media.sort_mtime')}
              className={fieldClass}
            >
              {DATE_PRESETS.map(p => <option key={p.key} value={p.key}>{t(p.labelKey)}</option>)}
            </select>
          </label>
        )}
        {datePreset === 'custom' && (
          <>
            <input
              type="date"
              aria-label={t('activity.from')}
              value={filters.mtimeFrom}
              onChange={(e) => { onFiltersChange({ ...filters, mtimeFrom: e.target.value }); }}
              className={fieldClass}
            />
            <input
              type="date"
              aria-label={t('activity.to')}
              value={filters.mtimeTo}
              onChange={(e) => { onFiltersChange({ ...filters, mtimeTo: e.target.value }); }}
              className={fieldClass}
            />
          </>
        )}

        {filters.tagsAny.map(tag => (
          <button key={tag} type="button" className={chipClass} onClick={() => { removeTag(tag); }} aria-label={`${t('common.erase')} ${tag}`}>
            <Tag size={12} /><span className="truncate">{tag}</span><X size={12} />
          </button>
        ))}
        {expanded && (
          <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
            <Tag size={14} />
            <input
              type="text"
              placeholder={t('media.tag_placeholder')}
              aria-label={t('media.tag_placeholder')}
              value={tagDraft}
              onChange={(e) => { setTagDraft(e.target.value); }}
              onKeyDown={(e) => { if (e.key === 'Enter' && !e.nativeEvent.isComposing) { e.preventDefault(); addTag(); } }}
              className={`${fieldClass} w-28`}
            />
          </label>
        )}

        {(expanded || filters.sizePreset !== 'all') && (
          <label className="flex items-center gap-1.5 text-[var(--text-secondary)]">
            <HardDrive size={14} />
            <select
              value={filters.sizePreset}
              onChange={(e) => { setSizePreset(e.target.value); }}
              aria-label={t('media.sort_size')}
              className={fieldClass}
            >
              {SIZE_PRESETS.map(p => <option key={p.key} value={p.key}>{p.labelKey ? t(p.labelKey) : p.label}</option>)}
            </select>
          </label>
        )}
      </div>
    </div>
  );
}
