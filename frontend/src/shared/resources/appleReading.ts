import type { AppleReading } from '../api/apple-books';

function record(value: unknown): value is Record<string, unknown> {
    return typeof value === 'object' && value !== null;
}

export function valid(value: unknown): value is AppleReading {
    return record(value) && typeof value.asset === 'string'
        && (value.progress === null || (typeof value.progress === 'number' && value.progress >= 0 && value.progress <= 1))
        && (value.finished === null || typeof value.finished === 'boolean')
        && (value.annotations === null || (Array.isArray(value.annotations) && value.annotations.every((item: unknown) =>
            record(item) && typeof item.key === 'string' && typeof item.note === 'string'
                && typeof item.quote === 'string' && typeof item.location === 'string')));
}

export function readerFile(value: unknown): value is string {
    return typeof value === 'string' && /^\/api\/vault\/(library|assets)\/[^?#]+\.(pdf|epub)$/iu.test(value)
        && !/(?:^|\/)(?:\.|%2e){1,2}(?:\/|$)|\\|%2f|%5c/iu.test(value);
}
