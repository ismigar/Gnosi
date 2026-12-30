import { describe, expect, it } from 'vitest';

import { completedLink } from './mailAutoLink';

describe('completed mail links', () => {
    it.each([
        ['Hola <jo+tag@example.cat>,', 'jo+tag@example.cat', 'mailto:jo+tag@example.cat'],
        ['🗓 (https://example.net/wiki/A_(B)).', 'https://example.net/wiki/A_(B)', 'https://example.net/wiki/A_(B)'],
        ['www.example.com', 'www.example.com', 'https://www.example.com'],
        ['exemple.cat/ara?x=3', 'exemple.cat/ara?x=3', 'https://exemple.cat/ara?x=3'],
    ])('keeps the original label and excludes surrounding punctuation in %s', (before, label, href) => {
        expect(completedLink(before)).toEqual({ start: before.indexOf(label), label, href });
    });

    it.each(['a@b', 'hola', 'a@b@c.cat', 'javascript:example.com', 'https://', 'https://me:password@example.org', 'no..domini.cat'])(
        'leaves incomplete or unsafe text alone (%s)', before => {
            expect(completedLink(before)).toBeNull();
        },
    );
});
