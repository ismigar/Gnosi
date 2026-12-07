import { forwardRef, type ReactNode, type SVGProps } from 'react';
import './ActivityIndicator.css';

type SpinnerProps = SVGProps<SVGSVGElement> & { readonly size?: number | string };

/** Decorative when the surrounding action or LoadingIndicator supplies the text. */
export const BusySpinner = forwardRef<SVGSVGElement, SpinnerProps>(function BusySpinner(
  { size = 16, className = '', ...props }, ref,
) {
  return <svg {...props} ref={ref} width={size} height={size} viewBox="0 0 24 24"
    className={`gnosi-busy-spinner ${className}`} aria-hidden="true" focusable="false">
    <circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" strokeWidth="2.5" opacity=".23" />
    <path d="M12 3a9 9 0 0 1 9 9" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" />
  </svg>;
});

export function LoadingIndicator({ children, className = '', announce = true }: {
  readonly children: ReactNode;
  readonly className?: string;
  readonly announce?: boolean;
}) {
  const label = typeof children === 'string' ? children.trim().replace(/(?:\.{2,}|…)+$/, '').trim() + '…' : children;
  return <span className={`gnosi-loading-indicator ${className}`} role={announce ? 'status' : undefined}>
    <BusySpinner /><span>{label}</span>
  </span>;
}

/** Center page-sized waits in the area that is actually loading. */
export function PageLoadingState({ children, viewport = false }: {
  readonly children: ReactNode;
  readonly viewport?: boolean;
}) {
  return <div className={viewport ? 'gnosi-loading-surface gnosi-loading-surface--viewport' : 'gnosi-loading-surface'}>
    <LoadingIndicator>{children}</LoadingIndicator>
  </div>;
}

export function ProgressBar({ value, label, className = '' }: {
  readonly value: number;
  readonly label: string;
  readonly className?: string;
}) {
  if (!Number.isFinite(value)) return <LoadingIndicator className={className}>{label}</LoadingIndicator>;
  const percent = Math.min(100, Math.max(0, value));
  return <span className={`gnosi-progress-bar ${className}`} role="progressbar" aria-label={label}
    aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
    <span className="gnosi-progress-bar__fill" style={{ width: `${String(percent)}%` }} />
  </span>;
}
