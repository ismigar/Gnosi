import { useTranslation } from 'react-i18next';
import {
    ArrowLeft,
    Edit3,
    Trash2,
} from 'lucide-react';

import type { Contact } from '../../../shared/api/contacts';
import { ContactAvatar } from '../../../shared/ui/avatars/ContactAvatar';

export interface ContactDetailHeaderProps {
    readonly hideActions?: boolean;
    readonly contact: Contact;
    readonly onBack: () => void;
    readonly onDelete: (contactId: string) => unknown;
    readonly onEdit: () => void;
}

export function ContactDetailHeader({
    contact,
    hideActions,
    onBack,
    onDelete,
    onEdit,
}: ContactDetailHeaderProps) {
    const { t } = useTranslation();
    return (
        <>
            <button
                type="button"
                className="contact-detail__back items-center gap-2 text-sm text-[var(--gnosi-link)]"
                onClick={onBack}
            >
                <ArrowLeft size={16} /> {t('common.back', 'Back')}
            </button>
            <div className="contact-detail__header mb-6 flex flex-wrap items-center justify-between gap-4">
                <div className="contact-detail__identity flex min-w-0 items-center gap-4">
                    <ContactAvatar name={contact.name} email={contact.email} photoUrl={contact.photo_url} size={64} />
                    <div className="min-w-0">
                        <h2 className="m-0 text-xl font-semibold">{contact.name}</h2>
                        <p className="mt-1 text-sm text-[var(--text-secondary)]">
                            {[contact.job_title, contact.company, contact.type === 'b2b'
                                ? t('contacts.type_business', 'Business') : t('contacts.type_personal', 'Personal')].filter(Boolean).join(' · ')}
                        </p>
                    </div>
                </div>
                {!hideActions && <div className="contact-detail__actions flex flex-wrap gap-2">
                    <button type="button" className="gnosi-button gnosi-button--secondary" onClick={onEdit}>
                        <Edit3 size={15} /> {t('common.btn.edit', 'Edit')}
                    </button>
                    <button type="button" className="gnosi-button gnosi-button--secondary" style={{ color: 'var(--status-error-text)' }}
                        onClick={() => { onDelete(contact.id); }}>
                        <Trash2 size={15} /> {t('common.btn.delete', 'Delete')}
                    </button>
                </div>}
            </div>
        </>
    );
}
