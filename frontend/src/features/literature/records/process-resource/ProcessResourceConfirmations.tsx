import { ConfirmModal } from '../../../../shared/ui/dialogs/ConfirmModal';

interface ConfirmationsProps {
    readonly existingLinkedNotes: number;
    readonly showWarning: boolean;
    readonly showStartFromScratch: boolean;
    readonly warningAction: string;
    readonly translate: (key: string, defaultValue: string, values?: Readonly<Record<string, string | number>>) => string;
    readonly onCloseWarning: () => void;
    readonly onConfirmWarning: () => Promise<void>;
    readonly onCloseStartFromScratch: () => void;
    readonly onConfirmStartFromScratch: () => void;
}

export function ProcessResourceConfirmations({
    existingLinkedNotes, showWarning, showStartFromScratch, warningAction,
    translate, onCloseWarning, onConfirmWarning, onCloseStartFromScratch, onConfirmStartFromScratch,
}: ConfirmationsProps) {
    return <>
        {showWarning ? (
            <ConfirmModal
                isOpen
                title={translate('publish_with_warnings_confirm', 'Publish notes pending verification?')}
                message={translate('publish_with_warnings_message',
                    'Pending notes will be marked “Pending verification” with the reason and source. Gnosi will use any saved reviews, editorial decisions and synthesis, which may cover only verified notes. Unfinished checks and PDF highlights will remain pending. No additional AI calls will be made.')}
                confirmText={warningAction}
                autofocusConfirm={false}
                confirmOnEnter={false}
                isDestructive={false}
                onClose={onCloseWarning}
                onConfirm={onConfirmWarning}
            />
        ) : null}
        {showStartFromScratch ? (
            <ConfirmModal
                isOpen
                title={translate('start_from_scratch_confirm_title', 'Start from scratch?')}
                message={existingLinkedNotes > 0
                    ? translate(
                        'start_from_scratch_confirm_with_notes',
                        'Saved progress will be discarded when processing starts. Gnosi moves the linked notes ({{count}}) to the trash only if they are unchanged and the new notes have been validated and indexed without warnings or pending checks. Continue?',
                        { count: existingLinkedNotes },
                    )
                    : translate(
                        'start_from_scratch_confirm_no_notes',
                        'Saved progress for this resource will be discarded and processing will start from the beginning. Continue?',
                    )}
                confirmText={translate('start_from_scratch', 'Start from scratch')}
                autofocusConfirm={false}
                confirmOnEnter={false}
                isDestructive={true}
                onClose={onCloseStartFromScratch}
                onConfirm={onConfirmStartFromScratch}
            />
        ) : null}
    </>;
}
