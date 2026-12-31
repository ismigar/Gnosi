import { ContactValueLabel } from './ContactDetailInfo';
import { ContactAvatar } from '../../../shared/ui/avatars/ContactAvatar';
import { useTranslation } from 'react-i18next';
import type { Contact } from '../../../shared/api/contacts';
import { bySource, differences, originalFields } from '../contactGroups';

interface Props {
  members: Contact[];
  onEdit: (contact: Contact) => void;
  onDelete: (id: string, title?: string) => unknown;
}

export function ContactOrigins({ members, onEdit, onDelete }: Props) {
  const { t } = useTranslation();
  const conflicts = differences(members);
  const labels = {
    name: t('contacts.name_label', 'Name'),
    company: t('contacts.company_label', 'Company'),
    job_title: t('contacts.job_label', 'Job Title'),
    type: t('contacts.type_label', 'Contact type'),
    notes: t('contacts.notes_label', 'Notes / Comments'),
    photo_url: t('contacts.photo_url_label', 'Photo URL'),
    emails: t('contacts.email_label', 'Email'),
    phones: t('contacts.phone_label', 'Phone'),
    addresses: t('contacts.address_label', 'Address'),
  };
  return (
    <section className="border-t border-[var(--border-primary)] pt-4 text-sm [overflow-wrap:anywhere]">
      <h3 className="font-semibold">{t('contacts.source_label', 'Source')}</h3>
      {bySource(members).map(items => (
        <div key={items[0]?.source} className="mt-3 border-t border-[var(--border-primary)] pt-3">
          <strong>{items[0]?.source === 'local' ? t('contacts.source_local', 'Gnosi (Local)') : items[0]?.source}</strong>
          {items.map((item, index) => {
            const number = items.length > 1 ? [t('contacts.original_card', 'Card'), index + 1].join(' ') : '';
            const data = conflicts.data.map(field => {
              if (field === 'emails' || field === 'phones' || field === 'addresses') {
                const entries = originalFields(item, field);
                return entries.length ? <div key={field}>
                  <span className="text-[var(--text-secondary)]">{labels[field]}</span>
                  {entries.map((entry, index) => <div key={index}>
                    {entry.label && <><ContactValueLabel item={entry} /> · </>}{entry.value}
                  </div>)}
                </div> : null;
              }
              const value = item[field];
              if (!value) return null;
              const text = field === 'type'
                ? (value === 'b2b' ? t('contacts.type_business', 'Business') : t('contacts.type_personal', 'Personal'))
                : value;
              return <div key={field} className="whitespace-pre-wrap"><span className="text-[var(--text-secondary)]">{labels[field]}: </span>
                {field === 'photo_url' ? <ContactAvatar name={item.name} photoUrl={value} size={40} /> : text}
              </div>;
            }).filter(Boolean);
            const labelChanges = conflicts.labelFields.flatMap(field =>
              conflicts.labelEntries(item, field).map((entry, i) => (
                <div key={field + String(i)}>
                  {entry.value} · <ContactValueLabel item={entry} />
                </div>
              )));
            return (
              <div key={item.id} className="flex flex-wrap items-start justify-between gap-3 py-2">
                <div className="min-w-0">
                  {number && <div className="font-medium">{number}</div>}
                  {data.length > 0 && <div className="mt-1">
                    <h4 className="text-xs font-semibold text-[var(--text-secondary)]">{t('contacts.source_differences', 'Different values')}</h4>
                    {data}
                  </div>}
                  {labelChanges.length > 0 && <div className="mt-1">
                    <h4 className="text-xs font-semibold text-[var(--text-secondary)]">{t('contacts.label_differences', 'Different labels')}</h4>
                    {labelChanges}
                  </div>}
                  {item.last_synced_at && <small>{t('contacts.last_synced_label', 'Last synced')}: {new Date(item.last_synced_at).toLocaleString()}</small>}
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className="gnosi-button gnosi-button--secondary" onClick={() => { onEdit(item); }}>{t('common.btn.edit', 'Edit')}</button>
                  <button type="button" className="gnosi-button gnosi-button--secondary" style={{ color: 'var(--status-error-text)' }} onClick={() => onDelete(item.id, number)}>{t('common.btn.delete', 'Delete')}</button>
                </div>
              </div>
            );
          })}
        </div>
      ))}
    </section>
  );
}
