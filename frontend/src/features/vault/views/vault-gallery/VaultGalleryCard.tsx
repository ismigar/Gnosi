import { RecordSubitemAction } from '../../../../shared/record-views/RecordSubitemAction';
import type { KeyboardEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { LocaleFormatSettings } from '../../../../shared/i18n/useLocaleSettings';
import { getImageSrc, toAssetPreviewUrl, withActiveVault } from '../../../../shared/resources/fileResource';
import { GalleryContentPreview, GalleryOpenButton } from '../GalleryCardPreview';
import { IconRenderer } from '../../../../shared/ui/previews/IconRenderer';
import type { TitlePreviewTriggerProps } from '../../../../shared/editor/useTitlePreview';
import {
    galleryCardHeightClass,
    galleryCoverHeightClass,
    galleryMetadataValue,
    type GalleryCardSize,
    type GalleryNote,
    type GalleryPreviewMode,
    type GallerySchema,
} from './vaultGalleryModel';
import { VaultGalleryPropertyValue } from './VaultGalleryPropertyValue';


interface VaultGalleryCardProps {
    readonly allNotes: readonly GalleryNote[];
    readonly cardSize: GalleryCardSize;
    readonly coverField: unknown;
    readonly coverFitClass: string;
    readonly dynamicColumns: readonly (readonly [string, string])[];
    readonly flatIndex: number;
    readonly idToTitle: Readonly<Record<string, string>>;
    readonly isSelected: boolean;
    readonly localeSettings: LocaleFormatSettings;
    readonly note: GalleryNote;
    readonly onDeletePage?: (pageId: string, title?: GalleryNote['title']) => void;
    readonly onKeyDown: (
        event: KeyboardEvent<HTMLDivElement>,
        flatIndex: number,
        noteId: string,
    ) => void;
    readonly onNoteSelect?: (noteId: string) => void;
    readonly onOpenParallel?: (noteId: string) => void;
    readonly onUpdateNote?: (
        pageId: string,
        patch: { readonly metadata: Record<string, string[]> },
    ) => unknown;
    readonly previewMode: GalleryPreviewMode;
    readonly registerCard: (element: HTMLDivElement | null) => void;
    readonly schema: GallerySchema;
    readonly selectedCount: number;
    readonly titlePreviewProps: TitlePreviewTriggerProps;
    readonly toggleSelect: (
        noteId: string,
        eventOrShift?: boolean | { readonly shiftKey?: boolean },
    ) => void;
}


function resolveCoverUrl(note: GalleryNote, coverField: unknown): string {
    if (coverField) {
        return toAssetPreviewUrl(getImageSrc(galleryMetadataValue(note, coverField))) || '';
    }
    const cover = note.metadata?.cover;
    if (typeof cover !== 'string' || !cover) return '';
    return cover.startsWith('Assets/')
        ? withActiveVault(`/api/vault/assets/${cover.slice(7)}`)
        : withActiveVault(cover);
}


export function VaultGalleryCard({
    allNotes,
    cardSize,
    coverField,
    coverFitClass,
    dynamicColumns,
    flatIndex,
    idToTitle,
    isSelected,
    localeSettings,
    note,
    onDeletePage,
    onKeyDown,
    onNoteSelect,
    onOpenParallel,
    onUpdateNote,
    previewMode,
    registerCard,
    schema,
    selectedCount,
    titlePreviewProps,
    toggleSelect,
}: VaultGalleryCardProps) {
    const { t } = useTranslation();
    const coverUrl = resolveCoverUrl(note, coverField);
    const showCover = previewMode === 'cover' && Boolean(coverUrl);
    const missingCover = previewMode === 'cover' && !coverUrl;
    const showContent = previewMode === 'content';
    const showProperties = previewMode === 'cover' || previewMode === 'properties';
    const embeddedPreview = showContent || showProperties;
    const fullWidth = cardSize === 'full';
    const title = note.title == null || typeof note.title === 'boolean' ? undefined : String(note.title);
    const icon = typeof note.metadata?.icon === 'string' ? note.metadata.icon : undefined;
    const actions = (
        <GalleryOpenButton
            inline={!showCover}
            pageId={note.id}
            onOpen={onNoteSelect}
            onOpenParallel={onOpenParallel}
            onDelete={onDeletePage ? () => { onDeletePage(note.id, note.title); } : undefined}
        />
    );
    const selection = (
        <label
            className={`${showCover ? 'absolute left-2 top-2 z-20' : 'inline-flex shrink-0 items-center'} cursor-pointer ${isSelected || selectedCount > 0 ? 'opacity-100' : 'opacity-0 group-hover:opacity-100 focus-within:opacity-100 max-[769px]:opacity-100'}`}
            onClick={(event) => {
                event.stopPropagation();
            }}
        >
            <input
                aria-label={t('feed.select_record', { title: title || t('common.untitled', 'Untitled') })}
                checked={isSelected}
                className="h-4 w-4 cursor-pointer rounded border-[var(--border-primary)] bg-[var(--bg-secondary)]/90 text-[var(--gnosi-primary)] shadow-sm"
                onChange={() => {
                    toggleSelect(note.id, false);
                }}
                type="checkbox"
            />
        </label>
    );
    return (
        <div
            data-pane-focus-return={note.id}
            style={showProperties && !fullWidth && !missingCover ? { minHeight: showCover ? (cardSize === 'small' ? '13rem' : cardSize === 'large' ? '21rem' : '17rem') : '9rem' } : undefined}
            className={`group relative flex flex-col ${fullWidth ? 'overflow-clip' : 'overflow-hidden'} rounded-xl border bg-[var(--bg-primary)] outline-none transition-colors focus:border-[var(--gnosi-primary)] focus:ring-2 focus:ring-[var(--gnosi-primary)] ${embeddedPreview && !missingCover ? galleryCardHeightClass(cardSize) : 'h-auto self-start w-full'} ${isSelected ? 'border-[var(--gnosi-primary)] ring-2 ring-[var(--gnosi-primary)]/20' : 'border-[var(--border-primary)] hover:border-[var(--gnosi-primary)]/50'}`}
            onClick={() => {
                if (selectedCount > 0) toggleSelect(note.id);
            }}
            onKeyDown={(event) => {
                onKeyDown(event, flatIndex, note.id);
            }}
            ref={registerCard}
            tabIndex={-1}
        >
            {showCover ? <>{selection}{actions}</> : null}
            {showCover ? <div className={`${galleryCoverHeightClass(cardSize)} relative shrink-0 border-b border-[var(--border-primary)] bg-[var(--bg-secondary)]`}>
                <div
                    className={`absolute inset-0 bg-center bg-no-repeat ${coverFitClass}`}
                    style={{ backgroundImage: `url("${coverUrl}")` }}
                />
                <div className="absolute -bottom-5 left-4 z-10 flex h-10 w-10 items-center justify-center overflow-hidden rounded-lg border border-[var(--border-primary)] bg-[var(--bg-secondary)] shadow-sm transition-transform group-hover:scale-110">
                    <IconRenderer icon={icon} size={24} />
                </div>
            </div> : null}
            <div className={`@container flex min-w-0 flex-col ${fullWidth ? 'overflow-x-clip' : 'min-h-0 flex-1 overflow-x-hidden'} ${showCover ? 'p-4 pt-6' : 'px-2 py-3'}`} style={showProperties && !fullWidth && !missingCover ? { minHeight: '9rem' } : undefined}>
                <div className={showCover ? 'mb-2' : 'grid min-h-10 shrink-0 grid-cols-[auto_minmax(0,1fr)_auto] items-center gap-x-2 @max-[180px]:grid-cols-[auto_1fr] @max-[180px]:gap-x-0 @max-[180px]:gap-y-1'}>
                    {!showCover && selection}
                    <h3
                        className={`flex min-w-0 items-center gap-2 text-sm font-semibold text-[var(--text-primary)] transition-colors group-hover:text-[var(--gnosi-primary)] ${showCover ? '' : '@max-[180px]:order-last @max-[180px]:col-span-full'}`}
                        title={title}
                    >
                        {!showCover && icon ? <span className="inline-flex h-5 w-5 shrink-0 items-center justify-center">
                            <IconRenderer icon={icon} size={18} />
                        </span> : null}
                        <span className={`min-w-0 flex-1 whitespace-normal [overflow-wrap:anywhere] ${fullWidth ? '' : 'line-clamp-2'}`} {...titlePreviewProps}>
                            {note.title || t('common.untitled', { defaultValue: 'Untitled' })}
                        </span>
                        <RecordSubitemAction recordId={note.id} />
                    </h3>
                    {!showCover && actions}
                </div>
                {showContent ? <div className={`relative min-w-0 ${fullWidth ? 'overflow-x-clip' : 'min-h-0 flex-1 overflow-x-hidden'}`}>
                    <GalleryContentPreview
                        scrollMode={fullWidth ? 'page' : 'card'}
                        idToTitle={{ ...idToTitle }}
                        note={note}
                        onNoteSelect={(pageId) => {
                            if (pageId) onNoteSelect?.(pageId);
                        }}
                        onOpenParallel={onOpenParallel}
                    />
                </div> : null}
                {showProperties ? <div
                    className={`flex min-w-0 cursor-auto flex-col gap-1.5 pr-1 ${missingCover && !fullWidth ? 'max-h-48' : ''} ${fullWidth ? 'overflow-x-clip' : 'custom-scrollbar flex-1 overflow-y-auto overflow-x-hidden overscroll-contain'}`}
                    onClick={(event) => {
                        event.stopPropagation();
                    }}
                >
                    {dynamicColumns.map(([field, type]) => {
                        const value = galleryMetadataValue(note, field);
                        if (value === undefined || value === null || value === '') return null;
                        const metadataKey = Object.keys(note.metadata ?? {}).find((key) => (
                            note.metadata?.[key] === value
                        )) ?? field;
                        return <div
                            key={field}
                            className="flex min-h-[18px] items-center gap-2 overflow-hidden text-[var(--text-secondary)]"
                        >
                            <span className="w-16 shrink-0 truncate text-xs font-medium text-[var(--text-secondary)]">
                                {field}
                            </span>
                            <div className="min-w-0 flex-1">
                                <VaultGalleryPropertyValue
                                    allNotes={allNotes}
                                    field={field}
                                    idToTitle={idToTitle}
                                    localeSettings={localeSettings}
                                    metadataKey={metadataKey}
                                    note={note}
                                    onNoteSelect={onNoteSelect}
                                    onUpdateNote={onUpdateNote}
                                    schema={schema}
                                    type={type}
                                    value={value}
                                />
                            </div>
                        </div>;
                    })}
                </div> : null}
            </div>
        </div>
    );
}
