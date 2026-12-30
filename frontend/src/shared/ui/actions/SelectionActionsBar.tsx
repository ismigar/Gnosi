import { X } from 'lucide-react';
import type { ComponentPropsWithoutRef, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import { usePaneVisibility } from '../PaneVisibility';

const actionStyles = {
  neutral: 'border-[var(--border-primary)] bg-[var(--bg-secondary)] hover:bg-[var(--bg-hover)]',
  primary: 'btn-gnosi-primary',
  danger: 'btn-gnosi-danger',
  quiet: 'hover:bg-[var(--bg-hover)]',
};

interface SelectionActionButtonProps extends ComponentPropsWithoutRef<'button'> {
  readonly variant?: keyof typeof actionStyles;
}

export function SelectionActionButton({ className = '', variant = 'neutral', type = 'button', ...props }: SelectionActionButtonProps) {
  return <button
    {...props}
    className={`btn-gnosi !min-h-8 !max-w-full !shrink-0 !rounded-lg !px-2.5 !py-1.5 !text-xs ${actionStyles[variant]} ${className}`}
    type={type}
  />;
}

interface SelectionActionsBarProps {
  readonly children: ReactNode;
  readonly count: number;
  readonly onClearSelection: () => void;
  readonly summary?: ReactNode;
}

export function SelectionActionsBar({ children, count, onClearSelection, summary }: SelectionActionsBarProps) {
  const { t } = useTranslation();
  const visible = usePaneVisibility();
  if (!visible || count === 0) return null;
  const selectionLabel = t('bulk_actions.selected_count', { count });
  const deselectLabel = t('bulk_actions.deselect_title', 'Deselect');
  return (
    <div
      aria-label={selectionLabel}
      className="fixed bottom-[max(1rem,env(safe-area-inset-bottom))] left-1/2 max-sm:left-[calc((100%_-_var(--floating-action-size)_-_var(--floating-action-gap))_/_2)] max-sm:max-w-[calc(100%_-_2rem_-_var(--floating-action-size)_-_var(--floating-action-gap))] z-[var(--z-floating)] flex w-max max-w-[calc(100%_-_2rem)] -translate-x-1/2 flex-wrap items-center justify-center gap-1.5 rounded-xl border border-[var(--border-primary)] bg-[var(--bg-primary)] px-1.5 sm:px-2.5 py-2 text-[var(--text-primary)] shadow-[var(--shadow-raised)] md:gap-2 md:px-3"
      data-selection-actions
      role="group"
    >
      <span aria-live="polite" className="min-w-0 max-w-48 truncate px-1 text-xs font-bold text-[var(--text-secondary)]">
        {summary ?? selectionLabel}
      </span>
      {children}
      <SelectionActionButton aria-label={deselectLabel} onClick={onClearSelection} title={deselectLabel} variant="quiet">
        <X aria-hidden="true" size={14} />
      </SelectionActionButton>
    </div>
  );
}
