export type StoredUrls = string | string[];

export function readUrlField(value: unknown): string[] {
    const values: readonly unknown[] = Array.isArray(value) ? value : [value];
    return [...new Set(values.flatMap(item => typeof item === 'string' && item.trim() ? [item.trim()] : []))];
}

export function storeUrlField(links: string[]): StoredUrls {
    return links.length > 1 ? links : (links[0] ?? '');
}
