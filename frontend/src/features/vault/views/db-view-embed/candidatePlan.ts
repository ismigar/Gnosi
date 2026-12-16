import type { CandidateClauses } from '../../../../shared/api/vaults';
import type { FilterNode } from '../../../../shared/filtering/vaultFilters';
import { isFilterGroup } from './decode';

// Only send necessary conditions. An unsupported AND term can be left to the
// client; dropping one OR alternative would incorrectly exclude valid rows.
export function candidatePlan(node: FilterNode, pageId: string | null): CandidateClauses {
    if (!node) return [];
    if (isFilterGroup(node)) {
        const children = node.rules.map(rule => candidatePlan(rule, pageId));
        if (node.conjunction?.toLowerCase() !== 'or') return children.flat().slice(0, 8);
        if (!children.length || children.some(child => child.length !== 1)) return [];
        const options = children.flat(2);
        return options.length <= 8 ? [options] : [];
    }
    const { field, operator, periodPart } = node;
    if (!field || field.length > 160 || periodPart || field in Object.prototype) return [];
    if (operator === 'is_empty' || operator === 'is_not_empty') return [[{ field, operator, value: '' }]];
    if (operator !== 'equals' && operator !== 'contains' && operator !== 'not_equals' && operator !== 'not_contains') return [];
    const value = node.value === 'this' ? pageId : node.value;
    if (typeof value !== 'string' || !value || value.length > 512 || value.includes('%')
        || /^(?:\/|today$|true$|false$|-?\d{4,}-\d{2}-\d{2}$)/i.test(value)) return [];
    return [[{ field, operator, value }]];
}

// A cached conjunction also covers a query that adds restrictions to it.
export function covers(available: CandidateClauses, requested: CandidateClauses) {
    return available.every(clause => requested.some(other => JSON.stringify(other) === JSON.stringify(clause)));
}
