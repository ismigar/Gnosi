import { describe, expect, it } from 'vitest';
import { candidatePlan, covers } from './candidatePlan';

describe('safe embedded view prefilters', () => {
    const relation = { field: 'Font', operator: 'equals', value: 'this' };
    const title = { field: 'title', operator: 'contains', value: 'Notes' };
    const wildcard = { ...title, value: 'N%tes' };
    it('resolves this and only drops unsupported conditions when necessary conditions remain', () => {
        expect(candidatePlan({ conjunction: 'and', rules: [relation, wildcard] }, 'book')).toEqual([
            [{ ...relation, value: 'book' }],
        ]);
        expect(candidatePlan({ conjunction: 'or', rules: [relation, wildcard] }, 'book')).toEqual([]);
        expect(candidatePlan({ conjunction: 'or', rules: [relation, title] }, 'book')).toEqual([
            [{ ...relation, value: 'book' }, title],
        ]);
    });
    it('reuses supersets but never a previous narrower selection after clearing or changing a filter', () => {
        const one = candidatePlan(relation, 'book');
        const both = candidatePlan({ conjunction: 'and', rules: [relation, title] }, 'book');
        expect(covers(one, both)).toBe(true);
        expect(covers(both, one)).toBe(false);
        expect(covers(one, candidatePlan(relation, 'other'))).toBe(false);
        expect(covers(one, [])).toBe(false);
        expect(covers([], both)).toBe(true);
    });
});
