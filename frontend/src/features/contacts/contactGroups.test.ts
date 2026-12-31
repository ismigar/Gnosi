import { expect, it } from 'vitest';
import type { Contact } from '../../shared/api/contacts';
import { differences, groupContacts, matchesFilter } from './contactGroups';

function record(id: string, data: Partial<Contact> = {}): Contact {
  return {
    id, source: id, workspace_id: 'main', name: 'Joan Sala', email: 'no-email@placeholder.local',
    type: 'personal', company: null, job_title: null, notes: null, tags: [], photo_url: null,
    emails: [], phones: [], addresses: [], address: null, phone: null, created_at: null,
    updated_at: null, last_synced_at: null, apple_resource_id: null, google_resource_name: null, ...data,
  };
}

it('keeps namesakes, shared switchboards, workspaces separate while grouping duplicates from one or more accounts', () => {
  const a = record('a', { phone: '123456789' });
  const b = record('b', { phone: '123456789', name: 'Maria Sala' });
  expect(groupContacts([a, b, record('c'), { ...a, workspace_id: 'other', id: 'd', source: 'd' }])).toHaveLength(4);
  expect(groupContacts([a, { ...a, id: 'x' }, { ...a, id: 'y', source: 'y' }])).toHaveLength(1);
});

it('links secondary emails and formatted phones, retaining complementary data and differences through filtering', () => {
  const items = [
    record('a', { email: 'joan@example.org', tags: ['Sport'], company: 'A' }),
    record('b', { emails: [{ value: 'JOAN@example.org' }], phone: '+34 600-123-456', company: 'B' }),
    record('c', { email: 'c@example.org', phones: [{ value: '0034600123456' }], address: 'Plaça Major', tags: ['Sport', 'Art'], type: 'b2b' }),
  ];
  const groups = groupContacts(items);
  expect(groups).toHaveLength(1);
  const [group] = groups;
  if (!group) throw new Error('Missing group');
  const { members, contact } = group;
  expect(contact.emails).toHaveLength(2);
  expect(contact.phones).toHaveLength(1);
  expect(contact.tags).toEqual(['Sport', 'Art']);
  expect(contact.address).toBe('Plaça Major');
  expect(differences(members).data).toEqual(['company', 'type', 'emails']);
  expect(matchesFilter(members, { type: 'b2b', search: 'example.org' })).toBe(true);
  expect(matchesFilter(members, { search: 'absent' })).toBe(false);
  expect(items[0]?.address).toBeNull();
});

it('retains per-source labels for one number, email and address', () => {
  const members = ['home', 'work'].map(label => record(label, {
    phones: [{ label, value: '123456789' }],
    emails: [{ label, value: 'ada@example.org' }],
    addresses: [{ label: 'other', customLabel: label, value: 'Main Road' }],
  }));
  expect(groupContacts(members)[0]?.contact.phones).toHaveLength(1);
  expect(differences(members).data).toEqual([]);
  expect(differences(members).labelFields).toEqual(['emails', 'phones', 'addresses']);
  expect(matchesFilter(members, { source: 'work', search: '123 456' })).toBe(true);
  expect(matchesFilter(members, { source: 'other' })).toBe(false);
});

it('separates distinct people sharing an inbox even with an unnamed card', () => {
  const people = ['Aina Pons', 'Aina Pons', 'Marc Pons', 'Unknown'].map((name, i) =>
    record(String(i), { name, email: 'family@example.test', source: 'one' }));
  expect(groupContacts(people).map(g => g.members.length)).toEqual([2, 1, 1]);
});

it('separates value differences from conflicting labels on the same number', () => {
  const members = [
    record('a', { phones: [{ label: 'work', value: '600 100 200' }, { label: 'home', value: '700000000' }] }),
    record('b', { source: 'a', phones: [{ label: 'home', value: '600100200' }] }),
  ];
  expect(groupContacts(members)).toHaveLength(1);
  const changes = differences(members);
  expect(changes.data).toEqual(['phones']);
  expect(changes.labelFields).toEqual(['phones']);
  expect(changes.labelEntries(members[0] ?? record('missing'), 'phones')).toEqual([{ label: 'work', value: '600 100 200' }]);
});

it('does not bridge different full names via a short or unnamed card with multiple emails', () => {
  for (const name of ['Unknown', 'Aina']) {
    const people = [
      record('a', { name: 'Aina Pons', email: 'a@example.test' }),
      record('b', { name, email: 'a@example.test', emails: [{ value: 'b@example.test' }] }),
      record('c', { name: 'Aina Martí', email: 'b@example.test' }),
    ];
    expect(groupContacts(people)).toHaveLength(3);
  }
});

it('keeps household members separate even with the same inbox and landline', () => {
  const people = ['Aina Pons', 'Marc Pons', 'Aina Martí', 'Aina Pons'].map((name, i) =>
    record(String(i), { name, email: 'family@example.test', phone: '931234567', source: 'one' }));
  expect(groupContacts(people).map(g => g.members.length)).toEqual([2, 1, 1]);
});

it('groups abbreviated or reordered names when all cards agree', () => {
  const people = ['Aina Pons', 'Pons Aina', 'Aina Pons Martí'].map((name, i) =>
    record(String(i), { name, email: 'aina@example.test', source: 'one' }));
  expect(groupContacts(people)).toHaveLength(1);
});
