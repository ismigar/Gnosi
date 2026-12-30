import type { Contact, ContactQuery } from '../../shared/api/contacts';
import { contactFieldItems, contactTags, type ContactMultiField } from './components/contactFormModel';

const single = { emails: 'email', phones: 'phone', addresses: 'address' } as const;
const normalize = (value: string) => value.trim().toLowerCase();
const phoneKey = (value: string) => value.replace(/[\s().-]/g, '').replace(/^00/, '+');

function key(field: ContactMultiField, value: string) {
  return field === 'phones' ? phoneKey(value) : normalize(value);
}

function fields(contact: Contact, field: ContactMultiField) {
  const values = contactFieldItems(contact[field]);
  const primary = contact[single[field]];
  if (primary && !values.some(item => key(field, item.value) === key(field, primary))) {
    values.push({ value: primary, label: '' });
  }
  return values.filter(({ value }) => value.trim() &&
    (field !== 'emails' || normalize(value) !== 'no-email@placeholder.local'));
}

function labelId(item: { label: string; customLabel?: string }) {
  return item.label === 'other' && item.customLabel ? 'custom:' + item.customLabel : item.label;
}

export function originalFields(item: Contact, field: ContactMultiField) {
  const values = fields(item, field);
  return [...new Map(values.map(value => [JSON.stringify([key(field, value.value), labelId(value)]), value])).values()];
}

function combined(items: Contact[], field: ContactMultiField) {
  const unique = new Map<string, { value: string; label: string; customLabel?: string }>();
  for (const item of items.flatMap(contact => fields(contact, field))) {
    const id = key(field, item.value);
    const previous = unique.get(id);
    if (!previous?.label) unique.set(id, { ...item });
    else if (item.label && labelId(previous) !== labelId(item)) {
      unique.set(id, { value: previous.value, label: '—' });
    }
  }
  return [...unique.values()].map(item => ({ ...item, label: item.label || '—' }));
}

function identifiers(contact: Contact) {
  const emails = fields(contact, 'emails').map(item => normalize(item.value))
    .filter(email => /^[^@\s]+@[^@\s]+$/.test(email));
  const name = normalize(contact.name);
  const phones = !name || name === 'unknown' ? [] : fields(contact, 'phones')
    .map(item => phoneKey(item.value)).filter(phone => /^\+?\d{7,15}$/.test(phone))
    .map(phone => JSON.stringify([name, phone]));
  return [...emails, ...phones].map(id => JSON.stringify([contact.workspace_id, id]));
}

function display(items: Contact[]): Contact {
  const first = items[0];
  if (!first) throw new Error('Empty contact group');
  if (items.length === 1) return first;
  const emails = combined(items, 'emails');
  const phones = combined(items, 'phones');
  const addresses = combined(items, 'addresses');
  const pick = (field: 'company' | 'job_title' | 'photo_url' | 'notes') =>
    items.find(item => item[field]?.trim())?.[field] ?? null;
  return {
    ...first, emails, phones, addresses,
    email: emails[0]?.value ?? '', phone: phones[0]?.value ?? null, address: addresses[0]?.value ?? null,
    company: pick('company'), job_title: pick('job_title'), photo_url: pick('photo_url'), notes: pick('notes'),
    tags: [...new Set(items.flatMap(item => contactTags(item.tags)))],
  };
}

export function groupContacts(contacts: Contact[]) {
  const buckets = new Map<string, Contact[]>();
  const keys = new Map<Contact, string[]>();
  for (const contact of contacts) {
    const ids = identifiers(contact);
    keys.set(contact, ids);
    for (const id of ids) {
      if (!buckets.has(id)) buckets.set(id, []);
      buckets.get(id)?.push(contact);
    }
  }
  const visited = new Set<Contact>();
  const groups = new Map<Contact, Contact[]>();
  for (const contact of contacts) {
    if (visited.has(contact)) continue;
    const members = [contact];
    visited.add(contact);
    for (const member of members) {
      for (const id of keys.get(member) ?? []) {
        for (const match of buckets.get(id) ?? []) {
          if (!visited.has(match)) {
            visited.add(match);
            members.push(match);
          }
        }
        buckets.delete(id);
      }
    }
    // A chain reaching two records in one account is ambiguous. Keep all visible.
    if (new Set(members.map(item => normalize(item.source))).size === members.length) {
      groups.set(contact, members);
    } else {
      for (const member of members) groups.set(member, [member]);
    }
  }
  return contacts.flatMap(contact => {
    const members = groups.get(contact);
    return members ? [{ members, contact: display(members) }] : [];
  });
}

export function matchesFilter(members: Contact[], filter: ContactQuery) {
  const query = normalize(filter.search ?? '');
  const digits = phoneKey(query);
  return (!filter.source || members.some(item => item.source === filter.source)) &&
    (!filter.type || members.some(item => item.type === filter.type)) &&
    (!query || members.some(item => [item.name, item.company, item.job_title, ...contactTags(item.tags), ...fields(item, 'emails').map(field => field.value)]
      .some(value => value && normalize(value).includes(query)) || (digits && fields(item, 'phones').some(phone => phoneKey(phone.value).includes(digits)))));
}

export function differences(members: Contact[]) {
  const columns = ['name', 'company', 'job_title', 'type', 'notes', 'photo_url', 'emails', 'phones', 'addresses'] as const;
  return columns.filter(column => {
    if (column === 'emails' || column === 'phones' || column === 'addresses') {
      const labels = new Map<string, string>();
      for (const entry of members.flatMap(item => originalFields(item, column))) {
        if (!entry.label) continue;
        const id = key(column, entry.value);
        if (labels.has(id) && labels.get(id) !== labelId(entry)) return true;
        labels.set(id, labelId(entry));
      }
    }
    const values = members.map(item => {
      if (column === 'emails' || column === 'phones' || column === 'addresses') {
        return combined([item], column).map(field => key(column, field.value)).sort().join('\n');
      }
      return item[column]?.trim();
    });
    return new Set(values.filter(Boolean)).size > 1;
  });
}
