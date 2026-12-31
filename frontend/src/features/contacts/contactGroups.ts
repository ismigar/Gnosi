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

function identityName(item: Contact) {
  const name = normalize(item.name);
  if (!name || name === 'unknown' || name.includes('@')) return '';
  const words = name.normalize('NFD').replace(/\p{M}/gu, '').match(/[\p{L}\p{N}]+/gu);
  return words?.sort().join(' ') || name;
}

// Check all linked cards before joining aliases. A shorter name can be a
// subset of a longer one, but may not bridge two incompatible full names.
function compatibleNames(members: Contact[]) {
  const names = [...new Set(members.map(identityName).filter(Boolean))]
    .map(name => name.split(' ')).sort((a, b) => a.length - b.length);
  return names.every((words, index) => {
    const next = names[index + 1];
    return !next || words.every(word => next.includes(word));
  });
}

function identifiers(item: Contact, separateNames: boolean) {
  const scope = [item.workspace_id, separateNames ? identityName(item) : ''];
  const emails = fields(item, 'emails').map(entry => normalize(entry.value))
    .filter(email => /^[^@\s]+@[^@\s]+$/.test(email))
    .map(email => JSON.stringify([...scope, 'email', email]));
  const name = normalize(item.name);
  const phones = !name || name === 'unknown' ? [] : fields(item, 'phones')
    .map(entry => phoneKey(entry.value)).filter(phone => /^\+?\d{7,15}$/.test(phone))
    .map(phone => JSON.stringify([...scope, 'phone', name, phone]));
  return [...emails, ...phones];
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

function connectedCards(contacts: Contact[], separateNames: boolean) {
  const buckets = new Map<string, Contact[]>();
  const keys = new Map(contacts.map(item => [item, identifiers(item, separateNames)]));
  for (const [contact, ids] of keys) {
    for (const id of ids) {
      if (!buckets.has(id)) buckets.set(id, []);
      buckets.get(id)?.push(contact);
    }
  }
  const visited = new Set<Contact>();
  const groups: Contact[][] = [];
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
    groups.push(members);
  }
  return groups;
}

export function groupContacts(contacts: Contact[]) {
  return connectedCards(contacts, false)
    .flatMap(members => members.length === 1 || compatibleNames(members)
      ? [members] : connectedCards(members, true))
    .map(members => ({ members, contact: display(members) }));
}

export function matchesFilter(members: Contact[], filter: ContactQuery) {
  const query = normalize(filter.search ?? '');
  const digits = phoneKey(query);
  return (!filter.source || members.some(item => item.source === filter.source)) &&
    (!filter.type || members.some(item => item.type === filter.type)) &&
    (!query || members.some(item => [item.name, item.company, item.job_title, ...contactTags(item.tags), ...fields(item, 'emails').map(field => field.value)]
      .some(value => value && normalize(value).includes(query)) || (digits && fields(item, 'phones').some(phone => phoneKey(phone.value).includes(digits)))));
}

export function bySource(members: Contact[]) {
  const sources = new Map<string, Contact[]>();
  for (const member of members) {
    const id = normalize(member.source);
    if (!sources.has(id)) sources.set(id, []);
    sources.get(id)?.push(member);
  }
  return [...sources.values()].map(items => items.sort((a, b) => a.id.localeCompare(b.id)));
}

const multiFields = ['emails', 'phones', 'addresses'] as const;

export function differences(members: Contact[]) {
  const columns = ['name', 'company', 'job_title', 'type', 'notes', 'photo_url', ...multiFields] as const;
  const data = columns.filter(column => {
    const values = members.map(item => {
      if (column === 'emails' || column === 'phones' || column === 'addresses') {
        return combined([item], column).map(field => key(column, field.value)).sort().join('\n');
      }
      return item[column]?.trim();
    });
    return new Set(values.filter(Boolean)).size > 1;
  });
  const labels = new Map<ContactMultiField, Set<string>>();
  for (const field of multiFields) {
    const seen = new Map<string, string>();
    for (const item of members) {
      for (const entry of originalFields(item, field)) {
        if (!entry.label) continue;
        const id = key(field, entry.value);
        if (seen.has(id) && seen.get(id) !== labelId(entry)) {
          if (!labels.has(field)) labels.set(field, new Set());
          labels.get(field)?.add(id);
        }
        seen.set(id, labelId(entry));
      }
    }
  }
  return {
    data,
    labelFields: [...labels.keys()],
    labelEntries: (item: Contact, field: ContactMultiField) => originalFields(item, field)
      .filter(entry => entry.label && labels.get(field)?.has(key(field, entry.value))),
  };
}
