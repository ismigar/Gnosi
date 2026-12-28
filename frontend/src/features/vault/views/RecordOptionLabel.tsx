import type { ReactNode } from 'react';
import { normalizeOptions, optionChipStyle } from '../../../shared/records/model/optionCatalogUtils';

/** A catalog color describes the option. Its name must stay readable in every theme. */
export function RecordOptionLabel({ children, color, options }: {
    readonly children: ReactNode;
    readonly color?: string;
    readonly options?: unknown;
}) {
    const tone = color ?? normalizeOptions(options).find(option => option.name === children)?.color;
    return <span className="inline-flex min-w-0 max-w-full items-center gap-2 text-[13px] font-medium text-[var(--text-primary)]">
        <span aria-hidden="true" className="size-2 shrink-0 rounded-full bg-[var(--text-tertiary)]"
            style={{ backgroundColor: optionChipStyle(tone)?.color }} />
        <span className="truncate" title={typeof children === 'string' ? children : undefined}>{children}</span>
    </span>;
}
