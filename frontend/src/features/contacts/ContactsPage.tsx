import { ContactMailComposer, MailOperations, useMailEditors } from '../mail';
import { usePlugins } from '../../shared/plugins/usePlugins';
import { groupContacts, matchesFilter } from './contactGroups';
import { useVisitState } from '../../shared/routing/visits';
import {
  Suspense,
  useEffect,
  useMemo,
  useState,
} from 'react';
import { useTranslation } from 'react-i18next';
import { Plus, Users } from 'lucide-react';

import { AppHeader } from '../../shared/ui/layout/AppHeader';
import ConfirmModal from '../../shared/ui/dialogs/ConfirmModal';
import ContactDetail from './components/ContactDetail';
import ContactForm from './components/ContactForm';
import ContactList from './components/ContactList';
import { logError } from '../../shared/notifications/notifyError';
import { useCloseActiveSurface } from '../../shared/platform/close-active-surface';
import { toast } from '../../shared/notifications/toast';
import type {
  Contact,
  ContactQuery,
  ContactWriteInput,
} from '../../shared/api/contacts';
import {
  useContacts,
  useCreateContact,
  useDeleteContact,
  useUpdateContact,
} from '../../shared/api/useContactsData';
import { useIntegrations } from '../../shared/api/useIntegrationsData';
import {
  buildContactIntegrationCatalog,
} from './contactIntegrationCatalog';


interface DeleteContactState {
  readonly number?: string;
  readonly contactId: string | null;
  readonly isOpen: boolean;
}


function describeError(error: unknown): string {
  if (error instanceof Error) return error.message || error.name;
  return typeof error === 'string' && error ? error : 'Unknown error';
}


/** Coordinate the contact master list, details, and editor panes. */
export default function ContactsPage() {
  const { t, i18n } = useTranslation();
  const locale = i18n.language;
  const { isEnabled } = usePlugins();
  const editors = useMailEditors<string>(false);
  const recipient = editors.active?.data;
  const [selectedId, setSelectedId] = useVisitState('contacts.id', () => new URLSearchParams(window.location.search).get('contact'));
  const [selection, setSelection] = useState<Contact | null>(null);
  const [isEditing, setIsEditing] = useState(false);
  const [isCreating, setIsCreating] = useState(false);
  const [filter, setFilter] = useVisitState<ContactQuery>('contacts.filter', { search: '', type: '' });
  const [deleteModal, setDeleteModal] = useState<DeleteContactState>({
    contactId: null,
    isOpen: false,
  });
  const contactsQuery = useContacts({});
  const integrationsQuery = useIntegrations();
  const createContact = useCreateContact();
  const updateContact = useUpdateContact();
  const deleteContact = useDeleteContact();
  const integrationCatalog = useMemo(
    () => buildContactIntegrationCatalog(integrationsQuery.data),
    [integrationsQuery.data],
  );
  const groups = useMemo(() => groupContacts(contactsQuery.data ?? []), [contactsQuery.data]);
  const sources = useMemo(() => [...new Set(contactsQuery.data?.map(item => item.source))].sort(), [contactsQuery.data]);
  const order = useMemo(() => new Intl.Collator(locale, { sensitivity: 'base' }), [locale]);
  const contacts = useMemo(() => groups.filter(group => matchesFilter(group.members, filter))
    .map(group => group.contact).sort((a, b) => order.compare(a.name, b.name)), [groups, filter, order]);
  const selectedGroup = groups.find(group => group.members.some(item => item.id === selectedId));
  const selectedContact = selectedGroup?.members.find(item => item.id === selectedId)
    ?? (selection?.id === selectedId ? selection : null);
  const displayedContact = selectedGroup?.contact ?? selectedContact;
  const setSelectedContact = (contact: Contact | null): void => { setSelectedId(contact?.id ?? null); setSelection(contact); };
  const hasActivePane = Boolean(recipient) || isEditing || selectedContact !== null;

  useEffect(() => {
    if (!contactsQuery.error) return;
    logError('contacts-load', contactsQuery.error);
    toast.error(t('contacts.load_error', 'Could not load contacts'));
  }, [contactsQuery.error, t]);

  useEffect(() => {
    if (integrationsQuery.error) {
      logError('contacts-integrations-load', integrationsQuery.error);
    }
  }, [integrationsQuery.error]);

  const handleSelectContact = (contact: Contact): void => {
    setSelectedContact(contact);
    setIsEditing(false);
    setIsCreating(false);
  };

  const handleCreateNew = (): void => {
    setSelectedContact(null);
    setIsCreating(true);
    setIsEditing(true);
  };

  const handleCancel = (): void => {
    setIsEditing(false);
    setIsCreating(false);
  };

  useCloseActiveSurface(() => {
    if (isEditing) {
      handleCancel();
      return true;
    }
    if (selectedContact) {
      setSelectedContact(null);
      return true;
    }
    return false;
  }, hasActivePane && !recipient);

  const handleSave = async (formData: ContactWriteInput): Promise<void> => {
    try {
      if (isCreating) {
        await createContact.mutateAsync(formData);
      } else if (selectedContact) {
        const saved = await updateContact.mutateAsync({
          contactId: selectedContact.id,
          input: formData,
        });
        setSelectedContact(saved);
      }
      setIsEditing(false);
      setIsCreating(false);
    } catch (error: unknown) {
      logError('contacts-save', error);
      toast.error(t('contacts.save_error', 'Could not save the contact'));
    }
  };

  const executeDelete = async (): Promise<void> => {
    const contactId = deleteModal.contactId;
    if (!contactId) return;
    try {
      await deleteContact.mutateAsync(contactId);
      setSelectedContact(null);
      setDeleteModal({ contactId: null, isOpen: false });
    } catch (error: unknown) {
      logError('contacts-delete', error);
      toast.error(
        `${t('errors.delete_contact', 'Error deleting the contact: ')}${describeError(error)}`,
      );
    }
  };

  return (
    <div className="h-full bg-[var(--bg-primary)] overflow-hidden flex flex-col">
      <AppHeader icon={Users} title={t('contacts.title', 'Contacts')}>
        <button
          type="button"
          disabled={Boolean(recipient) || isEditing}
          onClick={handleCreateNew}
          className="gnosi-button gnosi-button--primary hover:opacity-90"
        >
          <Plus size={14} />
          {t('contacts.new_contact', 'New Contact')}
        </button>
      </AppHeader>
      <MailOperations editors={editors} busy={isEditing} />

      <div className="contacts-split">
        <div inert={Boolean(recipient) || isEditing} className={`contacts-master ${hasActivePane ? 'contacts-master--inactive' : ''}`}>
          <div className="flex-1 overflow-hidden">
            <ContactList
              sources={sources}
              contacts={contacts}
              selectedId={displayedContact?.id}
              onSelect={(row) => { handleSelectContact(groups.find(group => group.contact === row)?.members[0] ?? row); }}
              filter={filter}
              onFilterChange={setFilter}
              loading={contactsQuery.isFetching}
            />
          </div>
        </div>

        <div className={`contacts-detail-pane ${hasActivePane ? 'contacts-detail-pane--active' : ''}`}>
          {editors.items.map(({ id, data, operation }) => (
            <div key={id} className={operation ? 'hidden' : 'contents'} inert={Boolean(operation)}>
              <Suspense fallback={<div className="p-6">{t('common.loading', 'Loading…')}</div>}>
                <ContactMailComposer to={data} close={() => { editors.close(id); }}
                  background={Boolean(operation)} onOperation={status => { editors.update(id, status); }} />
              </Suspense>
            </div>
          ))}
          {recipient ? null : isEditing
            ? (
                <ContactForm
                  contact={isCreating ? null : selectedContact}
                  onSave={handleSave}
                  onCancel={handleCancel}
                  onBack={handleCancel}
                  contactAccounts={integrationCatalog.accounts}
                />
              )
            : selectedContact
              ? (
                  <ContactDetail
                    contact={displayedContact}
                    compose={isEnabled('mail') ? to => { editors.open(to); } : undefined}
                    members={selectedGroup?.members}
                    onEdit={(original) => {
                      setSelectedContact(original);
                      setIsEditing(true);
                    }}
                    onDelete={(contactId, number) => {
                      setDeleteModal({ contactId, number, isOpen: true });
                    }}
                    onBack={() => {
                      setSelectedContact(null);
                    }}
                  />
                )
              : (
                  <div className="h-full flex items-center justify-center p-10 text-center">
                    <div>
                      <div className="mb-3 inline-flex text-[var(--text-secondary)]">
                        <Users size={32} strokeWidth={1} className="text-[var(--text-secondary)]" />
                      </div>
                      <p className="text-sm text-[var(--text-secondary)]">
                        {t(
                          'contacts.select_hint',
                          'Select a contact to view details',
                        )}
                      </p>
                    </div>
                  </div>
                )}
        </div>
      </div>

      <ConfirmModal
        isOpen={deleteModal.isOpen}
        onClose={() => {
          setDeleteModal({ contactId: null, isOpen: false });
        }}
        onConfirm={executeDelete}
        title={[t('common.confirm_delete_records', 'Delete Records'),
          selectedGroup?.members.find(item => item.id === deleteModal.contactId)?.source, deleteModal.number,
        ].filter(Boolean).join(' · ')}
        message={t(
          'common.confirm_delete',
          'Are you sure you want to delete this record? This action cannot be undone.',
        )}
        confirmText={t('common.delete', 'Delete')}
        cancelText={t('common.cancel', 'Cancel')}
      />
    </div>
  );
}
