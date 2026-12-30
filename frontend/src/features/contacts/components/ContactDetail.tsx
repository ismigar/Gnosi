import { ContactOrigins } from './ContactOrigins';
import type { Contact } from '../../../shared/api/contacts';
import {
    ContactDetailAdditional,
    ContactDetailMetadata,
} from './ContactDetailAdditional';
import { ContactDetailHeader } from './ContactDetailHeader';
import { ContactDetailInfo } from './ContactDetailInfo';

export interface ContactDetailProps {
    readonly contact?: Contact | null;
    readonly onBack: () => void;
    readonly onDelete: (contactId: string) => unknown;
    readonly compose?: (email: string) => void;
    readonly members?: Contact[];
    readonly onEdit: (original: Contact) => void;
}

export default function ContactDetail({
    contact,
    members = [],
    compose,
    onBack,
    onDelete,
    onEdit,
}: ContactDetailProps) {
    if (!contact) return null;

    return (
        <div
            className="contact-detail"
            style={{
                padding: '40px',
                maxWidth: '1000px',
                margin: '0 auto',
                color: 'var(--text-primary)',
            }}
        >
            <ContactDetailHeader
                contact={contact}
                onBack={onBack}
                onDelete={onDelete}
                hideActions={members.length > 1}
                onEdit={() => { onEdit(contact); }}
            />
            <div
                className="contact-detail__grid"
                style={{
                    display: 'grid',
                    gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))',
                    gap: '32px',
                }}
            >
                <ContactDetailInfo contact={contact} compose={compose} />
                <ContactDetailAdditional contact={contact} />
            </div>
            {members.length > 1
                ? <ContactOrigins compose={compose} members={members} onEdit={onEdit} onDelete={onDelete} />
                : <ContactDetailMetadata contact={contact} />}
        </div>
    );
}
