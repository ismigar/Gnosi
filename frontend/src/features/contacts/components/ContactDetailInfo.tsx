import { ContactLink } from './ContactLink';
import { useTranslation } from 'react-i18next';
import { originalFields } from '../contactGroups';

import type { Contact } from '../../../shared/api/contacts';
import { type ContactFieldItem } from './contactFormModel';

export function ContactValueLabel({ item }: { readonly item: ContactFieldItem }) {
    const { t } = useTranslation();
    const labels: Readonly<Record<string, string>> = {
        home: t('contacts.label_home', "Home"),
        work: t('contacts.label_work', "Work"),
        mobile: t('contacts.label_mobile', "Mobile"),
        other: t('contacts.label_other', "Other"),
    };
    const text = item.label === 'other' && item.customLabel
        ? item.customLabel
        : (labels[item.label] || item.label);
    return <>{text}</>;
}

export interface ContactDetailInfoProps {
    readonly compose?: (email: string) => void;
    readonly contact: Contact;
}

export function ContactDetailInfo({ contact, compose }: ContactDetailInfoProps) {
    const { t } = useTranslation();
    const rows = [
        { field: 'emails', title: t('contacts.email_label', 'Email') },
        { field: 'phones', title: t('contacts.phone_label', 'Phone') },
        { field: 'addresses', title: t('contacts.address_label', 'Address') },
    ] as const;
    return (
        <dl aria-label={t('contacts.info_section', 'Contact Information')} className="m-0">
            {rows.map(({ field, title }) => {
                const items = originalFields(contact, field);
                if (!items.length) return null;
                return (
                    <div key={field} className="flex flex-wrap items-baseline gap-x-4 gap-y-2 border-t border-[var(--border-primary)] py-4">
                        <dt className="flex w-32 items-center gap-2 text-sm text-[var(--text-secondary)]">
                            {title}
                        </dt>
                        <dd className="m-0 flex min-w-0 flex-[1_1_220px] flex-col gap-3 text-sm">
                            {items.map((item, index) => (
                                <div key={index} className="flex flex-wrap items-center justify-between gap-2">
                                    {field === 'addresses'
                                        ? <span className="whitespace-pre-wrap">{item.value}</span>
                                        : <ContactLink kind={field === 'emails' ? 'email' : 'phone'} value={item.value} compose={compose} />}
                                    {item.label && item.label !== '—' && (
                                        <span className="text-xs text-[var(--text-secondary)]"><ContactValueLabel item={item} /></span>
                                    )}
                                </div>
                            ))}
                        </dd>
                    </div>
                );
            })}
        </dl>
    );
}
