import { importLiteratureWorks } from '../../../shared/api/literature';
import { fetchReferenceTable } from '../../../shared/api/literature-resources';
import { currentRequestContext, type RequestContext } from '../../../shared/api/request-context';
import { uploadVaultCover } from '../../../shared/api/vault-icons';
import { uploadVaultInsertFile } from '../../../shared/api/vault-content';
import { fetchVaultPage, fetchVaultTables, patchVaultPage, type VaultPage } from '../../../shared/api/vaults';
import { referenceFieldName } from '../../../shared/citations/referenceFieldNames';
import { canonicalStorageFolder, fileTargetKey, filenameFromTarget, interpolateNamePattern, parseFileEntries } from '../../../shared/resources/fileResource';
import {
  buildSchemaFromTableProperties, getFieldConfig, getMetaValue, resolveFieldRef, type TableProperty,
} from '../../../shared/records/model/schemaUtils';
import type { LiteratureWorkView } from './literatureTypes';

const MAX_PDF_BYTES = 50 * 1024 * 1024;
type Failure = 'invalid' | 'size' | 'target' | 'context' | 'unavailable';

export class LiteraturePdfError extends Error {
  constructor(readonly code: Failure) { super(code); }
}

export function reportedPdfUrl(work: Pick<LiteratureWorkView, 'locations'>): string | undefined {
  for (const location of work.locations ?? []) {
    if (location.is_oa === false || !location.pdf_url) continue;
    try {
      const url = new URL(location.pdf_url);
      const host = url.hostname.toLowerCase().replace(/\.$/u, '');
      // These links come from providers. Open only explicit public-looking HTTPS
      // hosts in the user's browser; never fetch them with Vault credentials.
      if (url.protocol === 'https:' && !url.port && !url.username && !url.password
        && /^[a-z0-9][a-z0-9.-]*\.[a-z][a-z0-9-]+$/u.test(host)
        && !/\.(?:localhost|local|internal|lan|home|test|invalid)$/u.test(host)) return url.href;
    } catch { /* Invalid metadata is not a link. */ }
  }
  return undefined;
}

function isTableProperty(value: unknown): value is TableProperty & { name: string; type: string } {
  return typeof value === 'object' && value !== null && 'name' in value
    && typeof value.name === 'string' && 'type' in value && typeof value.type === 'string';
}

export function assertLiteraturePdfScope(expected: RequestContext) {
  const active = currentRequestContext();
  if (expected.vaultId !== active.vaultId || expected.workspaceId !== active.workspaceId
    || expected.userId !== active.userId || expected.userEmail !== active.userEmail) {
    throw new LiteraturePdfError('context');
  }
}

function fileValues(value: unknown): readonly string[] {
  if (value === undefined || value === null || value === '') return [];
  if (typeof value === 'string') return [value];
  if (Array.isArray(value) && value.every((item) => typeof item === 'string')) return value;
  // Do not replace an unfamiliar representation of an existing attachment.
  throw new LiteraturePdfError('target');
}

async function assertPdf(file: File) {
  if (file.size > MAX_PDF_BYTES) throw new LiteraturePdfError('size');
  const bytes = new Uint8Array(await file.slice(0, 5).arrayBuffer());
  if (String.fromCharCode(...bytes) !== '%PDF-' || !/\.pdf$/iu.test(file.name)) {
    throw new LiteraturePdfError('invalid');
  }
}

async function findTarget(scope: RequestContext) {
  const { table_id: tableId } = await fetchReferenceTable();
  assertLiteraturePdfScope(scope);
  if (!tableId) throw new LiteraturePdfError('target');
  const tables = await fetchVaultTables(undefined, undefined, scope);
  const target = tables.find((table) => table.id === tableId);
  const properties = Array.isArray(target?.properties) ? target.properties.filter(isTableProperty) : [];
  const files = properties.filter((property) => property.type === 'files');
  const field = files.find((property) => referenceFieldName(property.name) === 'Arxiu/s') ?? files[0];
  if (!field) throw new LiteraturePdfError('target');
  const schema = buildSchemaFromTableProperties(properties);
  const config = getFieldConfig(schema, field.name);
  const storageFolder = canonicalStorageFolder(config.storage_folder || 'assets');
  if (config.file_mode === 'link' || !['assets', 'library'].includes(storageFolder)) {
    throw new LiteraturePdfError('target');
  }
  return { tableId, field: field.name, schema, config, storageFolder };
}

async function findResource(work: LiteratureWorkView) {
  if (work.resource_id) return work.resource_id;
  const result = await importLiteratureWorks([work]);
  return [...result.imported, ...result.existing].find(({ work_id }) => work_id === work.id)?.resource_id
    ?? (result.resource_ids.length === 1 ? result.resource_ids[0] : undefined);
}

function checkPageTable(page: VaultPage, tableId: string) {
  if ((page.resolved_table_id ?? page.metadata.table_id ?? page.metadata.database_table_id) !== tableId
      || !page.etag || page.metadata.is_template) throw new LiteraturePdfError('target');
}

function hasPdf(value: unknown): boolean {
  return parseFileEntries(value).some(({ target }) => /\.pdf$/iu.test(filenameFromTarget(target)));
}

export function literaturePdfFilename(title: string): string {
  const clean = title.replace(/[^\p{L}\p{N} ._-]/gu, '_').trim().replace(/^[. ]+|[. ]+$/gu, '').slice(0, 115).trim();
  return `${clean || 'article'}.pdf`;
}

export async function attachLiteraturePdf(
  work: LiteratureWorkView,
  loadFile: () => Promise<File>,
): Promise<{ id: string; alreadyAttached: boolean }> {
  const scope = currentRequestContext();
  const target = await findTarget(scope);
  assertLiteraturePdfScope(scope);
  if (work.resource_id) {
    const existing = await fetchVaultPage(work.resource_id, undefined, scope);
    assertLiteraturePdfScope(scope);
    checkPageTable(existing, target.tableId);
    if (hasPdf(getMetaValue(existing, target.schema, target.field))) {
      return { id: work.resource_id, alreadyAttached: true };
    }
  }
  const file = await loadFile();
  await assertPdf(file);
  assertLiteraturePdfScope(scope);
  const pageId = await findResource(work);
  if (!pageId) throw new LiteraturePdfError('target');
  assertLiteraturePdfScope(scope);
  const page = await fetchVaultPage(pageId, undefined, scope);
  checkPageTable(page, target.tableId);
  const current = getMetaValue(page, target.schema, target.field);
  if (hasPdf(current)) return { id: pageId, alreadyAttached: true };
  fileValues(current);
  assertLiteraturePdfScope(scope);
  const uploaded = await uploadVaultInsertFile(file, {
    propertyName: target.field, tableId: target.tableId, storageFolder: target.storageFolder,
    targetName: typeof target.config.name_pattern === 'string'
      ? interpolateNamePattern(target.config.name_pattern, page.metadata) : '',
  });
  assertLiteraturePdfScope(scope);
  let cover: string | undefined;
  if (!page.metadata.cover) {
    try {
      const { createPdfCover } = await import('../../../shared/resources/pdfCover');
      const coverFile = await createPdfCover(file);
      assertLiteraturePdfScope(scope);
      cover = (await uploadVaultCover(coverFile)).path;
    } catch { /* Cover generation must not prevent attaching the PDF. */ }
  }
  assertLiteraturePdfScope(scope);
  // Re-read after the upload, then patch only the attachment field under its
  // ETag so an edit made elsewhere cannot discard an existing attachment.
  const fresh = await fetchVaultPage(pageId, undefined, scope);
  checkPageTable(fresh, target.tableId);
  const latest = getMetaValue(fresh, target.schema, target.field);
  if (hasPdf(latest)) return { id: pageId, alreadyAttached: true };
  const past = fileValues(latest);
  const path = uploaded.url || uploaded.path;
  if (!past.some((entry) => fileTargetKey(entry) === fileTargetKey(path))) {
    const key = resolveFieldRef(target.schema, target.field).id ?? target.field;
    await patchVaultPage(pageId, {
      expected_etag: fresh.etag,
      metadata: {
        [key]: past.length ? [...past, path] : path,
        ...(cover && !fresh.metadata.cover ? { cover } : {}),
      },
    }, { context: scope, allowLocalSession: true });
  }
  return { id: pageId, alreadyAttached: false };
}

/** Attach an acquired, user-selected book without replacing any existing format. */
export async function validateBookFile(file: File) {
  if (file.size > MAX_PDF_BYTES) throw new LiteraturePdfError('size');
  const epub = /\.epub$/iu.test(file.name);
  if (epub) {
    const header = new Uint8Array(await file.slice(0, 64).arrayBuffer());
    if (header[0] !== 80 || header[1] !== 75 || !new TextDecoder().decode(header).includes('application/epub+zip')) {
      throw new LiteraturePdfError('invalid');
    }
  } else await assertPdf(file);
  return epub;
}

export async function attachBookFile(scope: RequestContext, table: string, pageId: string, file: File,
  checkpoint?: { uploaded?: string; beforeUpload?: () => Promise<void>; save: (path: string) => Promise<void> }) {
  assertLiteraturePdfScope(scope);
  const epub = await validateBookFile(file);
  assertLiteraturePdfScope(scope);
  const target = await findTarget(scope);
  if (target.tableId !== table) throw new LiteraturePdfError('target');
  const load = async () => {
    const page = await fetchVaultPage(pageId, undefined, scope);
    assertLiteraturePdfScope(scope);
    checkPageTable(page, table);
    const value = getMetaValue(page, target.schema, target.field);
    const exists = parseFileEntries(value).some(({ target: path }) =>
      filenameFromTarget(path).toLowerCase().endsWith(epub ? '.epub' : '.pdf'));
    return { page, paths: fileValues(value), exists };
  };
  const initial = await load();
  if (initial.exists) return false;
  let path = checkpoint?.uploaded;
  if (!path) {
    await checkpoint?.beforeUpload?.();
    assertLiteraturePdfScope(scope);
    const uploaded = await uploadVaultInsertFile(file, {
      propertyName: target.field, tableId: table, storageFolder: target.storageFolder,
      targetName: typeof target.config.name_pattern === 'string'
        ? interpolateNamePattern(target.config.name_pattern, {
          ...initial.page.metadata,
          Autoria: initial.page.metadata.Autoria || initial.page.metadata.Authors || initial.page.metadata['Autoría'],
        }).replace(/[#?%]/gu, ' ').replace(/\s+/gu, ' ').trim() : '',
    });
    path = uploaded.url || uploaded.path;
    await checkpoint?.save(path);
  }
  assertLiteraturePdfScope(scope);
  const { page, paths, exists } = await load();
  if (exists) return false;
  const field = resolveFieldRef(target.schema, target.field).id ?? target.field;
  await patchVaultPage(pageId, { expected_etag: page.etag, metadata: { [field]: paths.length ? [...paths, path] : path } },
    { context: scope, allowLocalSession: true });
  return true;
}
