import type { ReactNode } from 'react';
import { authorFullName } from '../../properties/autoriaUtils';
import { displayString, isRecord } from './fieldConfig';
import type { TableCell } from './types';

/** Date's legacy ToPrimitive path, including numbers/null and imported values. */
export function metadataDate(value: unknown): Date {
  const result: unknown = Reflect.construct(Date, [value]);
  if (!(result instanceof Date)) throw new TypeError('Invalid date constructor');
  return result;
}

// A view can receive imported values before its column schema. Only expose
// human-readable labels here, never serialize arbitrary metadata into the UI.
function objectLabel(record: Record<string, unknown>): string {
  const part = (key: string) => typeof record[key] === 'string' ? record[key].trim() : '';
  return authorFullName({ nom: part('nom'), cognom1: part('cognom1'), cognom2: part('cognom2') })
    || part('label') || part('title') || part('name') || part('filename') || part('alt') || '—';
}

function hasRecord(value: unknown): boolean {
  return Array.isArray(value) ? value.some(hasRecord) : isRecord(value);
}

function listLabel(value: unknown): string {
  if (Array.isArray(value)) return value.map(listLabel).filter(Boolean).join(', ');
  return isRecord(value) ? objectLabel(value) : tableText(value);
}

export function cellNode(value: unknown): ReactNode {
  if (value === null || value === undefined || typeof value === 'string' || typeof value === 'number' || typeof value === 'bigint' || typeof value === 'boolean') return value;
  if (Array.isArray(value)) {
    const values: readonly unknown[] = value;
    return values.some(hasRecord) ? listLabel(values) : values.map(cellNode);
  }
  if (isRecord(value)) return objectLabel(value);
  throw new TypeError('Objects are not valid as a table cell child');
}

export function tableCell(value: { rowId?: unknown; field?: unknown; } | null): TableCell | null {
  return value && typeof value.rowId === 'string' && typeof value.field === 'string' ? { rowId: value.rowId, field: value.field } : null;
}

export function tableText(value: unknown): string { return displayString(value ?? ''); }

export function tableClipboard(): Partial<Pick<Clipboard, 'readText' | 'writeText'>> | undefined {
  return navigator.clipboard;
}
