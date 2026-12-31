import { useTranslation } from 'react-i18next';
import { Globe, RefreshCw } from 'lucide-react';

import type { Contact } from '../../../shared/api/contacts';
import { contactTags } from './contactFormModel';

export interface ContactDetailAdditionalProps {
    readonly contact: Contact;
}

export function ContactDetailAdditional({ contact }: ContactDetailAdditionalProps) {
    const { t } = useTranslation();
    const tags = contactTags(contact.tags);
    return (
        <>
            {contact.notes && <section className="border-t border-[var(--border-primary)] py-4 text-sm">
                <h3 className="mb-2 font-medium text-[var(--text-secondary)]">{t('contacts.notes_label', 'Notes / Comments')}</h3>
                <p className="whitespace-pre-wrap">{contact.notes}</p>
            </section>}
            {tags.length > 0 && <section className="flex flex-wrap items-center gap-2 border-t border-[var(--border-primary)] py-4 text-sm">
                <h3 className="mr-2 font-medium text-[var(--text-secondary)]">{t('contacts.tags_label', 'Tags')}</h3>
                {tags.map(tag => <span key={tag} className="rounded-full bg-[var(--bg-secondary)] px-3 py-1 text-xs">{tag}</span>)}
            </section>}
        </>
    );
}

export function ContactDetailMetadata({ contact }: ContactDetailAdditionalProps) {
    const { t } = useTranslation();
    return (
        <div className="flex flex-wrap justify-between gap-3 border-t border-[var(--border-primary)] py-4 text-xs text-[var(--text-secondary)]">
            <div className="flex min-w-0 items-center gap-2"><Globe size={14} />{t('contacts.source_label', 'Source')}
                <span className="text-[var(--text-primary)]">{contact.source === 'local' ? t('contacts.source_local', 'Gnosi (Local)') : contact.source}</span>
            </div>
            {contact.last_synced_at && <div className="flex items-center gap-2">
                <RefreshCw size={14} />{t('contacts.last_synced_label', 'Last synced')} · {new Date(contact.last_synced_at).toLocaleString()}
            </div>}
        </div>
    );
}
