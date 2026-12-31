import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { VaultViewBodyProps } from '../views/VaultViewBody';
import { fetchBrainTableStatus } from '../../../shared/api/brain';
import { fetchReferenceTable } from '../../../shared/api/literature-resources';
import { renderController } from './__tests__/controller-support';
import * as vault from '../../../shared/api/vaults';
import { installApiDefaults, PAGE, PAGE_ID } from './test-support';
import { TablePane } from './TablePane';

const probe = vi.hoisted(() => vi.fn<(props: VaultViewBodyProps) => void>());
vi.mock('../views/VaultViewBody', () => ({
  VaultViewBody: (props: VaultViewBodyProps) => { probe(props); return <div>Real dashboard boundary</div>; },
}));
const header = vi.hoisted(() => vi.fn<(props: { brainTableId?: string; onReferencesImported: () => unknown }) => void>());
vi.mock('../views/VaultViewsHeader', () => ({
  VaultViewsHeader: (props: Parameters<typeof header>[0]) => { header(props); return null; },
}));
vi.mock('../views/VaultGraph', () => ({ VaultGraph: () => null }));
vi.mock('../../../shared/api/vaults');
vi.mock('../../../shared/api/vault-views');
vi.mock('../../../shared/api/brain');
vi.mock('../../../shared/api/literature-resources');
vi.mock('../../../shared/api/resource-processing');

let harness: Awaited<ReturnType<typeof renderController>> | undefined;
beforeEach(() => {
  vi.clearAllMocks();
  installApiDefaults();
  vi.mocked(fetchBrainTableStatus).mockRejectedValue(new Error('disabled fixture'));
  vi.mocked(fetchReferenceTable).mockRejectedValue(new Error('disabled fixture'));
});
afterEach(async () => { await harness?.unmount(); });

describe('dashboard to view data preservation', () => {
  it.each(['inline', 'tab', 'split'] as const)('searches beyond nested view filters without changing the saved view in %s mode', async mode => {
    harness = await renderController('table/table/view/main', controller => <TablePane dashboard={controller} tableId="table" mode={mode} />);
    const filterTree = { conjunction: 'and', rules: [{ field: 'status', operator: 'equals', value: 'Open' }] };
    const pages = [
      { ...PAGE, id: 'open', title: 'Open record', metadata: { table_id: 'table', status: 'Open' } },
      { ...PAGE, id: 'closed', title: 'Target record', metadata: { table_id: 'table', status: 'Closed' } },
    ];
    vi.mocked(vault.fetchTableCandidates).mockResolvedValue({ table_id: 'table', pages, templates: [], raw_count: 2, visible_count: 2 });
    await harness.run(controller => {
      controller.setRegistry(previous => ({ ...previous, views: [{ id: 'filtered', name: 'Filtered', table_id: 'table', type: 'table', filterTree }] }));
      controller.setActiveViewId('filtered');
      controller.setSearchTerm('Target');
      return controller.fetchPagesByTable('table');
    });
    expect(harness.container.textContent).toContain('No matches in this view. Its filters still apply.');
    await harness.run(controller => { controller.setSearchScope('table'); });
    expect(probe.mock.lastCall?.[0]?.activeView?.filterTree).toBeUndefined();
    expect(probe.mock.lastCall?.[0]?.notes).toEqual(pages);
    expect(harness.current.registry.views.find(view => view.id === 'filtered')?.filterTree).toEqual(filterTree);
    await harness.run(controller => { controller.setSearchTerm(''); });
    expect(harness.current.searchScope).toBe('view');
    expect(probe.mock.lastCall?.[0]?.activeView?.filterTree).toEqual(filterTree);
  });
  it.each(['inline', 'tab', 'split'] as const)('preserves original rows and opaque metadata in %s mode', async mode => {
    harness = await renderController('table/table/view/main', controller => (
      <TablePane dashboard={controller} tableId="table" mode={mode} />
    ));
    const cycle: Record<string, unknown> = {};
    cycle.self = cycle;
    const attachment = new Blob(['fixture']);
    const handler = () => 'extension';
    const metadata = { table_id: 'table', attachment, cycle, handler, status: 'Open' };
    const page = { ...PAGE, id: PAGE_ID, title: 'Preserved', metadata, extension: new Map([['plugin', 1]]) };
    const pages = [page];
    vi.mocked(vault.fetchTableCandidates).mockResolvedValue({ table_id: 'table', pages, templates: [], raw_count: 1, visible_count: 1 });
    await harness.run(controller => {
      controller.setPages(pages);
      return controller.fetchPagesByTable('table');
    });
    const body = probe.mock.lastCall?.[0];
    expect(body?.viewStateScope).toBe(JSON.stringify(['table', 'table', mode]));
    expect(body?.notes).toHaveLength(1);
    expect(body?.notes?.[0]).toBe(page);
    expect(body?.allNotes).toBe(pages);
    expect(body?.notes?.[0]?.metadata).toBe(metadata);
    expect(body?.notes?.[0]?.metadata?.attachment).toBe(attachment);
    expect(body?.notes?.[0]?.metadata?.cycle).toBe(cycle);
    expect(body?.notes?.[0]?.metadata?.handler).toBe(handler);
    expect(body?.notes?.[0]?.extension).toBe(page.extension);
  });
});

it('keeps exposed values temporary when another view setting is saved', async () => {
  harness = await renderController('table/table/view/main', controller => <TablePane dashboard={controller} tableId="table" mode="tab" />);
  const filterTree = { conjunction: 'and', rules: [{ field: 'title', operator: 'contains', value: 'Open', exposed: true }] };
  await harness.run(controller => {
    controller.setRegistry(previous => ({ ...previous, views: [{ id: 'filtered', name: 'Filtered', table_id: 'table', type: 'table', filterTree }] }));
    controller.setActiveViewId('filtered');
  });
  const input = harness.container.querySelector<HTMLInputElement>('fieldset input');
  if (!input) throw new Error('Missing exposed filter');
  await harness.run(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, 'Closed');
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  const body = probe.mock.lastCall?.[0];
  expect(body?.activeView?.filterTree).toEqual({ conjunction: 'and', rules: [{ ...filterTree.rules[0], value: 'Closed' }] });
  const save = vi.spyOn(harness.current, 'handleUpdateView').mockResolvedValue(undefined);
  await body?.onUpdateView?.({ ...body.activeView, columnWidths: { title: 220 } });
  expect(save).toHaveBeenCalledWith(expect.objectContaining({ filterTree, columnWidths: { title: 220 } }));
  expect(harness.current.registry.views.find(view => view.id === 'filtered')?.filterTree).toEqual(filterTree);
});

it('inherits the enabled table main view setting for a secondary view', async () => {
  harness = await renderController('table/table/view/main', controller => <TablePane dashboard={controller} tableId="table" mode="tab" />);
  await harness.run(controller => {
    controller.setRegistry(previous => ({ ...previous, views: [
      { id: 'main', table_id: 'table', name: 'Table', type: 'table', is_main: true, enableSubitems: true },
      { id: 'secondary', table_id: 'table', name: 'Project', type: 'table' },
    ] }));
    controller.setActiveViewId('secondary');
  });
  expect(probe.mock.lastCall?.[0]?.activeView?.enableSubitems).toBe(true);
  expect(harness.current.registry.views.find(view => view.id === 'secondary')?.enableSubitems).toBeUndefined();
});

it.each(['inline', 'tab', 'split'] as const)('isolates partial rows from the catalog through changes, resets and removal in %s', async mode => {
  const alpha = { ...PAGE, id: 'a', title: 'Alpha' };
  const beta = { ...PAGE, id: 'b', title: 'Beta' };
  const template = { ...PAGE, id: 'tpl', metadata: { table_id: 'table', is_template: true } };
  const filterTree = { conjunction: 'and', rules: [{ field: 'title', operator: 'contains', value: 'Alpha', exposed: true }] };
  vi.mocked(vault.fetchVaultRegistry).mockResolvedValue({
    databases: [], tables: [{ id: 'table', name: 'Table', properties: [] }],
    views: [{ id: 'main', name: 'Table', table_id: 'table', type: 'table', is_main: true }, { id: 'subset', name: 'Subset', table_id: 'table', type: 'table', filterTree }],
  });
  vi.mocked(vault.fetchVaultGlobalIndex).mockResolvedValue({ a: 'Alpha', b: 'Beta', elsewhere: 'Unrelated' });
  vi.mocked(vault.fetchVaultAliasIndex).mockResolvedValue({ outside: ['b'] });
  const request = vi.mocked(vault.fetchTableCandidates);
  let finish = () => {};
  request.mockImplementation(async (table_id, clauses) => {
    const value = clauses[0]?.[0]?.value;
    if (value === 'Late') await new Promise<void>(resolve => { finish = resolve; });
    const pages = [alpha, beta].filter(row => !value || row.title === value);
    return { table_id, pages, raw_count: 3, visible_count: 2, templates: [template] };
  });
  const mounted = await renderController('table/table/view/subset', controller =>
    controller.activeTableId && <TablePane dashboard={controller} tableId="table" mode={mode} />);
  harness = mounted;
  const ids = () => probe.mock.lastCall?.[0].notes?.map(row => row.id);
  const input = mounted.container.querySelector<HTMLInputElement>('fieldset input');
  if (!input) throw new Error('Missing filter');
  const change = (value: string) => mounted.run(() => {
    Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set?.call(input, value);
    input.dispatchEvent(new Event('input', { bubbles: true }));
  });
  await mounted.run(controller => { controller.setBrainTableId('table'); });
  expect(header.mock.lastCall?.[0].brainTableId).toBe('table');
  const original = mounted.current.pages;
  expect(ids()).toEqual(['a']);
  expect(probe.mock.lastCall?.[0].templates?.[0]?.id).toBe('tpl');
  await change('Beta');
  expect(ids()).toEqual(['b']);
  await change('Alpha');
  expect(ids()).toEqual(['a']);
  expect(request).toHaveBeenCalledTimes(2);
  await change('Late');
  expect(header.mock.lastCall?.[0].brainTableId).toBeUndefined();
  expect(mounted.container.querySelector('[aria-busy="true"]')).not.toBeNull();
  await mounted.run(() => { mounted.container.querySelector<HTMLElement>('[role="switch"]')?.click(); });
  await mounted.run(() => { finish(); });
  expect(ids()).toEqual(['a', 'b']);
  expect(request.mock.calls.map(call => call[1][0]?.[0]?.value)).toEqual(['Alpha', 'Beta', 'Late', undefined]);
  expect(mounted.current.pages).toBe(original);
  expect(mounted.current.globalIndex).toMatchObject({ a: 'Alpha', b: 'Beta', elsewhere: 'Unrelated' });
  expect(mounted.current.aliasIndex).toEqual({ outside: ['b'] });
  expect(vault.fetchVaultGlobalIndex).toHaveBeenCalledTimes(1);
  expect(vault.fetchVaultPagesByTable).not.toHaveBeenCalled();
  expect(vault.fetchVaultTablePagesSnapshot).not.toHaveBeenCalled();
  expect(vault.fetchVaultPages).not.toHaveBeenCalled();
});

it('refreshes private rows after imports and suppresses connections after a failed reload', async () => {
  const request = vi.mocked(vault.fetchTableCandidates);
  const mounted = await renderController('table/table/view/main', controller =>
    controller.activeTableId && <TablePane dashboard={controller} tableId="table" mode="inline" />);
  harness = mounted;
  await mounted.run(controller => { controller.setBrainTableId('table'); });
  expect(header.mock.lastCall?.[0].brainTableId).toBe('table');
  request.mockResolvedValueOnce({ table_id: 'table', pages: [PAGE, { ...PAGE, id: 'imported' }],
    templates: [], raw_count: 2, visible_count: 2 });
  await mounted.run(() => header.mock.lastCall?.[0].onReferencesImported());
  expect(probe.mock.lastCall?.[0].notes?.map(row => row.id)).toEqual([PAGE_ID, 'imported']);
  request.mockRejectedValueOnce(new Error('offline'));
  await mounted.run(controller => controller.fetchPagesByTable('table'));
  expect(mounted.container.querySelector('[role="alert"]')).not.toBeNull();
  expect(header.mock.lastCall?.[0].brainTableId).toBeUndefined();
});

it('hides selected rows while deleting and restores only refusals even if the table refresh is stale', async () => {
  const pages = ['first', 'second', 'last'].map(id => ({ ...PAGE, id, title: id }));
  vi.mocked(vault.fetchTableCandidates).mockResolvedValue({
    table_id: 'table', pages, templates: [], raw_count: 3, visible_count: 3,
  });
  let release!: () => void;
  const held = new Promise<void>(resolve => { release = resolve; });
  vi.mocked(vault.deleteVaultPageInBatch).mockImplementation(async id => {
    await held;
    if (id === 'second') throw new Error('Locked');
    return { id, status: 'soft_deleted', retention_days: 90 };
  });
  harness = await renderController('table/table/view/main', c => <TablePane dashboard={c} tableId="table" mode="tab" />);
  const rows = () => probe.mock.lastCall?.[0]?.notes?.map(row => row.id);
  expect(rows()).toEqual(['first', 'second', 'last']);
  let done: unknown;
  await harness.run(() => {
    done = probe.mock.lastCall?.[0]?.onDeleteSelected?.(new Set(['first', 'second']));
  });
  expect(rows()).toEqual(['last']);
  expect(harness.current.undoStack).toEqual([]);
  await harness.run(async () => { release(); await done; });
  expect(rows()).toEqual(['second', 'last']);
  expect(harness.current.undoStack.map(entry => entry.type === 'delete' && entry.ids)).toEqual([['first']]);
});
