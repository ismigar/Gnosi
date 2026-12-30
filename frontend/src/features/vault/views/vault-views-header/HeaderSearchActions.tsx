import { useEffect, useRef, useState } from 'react';
import { Search, Settings, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { ViewSearchScopeSelect } from '../ViewSearchScope';
import type { ViewSearchScope } from '../../../../shared/records/hooks/useViewSearch';

interface HeaderSearchActionsProps {
    readonly onEditSchema?: ((section: string) => unknown) | null;
    readonly searchTerm: string;
    readonly searchScope?: ViewSearchScope;
    readonly setSearchScope?: (scope: ViewSearchScope) => void;
    readonly setSearchTerm: (value: string) => unknown;
}

export function HeaderSearchActions({
    onEditSchema,
    searchTerm,
    searchScope = 'view',
    setSearchScope,
    setSearchTerm,
}: HeaderSearchActionsProps) {
    const { t } = useTranslation();
    const [showSearch, setShowSearch] = useState(false);
    const searchRef = useRef<HTMLInputElement>(null);

    useEffect(() => {
        if (showSearch) searchRef.current?.focus();
    }, [showSearch]);

    return (
        <>
            <div className="flex min-w-0 max-w-full items-center gap-1" onBlur={event => {
                if (!searchRef.current?.value && !event.currentTarget.contains(event.relatedTarget)) setShowSearch(false);
            }}>
                {showSearch || searchTerm ? (
                    <>
                    <div className="flex min-w-0 items-center gap-1 bg-[var(--bg-primary)] border border-[var(--border-primary)] focus-within:border-[var(--focus-outline-color)] rounded-md pl-2">
                        <Search size={14} className="shrink-0 text-[var(--text-secondary)]" />
                        <input
                            ref={searchRef}
                            type="text"
                            value={searchTerm}
                            onChange={(event) => {
                                setSearchTerm(event.target.value);
                            }}
                            placeholder={t('views_header.search_placeholder')}
                            aria-label={t('views_header.search_title')}
                            className="min-w-0 text-base md:text-[13px] outline-none w-32 md:w-48 text-[var(--text-primary)] placeholder:text-[var(--text-secondary)] bg-transparent"
                        />
                        <button
                            onClick={() => {
                                setSearchTerm('');
                                setShowSearch(false);
                            }}
                            aria-label={t('common.close')}
                            className="vault-view-action shrink-0"
                        >
                            <X size={14} />
                        </button>
                    </div>
                    {setSearchScope && <ViewSearchScopeSelect scope={searchScope} onScopeChange={setSearchScope} />}
                    </>
                ) : (
                    <button
                        onClick={() => {
                            setShowSearch(true);
                        }}
                        className="vault-view-action"
                        title={t('views_header.search_title')}
                    >
                        <Search size={18} />
                    </button>
                )}
            </div>
            <button
                onClick={() => {
                    onEditSchema?.('schema');
                }}
                aria-label={t('views_header.fields')}
                title={t('views_header.fields')}
                className="btn-gnosi !text-xs !py-1.5 !px-3 min-h-[var(--control-height-touch)] min-w-[var(--control-height-touch)] md:min-h-[var(--control-height-sm)]"
            >
                <Settings size={14} />
                <span className="hidden md:inline">{t('views_header.fields')}</span>
            </button>
        </>
    );
}
