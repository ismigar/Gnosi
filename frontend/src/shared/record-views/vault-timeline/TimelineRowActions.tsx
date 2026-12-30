import { useContext, useId, useRef, useState, type DragEvent } from 'react';
import { ArrowDown, ArrowUp, CheckSquare, Ellipsis, ExternalLink, GripVertical, IndentDecrease, IndentIncrease, Plus, Square, X } from 'lucide-react';
import { useTranslation } from 'react-i18next';
import { useModalKeyboard } from '../../hooks/useModalKeyboard';
import { ModalPortal } from '../../ui/ModalPortal';
import { RecordSubitemContext } from '../recordSubitemContext';
import type { TimelineController } from './types';

const actions = [['up', ArrowUp], ['down', ArrowDown], ['indent', IndentIncrease], ['outdent', IndentDecrease]] as const;
const actionClass = 'flex min-h-10 w-full items-center gap-3 rounded-lg px-3 text-left text-sm text-[var(--text-primary)] hover:bg-[var(--bg-secondary)] disabled:opacity-40';

interface RowActionsProps {
    readonly controller: TimelineController;
    readonly id: string;
    readonly onDrag: (id: string | null) => void;
}

function dragHandle({ controller, id, onDrag }: RowActionsProps) {
    return {
        draggable: controller.canMoveRow(id),
        onDragStart: (event: DragEvent) => {
            event.dataTransfer.setData('text/plain', id);
            event.dataTransfer.effectAllowed = 'move';
            onDrag(id);
        },
        onDragEnd: () => { onDrag(null); },
    };
}

export function TimelineRowActions(props: RowActionsProps) {
    const { controller, id } = props;
    const { t } = useTranslation();
    if (!controller.canEditDependencies) return null;
    return <div className="flex shrink-0 items-center gap-0.5">
        <span {...dragHandle(props)}
            title={t('timeline.drag_row')} className="cursor-grab text-[var(--text-tertiary)]"
        ><GripVertical size={13} /></span>
        {actions.map(([action, Icon]) => <button key={action} type="button"
            disabled={!controller.canMoveRow(id, action) || controller.saving}
            title={t(`timeline.move_${action}`)} aria-label={t(`timeline.move_${action}`)}
            className="grid size-6 place-items-center rounded text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)] disabled:opacity-30"
            onClick={() => { void controller.moveRow(id, action); }}
        ><Icon size={14} /></button>)}
    </div>;
}

interface CompactActionsProps extends RowActionsProps {
    readonly title: string;
    readonly dates: string;
    readonly isParent: boolean;
    readonly onNoteSelect?: (id: string) => void;
}

export function CompactRowActions(props: CompactActionsProps) {
    const { t } = useTranslation();
    const [open, setOpen] = useState(false);
    const { title } = props;
    return <>
        <button type="button" className="grid h-10 w-8 shrink-0 place-items-center rounded text-[var(--text-secondary)] hover:bg-[var(--bg-tertiary)]"
            aria-haspopup="dialog" aria-expanded={open} aria-label={`${t('views_header.more_actions', 'More actions')} · ${title}`}
            {...dragHandle(props)}
            onClick={() => { setOpen(true); }}><Ellipsis size={16} /></button>
        {open ? <RowActionSheet {...props} close={() => { setOpen(false); }} /> : null}
    </>;
}

function RowActionSheet({ controller, id, title, dates, isParent, onNoteSelect, close }: CompactActionsProps & { readonly close: () => void }) {
    const { t } = useTranslation();
    const addSubitem = useContext(RecordSubitemContext);
    const selected = controller.isSelected(id);
    const dialog = useRef<HTMLDivElement>(null);
    const headingId = useId();
    useModalKeyboard({ isOpen: true, onClose: close, containerRef: dialog, trapFocus: true });

    return <ModalPortal>
        <div className="fixed inset-0 flex items-end justify-center bg-black/30 p-3 sm:items-center" onClick={close}
            onKeyDown={event => { event.stopPropagation(); }}>
            <div ref={dialog} role="dialog" aria-modal="true" aria-labelledby={headingId}
                className="custom-scrollbar max-h-full w-full max-w-sm overflow-y-auto rounded-xl border border-[var(--border-primary)] bg-[var(--bg-primary)] p-2 text-[var(--text-primary)] shadow-xl"
                onClick={event => { event.stopPropagation(); }}>
                <div className="mb-1 flex items-start justify-between gap-2 border-b border-[var(--border-primary)] px-3 py-2">
                    <div className="min-w-0">
                        <h3 id={headingId} className="break-words text-sm font-semibold">{title}</h3>
                        <p className="text-xs text-[var(--text-secondary)]">{dates}</p>
                    </div>
                    <button className="gnosi-close-btn" type="button" aria-label={t('common.close', 'Close')} onClick={close}><X /></button>
                </div>
                <button type="button" className={actionClass} data-autofocus aria-pressed={selected}
                    onClick={event => { controller.toggleSelect(id, event.shiftKey); close(); }}>
                    {selected ? <CheckSquare size={16} /> : <Square size={16} />}{t('timeline.select_task', 'Select task')}
                </button>
                {onNoteSelect ? <button type="button" className={actionClass} onClick={() => { close(); onNoteSelect(id); }}>
                    <ExternalLink size={16} />{t('common.open')}
                </button> : null}
                {addSubitem ? <button type="button" className={actionClass} onClick={() => { close(); addSubitem(id); }}>
                    <Plus size={16} />{t('table.add_subitem')}
                </button> : null}
                {controller.canEditDependencies && !isParent ? <button type="button" className={actionClass} disabled={controller.saving}
                    onClick={() => { close(); controller.setSelectingPredecessorFor(id); }}>
                    <Plus size={16} />{t('timeline.add_predecessor', 'Add predecessor')}
                </button> : null}
                {controller.canEditDependencies ? actions.map(([action, Icon]) => <button key={action} type="button"
                    disabled={!controller.canMoveRow(id, action) || controller.saving} className={actionClass}
                    aria-label={t(`timeline.move_${action}`)} onClick={() => { close(); void controller.moveRow(id, action); }}>
                    <Icon size={16} />{t(`timeline.move_${action}`)}
                </button>) : null}
            </div>
        </div>
    </ModalPortal>;
}
