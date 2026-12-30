import { lazy, Suspense, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ClipboardList } from 'lucide-react';
import { usePlugins } from '../../shared/plugins/usePlugins';

const FormsManager = lazy(() => import('./FormsManager'));

export function TableFormsButton({ tableId, tableName }: { tableId: string; tableName: string }) {
  const { t } = useTranslation();
  const { isEnabled } = usePlugins();
  const [open, setOpen] = useState(false);
  if (!isEnabled('share-links')) return null;
  const label = t('forms.manage', 'Public forms');
  return <>
    <button type="button" title={label} aria-label={label} aria-haspopup="dialog"
      className="inline-flex min-h-[var(--control-height-touch)] min-w-[var(--control-height-touch)] items-center justify-center gap-2 rounded-[var(--radius-md)] border border-[var(--border-primary)] px-2 py-1 text-[13px] text-[var(--text-secondary)] hover:bg-[var(--bg-secondary)] md:min-h-[var(--control-height-sm)]"
      onClick={() => { setOpen(true); }}>
      <ClipboardList size={16} /><span className="hidden sm:inline">{label}</span>
    </button>
    {open && <Suspense fallback={null}><FormsManager tableId={tableId} tableName={tableName} onClose={() => { setOpen(false); }} /></Suspense>}
  </>;
}
