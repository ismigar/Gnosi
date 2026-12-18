import type { TFunction } from 'i18next';
import {
    BrainCircuit,
    ArrowLeftRight,
    Code2,
    Files,
    History,
    House,
    Languages,
    Lock,
    MessageSquare,
    Share2,
    Sparkles,
    Star,
    Trash2,
    Unlock,
    type LucideIcon,
} from 'lucide-react';


export interface PageActionsConfig {
    readonly recordActions?: readonly PageActionItem[];
    readonly canEditWithAI?: boolean;
    readonly onEditWithAI?: () => void;
    readonly canComposeNote?: boolean;
    readonly onComposeNote?: () => void;
    readonly canToggleFreeWidth?: boolean;
    readonly isFreeWidth?: boolean;
    readonly onToggleFreeWidth?: () => void;
    readonly canSetHome?: boolean;
    readonly isHome?: boolean;
    readonly onToggleHome?: () => void;
    readonly canGoHome?: boolean;
    readonly onGoHome?: () => void;
    readonly canDeleteCurrentPage?: boolean;
    readonly canFavorite?: boolean;
    readonly canOpenComments?: boolean;
    readonly canOpenHistory?: boolean;
    readonly canOpenShare?: boolean;
    readonly canProcessResource?: boolean;
    readonly canSuggestConnections?: boolean;
    readonly canToggleCodeView?: boolean;
    readonly canToggleEditLock?: boolean;
    readonly canTranslatePage?: boolean;
    readonly isCodeView?: boolean;
    readonly isEditLocked?: boolean;
    readonly isFavorite?: boolean;
    readonly onDeleteCurrentPage?: () => void;
    readonly onOpenComments?: () => void;
    readonly onOpenHistory?: () => void;
    readonly onOpenShare?: () => void;
    readonly onProcessResource?: () => void;
    readonly onSuggestConnections?: () => void;
    readonly onToggleCodeView?: () => void;
    readonly onToggleEditLock?: () => void;
    readonly onToggleFavorite?: () => void;
    readonly onTranslatePage?: () => void;
    readonly processResourceLabel?: string;
    readonly translateLabel?: string;
}


export interface PageActionItem {
    readonly disabled?: boolean;
    readonly disabledReason?: string;
    readonly toggle?: boolean;
    readonly overflowOnly?: boolean;
    readonly Icon: LucideIcon;
    readonly active?: boolean;
    readonly activeClassName?: string;
    readonly danger?: boolean;
    readonly fillWhenActive?: boolean;
    readonly key: string;
    readonly label: string;
    readonly onClick?: () => void;
}


interface PartitionPageActionsOptions {
    readonly compactHeader: boolean;
    readonly compactOverflowItems: readonly PageActionItem[];
    readonly containerWidth?: number;
    readonly isCompact: boolean;
    readonly items: readonly PageActionItem[];
}


export interface PartitionedPageActions {
    readonly inline: readonly PageActionItem[];
    readonly overflow: readonly PageActionItem[];
}


export function inlinePageActionBudget(width?: number): number {
    if (!width || width >= 1024) return Number.POSITIVE_INFINITY;
    if (width >= 820) return 6;
    if (width >= 640) return 4;
    if (width >= 480) return 3;
    return 1;
}


export function buildPageActionItems(
    pageActions: PageActionsConfig | null | undefined,
    t: TFunction,
): PageActionItem[] {
    if (!pageActions) return [];
    const items: Array<PageActionItem | false | undefined> = [
        pageActions.canEditWithAI && {
            Icon: Sparkles, overflowOnly: true, key: 'edit-with-ai',
            label: t('editor.ai_edit_page', 'Edit with AI…'), onClick: pageActions.onEditWithAI,
        },
        pageActions.canComposeNote && {
            Icon: Files,
            overflowOnly: true,
            key: 'compose-note',
            label: t('composer.title', 'Compose notes'),
            onClick: pageActions.onComposeNote,
        },
        pageActions.canToggleFreeWidth && {
            Icon: ArrowLeftRight,
            active: pageActions.isFreeWidth,
            toggle: true,
            overflowOnly: true,
            key: 'free-width',
            label: t('shell.free_width', 'Free width'),
            onClick: pageActions.onToggleFreeWidth,
        },
        pageActions.canGoHome && {
            Icon: House,
            key: 'go-home',
            label: t('shell.go_home', 'Go to vault home'),
            onClick: pageActions.onGoHome,
        },
        pageActions.canSetHome && {
            Icon: House,
            active: pageActions.isHome,
            key: 'set-home',
            label: pageActions.isHome
                ? t('shell.remove_home', 'Remove as vault home')
                : t('shell.set_home', 'Set as vault home'),
            onClick: pageActions.onToggleHome,
        },
        pageActions.canFavorite && {
            Icon: Star,
            active: pageActions.isFavorite,
            activeClassName: 'text-amber-500 hover:bg-amber-500/10',
            fillWhenActive: true,
            key: 'favorite',
            label: pageActions.isFavorite
                ? t('shell.remove_bookmark', 'Remove from bookmarks')
                : t('shell.add_bookmark', 'Add to bookmarks'),
            onClick: pageActions.onToggleFavorite,
        },
        pageActions.canToggleEditLock && {
            Icon: pageActions.isEditLocked ? Lock : Unlock,
            active: pageActions.isEditLocked,
            key: 'lock',
            label: pageActions.isEditLocked
                ? t('shell.unlock_edit', 'Unlock to edit')
                : t('shell.lock_edit', 'Lock editing (read-only)'),
            onClick: pageActions.onToggleEditLock,
        },
        pageActions.canToggleCodeView && {
            Icon: Code2,
            active: pageActions.isCodeView,
            key: 'code',
            label: pageActions.isCodeView
                ? t('shell.switch_normal_view')
                : t('shell.switch_code_view'),
            onClick: pageActions.onToggleCodeView,
        },
        pageActions.canOpenHistory && {
            Icon: History,
            key: 'history',
            label: t('shell.view_history'),
            onClick: pageActions.onOpenHistory,
        },
        pageActions.canOpenComments && {
            Icon: MessageSquare,
            key: 'comments',
            label: t('shell.view_comments', 'Comments'),
            onClick: pageActions.onOpenComments,
        },
        pageActions.canOpenShare && {
            Icon: Share2,
            key: 'share',
            label: t('shell.share_page', 'Share by link…'),
            onClick: pageActions.onOpenShare,
        },
        pageActions.canTranslatePage && {
            Icon: Languages,
            key: 'translate',
            label: pageActions.translateLabel || t('shell.translate_page', 'Translate page'),
            onClick: pageActions.onTranslatePage,
        },
        pageActions.canProcessResource && {
            Icon: BrainCircuit,
            key: 'process-resource',
            label: pageActions.processResourceLabel
                || t('table.process_resource_menu', 'Resource processing…'),
            onClick: pageActions.onProcessResource,
        },
        pageActions.canSuggestConnections && {
            Icon: BrainCircuit,
            overflowOnly: true,
            key: 'suggest-connections',
            label: t('settings.plugins.llm_wiki_semantic_run', 'Propose connections with AI'),
            onClick: pageActions.onSuggestConnections,
        },
        ...(pageActions.recordActions || []),
        pageActions.canDeleteCurrentPage && {
            Icon: Trash2,
            danger: true,
            key: 'delete',
            label: t('shell.delete_current_page'),
            onClick: pageActions.onDeleteCurrentPage,
        },
    ];
    return items.filter((item): item is PageActionItem => Boolean(item));
}


export function partitionPageActions({
    compactHeader,
    compactOverflowItems,
    containerWidth,
    isCompact,
    items,
}: PartitionPageActionsOptions): PartitionedPageActions {
    if (compactHeader) return { inline: [], overflow: [...compactOverflowItems, ...items] };
    if (isCompact) {
        const favorite = items.find((item) => item.key === 'favorite');
        return {
            inline: favorite ? [favorite] : [],
            overflow: [
                ...compactOverflowItems,
                ...items.filter((item) => item.key !== 'favorite'),
            ],
        };
    }

    const primaryKeys = ['go-home', 'favorite', 'comments'];
    const preferred = [
        ...primaryKeys
            .map((key) => items.find((item) => item.key === key))
            .filter((item): item is PageActionItem => Boolean(item)),
        ...items.filter((item) => item.active && !item.overflowOnly && !primaryKeys.includes(item.key)),
    ];
    const budget = inlinePageActionBudget(containerWidth);
    const inlineLimit = Math.min(
        3,
        budget === Number.POSITIVE_INFINITY ? 3 : Math.max(1, budget - 1),
    );
    const inline = preferred.slice(0, inlineLimit);
    const inlineKeys = new Set(inline.map((item) => item.key));
    return { inline, overflow: items.filter((item) => !inlineKeys.has(item.key)) };
}


export function pageActionButtonClass(item: PageActionItem): string {
    const color = item.danger
        ? 'text-[var(--text-secondary)] hover:text-[var(--status-error)] hover:bg-[var(--status-error)]/10'
        : item.active
            ? item.activeClassName
                || 'text-[var(--gnosi-primary)] bg-[var(--gnosi-primary)]/10 hover:bg-[var(--gnosi-primary)]/15'
            : 'text-[var(--text-tertiary)] hover:text-[var(--text-primary)] hover:bg-[var(--bg-secondary)]';
    return `p-1.5 rounded-md transition-colors ${color}`;
}


export function pageActionIconFill(item: PageActionItem): 'currentColor' | 'none' {
    return item.fillWhenActive && item.active ? 'currentColor' : 'none';
}
