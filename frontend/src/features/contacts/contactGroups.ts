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
  if (primary) values.push({ value: primary, label: 'other' });
  return values.filter(({ value }) => value.trim() &&
    (field !== 'emails' || normalize(value) !== 'no-email@placeholder.local'));
}

function combined(items: Contact[], field: ContactMultiField) {
  const seen = new Set<string>();
  return items.flatMap(item => fields(item, field)).flatMap(item => {
    const id = key(field, item.value);
    if (seen.has(id)) return [];
    seen.add(id);
    return [{ ...item }];
  });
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
  return (!filter.type || members.some(item => item.type === filter.type)) &&
    (!query || members.some(item => [item.name, item.company, ...fields(item, 'emails').map(field => field.value)]
      .some(value => value && normalize(value).includes(query))));
}

export function differences(members: Contact[]) {
  const columns = ['name', 'company', 'job_title', 'type', 'notes', 'photo_url', 'emails', 'phones', 'addresses'] as const;
  return columns.filter(column => {
    const values = members.map(item => {
      if (column === 'emails' || column === 'phones' || column === 'addresses') {
        return combined([item], column).map(field => key(column, field.value)).sort().join('\n');
      }
      return item[column]?.trim();
    });
    return new Set(values.filter(Boolean)).size > 1;
  });
}

export function originalValues(item: Contact, field: ReturnType<typeof differences>[number]) {
  if (field === 'emails' || field === 'phones' || field === 'addresses') {
    return combined([item], field).map(value => value.value).join('\n');
  }
  return item[field];
}
