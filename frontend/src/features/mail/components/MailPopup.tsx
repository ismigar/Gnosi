import { useEffect, useRef, type CSSProperties, type ReactNode } from 'react';
import { Folder } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { useModalKeyboard } from '../../../shared/hooks/useModalKeyboard';
import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { translateFolderName } from './mailFolderUtils';
import { navigateMailActions } from './navigateMailActions';
import './mailPopup.css';


interface MailPopupProps {
  readonly children: ReactNode;
  readonly className?: string;
  readonly label: string;
  readonly onClose: () => void;
  readonly style: CSSProperties;
}


export function MailPopup({ children, className = '', label, onClose, style }: MailPopupProps) {
  const panel = useRef<HTMLDivElement>(null);
  useModalKeyboard({ isOpen: true, containerRef: panel, trapFocus: true, onClose });

  // Folders may arrive after opening. Keep focus inside when replacing controls.
  useEffect(() => {
    const root = panel.current;
    if (root && (document.activeElement === root || document.activeElement === document.body)) {
      (root.querySelector<HTMLElement>('input:enabled, button:enabled') ?? root).focus();
    }
  }, [children]);
  useEffect(() => {
    const outside = (event: MouseEvent): void => {
      if (event.target instanceof Node && !panel.current?.contains(event.target)) onClose();
    };
    document.addEventListener('mousedown', outside);
    return () => { document.removeEventListener('mousedown', outside); };
  }, [onClose]);

  return (
    <>
      <div aria-hidden="true" className="fixed inset-0" style={{ zIndex: 'var(--z-overlay)' }} />
      <div
        aria-label={label}
        aria-modal="false"
        className={`mail-popup ${className}`}
        onClick={(event) => { event.stopPropagation(); }}
        onKeyDown={navigateMailActions}
        ref={panel}
        role="dialog"
        style={{ position: 'fixed', zIndex: 'var(--z-popover)', ...style }}
        tabIndex={-1}
      >
        <div className="mail-popup__title">{label}</div>
        {children}
      </div>
    </>
  );
}


interface MailFolderPopupProps {
  readonly current?: string | null;
  readonly folders: readonly { readonly name: string }[] | null;
  readonly label?: string;
  readonly onClose: () => void;
  readonly onMove: (folder: string) => unknown;
  readonly position: { readonly x: number; readonly y: number } | { readonly x: number; readonly bottom: number };
}


export function MailFolderPopup({ current, folders, label, onClose, onMove, position }: MailFolderPopupProps) {
  const { t } = useTranslation();
  const destinations = folders?.filter((folder) => folder.name !== current);
  const left = Math.max(12, Math.min(position.x, globalThis.innerWidth - 258));
  const vertical = 'bottom' in position
    ? { bottom: position.bottom, maxHeight: `calc(100dvh - ${String(position.bottom)}px - 8px)` }
    : { top: Math.max(8, Math.min(position.y, globalThis.innerHeight - 256)) };

  return (
    <MailPopup
      className="mail-reader__popup"
      label={label ?? t('mail.move_to_folder_title', 'Move to folder')}
      onClose={onClose}
      style={{ left, ...vertical }}
    >
      {!destinations && <LoadingIndicator>{t('common.loading', 'Loading...')}</LoadingIndicator>}
      {destinations?.length === 0 && <div className="p-3">{t('mail.no_destinations', 'No other folders')}</div>}
      {destinations?.map((folder) => (
        <button className="mail-popup__row" key={folder.name} onClick={() => { void onMove(folder.name); }} type="button">
          <Folder aria-hidden="true" className="shrink-0" size={16} />
          {translateFolderName(folder.name, t)}
        </button>
      ))}
    </MailPopup>
  );
}
