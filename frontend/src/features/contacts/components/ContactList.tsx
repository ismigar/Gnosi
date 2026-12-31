import { LoadingIndicator } from '../../../shared/ui/loading/ActivityIndicator';
import { useTranslation } from 'react-i18next';
import { Search } from 'lucide-react';

import type { Contact, ContactQuery } from '../../../shared/api/contacts';
import { ContactAvatar } from '../../../shared/ui/avatars/ContactAvatar';


export interface ContactListProps {
  readonly sources?: readonly string[];
  readonly contacts: readonly Contact[];
  readonly filter: ContactQuery;
  readonly loading?: boolean;
  readonly onFilterChange: (filter: ContactQuery) => void;
  readonly onSelect: (contact: Contact) => void;
  readonly selectedId?: string;
}


/** Render contact filters and the selectable master list. */
export default function ContactList({
  contacts,
  sources = [],
  selectedId,
  onSelect,
  filter,
  onFilterChange,
  loading = false,
}: ContactListProps) {
  const { t, i18n } = useTranslation();
  const locale = i18n.language;
  const initial = (name: string) => name.trim().charAt(0).toLocaleUpperCase(locale) || '#';
  const selector = 'min-w-0 flex-1 rounded-[var(--radius-sm)] border border-[var(--border-primary)] bg-[var(--bg-secondary)] px-2 py-1.5 text-xs text-[var(--text-primary)]';
  return (
    <div className="contact-list flex h-full flex-col bg-[var(--bg-primary)]">
      <div className="contact-list__filters flex flex-col gap-2 border-b border-[var(--border-primary)] p-3">
        <div className="workspace-list-search">
          <Search size={14} aria-hidden="true" />
          <input type="search" placeholder={t('contacts.search_placeholder', 'Search contacts...')}
            aria-label={t('contacts.search_placeholder', 'Search contacts...')} value={filter.search ?? ''}
            onChange={event => { onFilterChange({ ...filter, search: event.target.value }); }} />
        </div>
        <div className="flex gap-2">
          {Boolean(sources.length || filter.source) && (
            <select className={selector} style={{ flexGrow: 1.4, fontSize: 13 }} value={filter.source ?? ''} aria-label={t('contacts.source_label', 'Source')}
              onChange={event => { onFilterChange({ ...filter, source: event.target.value }); }}>
              <option value="">{t('contacts.all_sources', 'All sources')}</option>
              {sources.map(source => <option key={source} value={source}>
                {source === 'local' ? t('contacts.source_local', 'Gnosi (Local)') : source}
              </option>)}
            </select>
          )}
          <select className={selector} style={{ fontSize: 13 }} value={filter.type ?? ''} aria-label={t('contacts.filter_type', 'Filter contacts by type')}
            onChange={event => { onFilterChange({ ...filter, type: event.target.value }); }}>
            <option value="">{t('contacts.filter_all', 'All')}</option>
            <option value="personal">{t('contacts.type_personal', 'Personal')}</option>
            <option value="b2b">{t('contacts.type_business', 'Business')}</option>
          </select>
        </div>
      </div>
      <div className="contact-list__items min-h-0 flex-1 overflow-y-auto px-2" data-visit-scroll="contacts">
        {loading && contacts.length === 0
          ? <LoadingIndicator className="text-xs">{t('common.status.loading')}</LoadingIndicator>
          : contacts.length === 0
            ? <p className="p-6 text-center text-sm text-[var(--text-secondary)]">
                {filter.search || filter.type || filter.source
                  ? t('contacts.no_matches', 'No matching contacts')
                  : t('contacts.no_contacts', "You don't have any contacts yet.")}
              </p>
            : contacts.map((contact, index) => {
              const selected = selectedId === contact.id;
              const letter = initial(contact.name);
              const previous = contacts[index - 1];
              return (
                <div key={contact.id}>
                  {(!previous || letter !== initial(previous.name)) &&
                    <div className="px-3 pt-3 pb-1 text-xs font-semibold text-[var(--text-secondary)]">{letter}</div>}
                  <button type="button" aria-current={selected ? 'true' : undefined}
                    className={`flex w-full cursor-pointer items-center gap-3 rounded-[var(--radius-sm)] px-3 py-2 text-start ${selected ? 'bg-[var(--mail-row-selected)]' : 'hover:bg-[var(--mail-row-hover)]'}`}
                    onClick={() => { onSelect(contact); }}
                    onKeyDown={event => {
                      if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return;
                      event.preventDefault();
                      const row = event.currentTarget.parentElement;
                      const next = event.key === 'ArrowDown' ? row?.nextElementSibling : row?.previousElementSibling;
                      const button = next?.querySelector('button');
                      button?.focus();
                      button?.click();
                    }}>
                    <ContactAvatar name={contact.name} email={contact.email} photoUrl={contact.photo_url} />
                    <span className="min-w-0 flex-1">
                      <span className={`block truncate text-[13px] ${selected ? 'font-semibold text-[var(--gnosi-link)]' : 'font-medium text-[var(--text-primary)]'}`}>{contact.name}</span>
                      <span className="block truncate text-xs text-[var(--text-secondary)]">
                        {contact.company || (contact.email === 'no-email@placeholder.local' ? contact.phone : contact.email) || contact.phone}
                      </span>
                    </span>
                  </button>
                </div>
              );
            })}
      </div>
      <div className="border-t border-[var(--border-primary)] p-2 text-center text-xs text-[var(--text-secondary)]" aria-live="polite">
        {t('contacts.title', 'Contacts')} · {contacts.length}
      </div>
    </div>
  );
}
