import { toast } from '../../../shared/notifications/toast';
import { BusySpinner } from '../../../shared/ui/loading/ActivityIndicator';
import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type MouseEvent as ReactMouseEvent,
  type SyntheticEvent,
} from 'react';
import { Check, Plus, Trash2, X } from 'lucide-react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';

import { MailPopup } from './MailPopup';
import type { MailTag, MailTagCreate } from '../../../shared/api/mail';


const PRESET_COLORS = [
  '#ef4444', '#f97316', '#eab308', '#22c55e',
  '#3b82f6', '#8b5cf6', '#ec4899', '#6b7280',
] as const;


interface TagColorDotProps {
  readonly color: string;
  readonly size?: number;
}


function TagColorDot({ color, size = 10 }: TagColorDotProps) {
  return (
    <span style={{
      backgroundColor: color,
      borderRadius: '50%',
      display: 'inline-block',
      flexShrink: 0,
      height: size,
      width: size,
    }} />
  );
}


interface TagCreateFormProps {
  readonly onCancel: () => void;
  readonly onSave: (input: MailTagCreate) => Promise<unknown>;
}


function TagCreateForm({ onCancel, onSave }: TagCreateFormProps) {
  const { t } = useTranslation();
  const [saving, setSaving] = useState(false);
  const [name, setName] = useState('');
  const [color, setColor] = useState<string>(PRESET_COLORS[4]);
  const inputRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  const handleSubmit = (
    event: SyntheticEvent<HTMLFormElement, SubmitEvent>,
  ): void => {
    event.preventDefault();
    if (!name.trim() || saving) return;
    setSaving(true);
    void onSave({ color, name: name.trim() }).catch(() => {
      toast.error(t('mail.tag_change_error'));
    }).finally(() => { setSaving(false); });
  };

  return (
    <form className="p-1.5" onSubmit={handleSubmit}>
      <input
        aria-label={t('mail.tag_name_placeholder', 'Tag name...')}
        onChange={(event) => { setName(event.target.value); }}
        placeholder={t('mail.tag_name_placeholder', 'Tag name...')}
        ref={inputRef}
        value={name}
      />
      <div className="mail-tag-picker__palette">
        {PRESET_COLORS.map((presetColor, index) => (
          <button
            aria-label={t(`mail.tag_colors.${String(index)}`, presetColor)}
            aria-pressed={color === presetColor}
            key={presetColor}
            onClick={() => { setColor(presetColor); }}
            type="button"
          >
            <TagColorDot color={presetColor} size={18} />
          </button>
        ))}
      </div>
      <div className="flex justify-end gap-2">
        <button onClick={onCancel} type="button">{t('common.cancel_short', 'Cancel')}</button>
        <button disabled={saving || !name.trim()} type="submit">{saving && <BusySpinner />}{t('common.create', 'Create')}</button>
      </div>
    </form>
  );
}


interface AnchorPosition {
  readonly bottom: number;
  readonly left: number;
}


export interface MailTagPickerProps {
  readonly anchorRect?: AnchorPosition | null;
  readonly onClose: () => void;
  readonly onCreateTag: (input: MailTagCreate) => Promise<unknown>;
  readonly onDeleteTag: (id: string) => unknown;
  readonly onToggleTag: (id: string) => unknown;
  readonly selectedTagIds?: readonly string[];
  readonly tags: readonly MailTag[];
}


export default function MailTagPicker({
  anchorRect,
  onClose,
  onCreateTag,
  onDeleteTag,
  onToggleTag,
  selectedTagIds = [],
  tags,
}: MailTagPickerProps) {
  const { t } = useTranslation();
  const [mode, setMode] = useState<'assign' | 'manage' | 'create'>('assign');
  const [deleting, setDeleting] = useState<string | null>(null);
  const failed = () => { toast.error(t('mail.tag_change_error')); };
  const [confirmDelete, setConfirmDelete] = useState<string | null>(null);
  const position: CSSProperties = anchorRect ? {
    left: Math.max(12, Math.min(anchorRect.left, globalThis.innerWidth - 292)),
    top: Math.max(8, Math.min(anchorRect.bottom + 4, globalThis.innerHeight - 448)),
  } : {
    left: '50%',
    top: '50%',
    transform: 'translate(-50%,-50%)',
  };

  return createPortal((
    <MailPopup
      className="mail-tag-picker"
      label={mode === 'create' ? t('mail.new_tag', 'New tag') : t('mail.labels', 'Labels')}
      onClose={onClose}
      style={position}
    >
      {mode === 'create' ? (
        <TagCreateForm
          onCancel={() => { setMode('assign'); }}
          onSave={async (input) => {
            await onCreateTag(input);
            setMode('assign');
          }}
        />
      ) : (
        <>
          <div className="max-h-72 overflow-y-auto">
            {tags.length === 0 && <div className="p-2.5 text-[var(--text-secondary)]">{t('mail.no_tags', 'No tags')}</div>}
            {tags.map((tag) => {
              const selected = selectedTagIds.includes(tag.id);
              const name = (
                <>
                  <TagColorDot color={tag.color} />
                  <span className="mail-tag-picker__name">{tag.name}</span>
                </>
              );
              if (mode === 'assign') return (
                <button
                  aria-pressed={selected}
                  className="mail-popup__row"
                  key={tag.id}
                  onClick={() => { void Promise.resolve(onToggleTag(tag.id)).catch(failed); }}
                  type="button"
                >
                  {name}
                  <span aria-hidden="true" className="mail-tag-picker__check">
                    {selected && <Check size={12} strokeWidth={3} />}
                  </span>
                </button>
              );
              return (
                <div className="flex items-center gap-2 pl-2.5" key={tag.id}>
                  {name}
                  {confirmDelete === tag.id ? (
                    <>
                      <button
                        aria-label={t('common.cancel_short', 'Cancel')}
                        onClick={() => { setConfirmDelete(null); }}
                        type="button"
                      >
                        <X size={16} />
                      </button>
                      <button
                        disabled={!!deleting}
                        aria-label={`${t('common.delete', 'Delete')} ${tag.name}`}
                        className="text-[var(--status-error-text)]"
                        onClick={() => {
                          setDeleting(tag.id);
                          void Promise.resolve(onDeleteTag(tag.id)).then(() => {
                            setConfirmDelete(null);
                          }).catch(failed).finally(() => { setDeleting(null); });
                        }}
                        type="button"
                      >
                        {deleting === tag.id ? <BusySpinner /> : t('common.delete', 'Delete')}
                      </button>
                    </>
                  ) : (
                    <button
                      aria-label={`${t('mail.delete_tag_tooltip', 'Delete tag')} · ${tag.name}`}
                      className="text-[var(--text-secondary)]"
                      onClick={() => { setConfirmDelete(tag.id); }}
                      title={t('mail.delete_tag_tooltip', 'Delete tag')}
                      type="button"
                    >
                      <Trash2 size={16} />
                    </button>
                  )}
                </div>
              );
            })}
          </div>
          <div className="mail-tag-picker__footer">
            {mode === 'assign' ? (
              <>
                <button className="text-[var(--gnosi-link)]" onClick={() => { setMode('create'); }} type="button">
                  <Plus size={16} /> {t('mail.new_tag', 'New tag')}
                </button>
                {tags.length > 0 && (
                  <button onClick={() => { setMode('manage'); }} type="button">{t('mail.manage_tags', 'Manage')}</button>
                )}
              </>
            ) : (
              <button
                className="ml-auto text-[var(--gnosi-link)]"
                onClick={() => { setConfirmDelete(null); setMode('assign'); }}
                type="button"
              >
                {t('common.done', 'Done')}
              </button>
            )}
          </div>
        </>
      )}
    </MailPopup>
  ), document.body);
}


export interface TagPillProps {
  readonly onRemove?: (id: string) => unknown;
  readonly tag: MailTag;
}


export function TagPill({ tag, onRemove }: TagPillProps) {
  const handleRemove = (event: ReactMouseEvent<HTMLButtonElement>): void => {
    event.stopPropagation();
    onRemove?.(tag.id);
  };
  return (
    <span style={{ alignItems: 'center', backgroundColor: `${tag.color}22`, border: `1px solid ${tag.color}55`, borderRadius: 12, color: tag.color, display: 'inline-flex', fontSize: 11, fontWeight: 500, gap: 4, lineHeight: '16px', padding: '1px 7px', whiteSpace: 'nowrap' }}>
      <TagColorDot color={tag.color} size={6} />
      {tag.name}
      {onRemove && (
        <button
          onClick={handleRemove}
          style={{ background: 'transparent', border: 'none', color: tag.color, cursor: 'pointer', display: 'flex', lineHeight: 1, padding: 0 }}
        >
          <X size={10} />
        </button>
      )}
    </span>
  );
}
