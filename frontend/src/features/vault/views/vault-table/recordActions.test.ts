import { describe, expect, it, vi } from 'vitest';
import type { TFunction } from 'i18next';
import { buildRecordActions } from './recordActions';
const t = ((key: string, fallback?: string) => fallback || key) as TFunction;
const base = () => ({ note: { id: 'record', metadata: {} }, schema: {}, tableId: 'resources', isPluginEnabled: () => true, processingConfigured: false, executingButtonKey: null, t, language: 'ca', execute: vi.fn(), setPendingAction: vi.fn() });
const schema = { Text: 'text', Text_config: { translatable: true }, Social: 'text', Social_config: { system: true } };
describe('table-specific record actions', () => {
  it('does not offer actions from other tables', () => {
    expect(buildRecordActions(base())).toEqual([]);
    expect(buildRecordActions({ ...base(), schema }).map(item => item.key)).toEqual(['translate_row', 'publish_social']);
    expect(buildRecordActions({ ...base(), processingConfigured: true }).map(item => item.key)).toEqual(['process_resource']);
  });
  it('respects plugins, disabled functionalities, retired actions and translated records', () => {
    const functionalities = [{ id: 'disabled', action: 'set_fields', enabled: false }, { id: 'retired', action: 'sync_drupal' }, { id: 'translate', action: 'translate_row' }, { id: 'social', action: 'publish_social' }, { id: 'brain', action: 'process_resource' }];
    expect(buildRecordActions({ ...base(), schema, functionalities, processingConfigured: true, isPluginEnabled: () => false })).toEqual([]);
    expect(buildRecordActions({ ...base(), schema, functionalities, processingConfigured: true, note: { id: 'translated', metadata: { translation_lang: 'en' } } })).toEqual([]);
  });
  it('preserves configured labels/config and does not duplicate built-ins', () => {
    const input = { ...base(), schema, functionalities: [{ id: 'custom', action: 'translate_row', label: 'Translate title', config: { target: 'title' } }] };
    const actions = buildRecordActions(input);
    expect(actions.map(item => item.key)).toEqual(['functionality:custom', 'publish_social']);
    actions[0]?.onClick?.();
    expect(input.setPendingAction).toHaveBeenCalledWith({ noteId: 'record', action: 'translate_row', fieldConfig: { button_action: 'translate_row', button_config: { target: 'title' } } });
  });
  it('keeps rules and running operations disabled without replacing their labels', () => {
    const input = { ...base(), schema: { Status: 'select', Status_config: { role: 'status' } }, note: { id: 'record', metadata: { Status: 'Draft' } }, functionalities: [{ id: 'publish', action: 'publish_social', label: 'Publish' }], actionRules: { publish_social: { requires: [{ role: 'status', not_in: ['Draft'], reason: 'Needs review' }] } }, processingConfigured: true, job: { running: true } };
    const actions = buildRecordActions(input);
    expect(actions[0]).toMatchObject({ label: 'Publish', disabled: true, disabledReason: 'Needs review' });
    expect(actions[1]).toMatchObject({ disabled: true, label: 'Processing…' });
    actions.forEach(item => item.onClick?.());
    expect(input.setPendingAction).not.toHaveBeenCalled();
  });
  it('binds processing to its table, uses a unified menu label, and resumes interrupted jobs without force', () => {
    const input = { ...base(), processingConfigured: true, processed: 1234, job: { phase: 'error' } };
    const interrupted = buildRecordActions(input)[0];
    expect(interrupted?.label).toBe('Resource processing…');
    interrupted?.onClick?.();
    expect(input.setPendingAction).toHaveBeenLastCalledWith({ noteId: 'record', action: 'process_resource', sourceTableId: 'resources', force: false });
    const published = { phase: 'done', published_with_warnings: true };
    const resume = buildRecordActions({ ...input, job: published })[0];
    expect(resume?.label).toBe('Resource processing…');
    resume?.onClick?.();
    expect(input.setPendingAction).toHaveBeenLastCalledWith({ noteId: 'record', action: 'process_resource', sourceTableId: 'resources', force: false });
    const completed = buildRecordActions({ ...input, job: { phase: 'done' } })[0];
    expect(completed?.label).toBe('Resource processing…');
    completed?.onClick?.();
    expect(input.setPendingAction).toHaveBeenLastCalledWith({ noteId: 'record', action: 'process_resource', sourceTableId: 'resources', force: true });
  });
  it('dispatches each configured operation with its own config and busy state', () => {
    const input = { ...base(), functionalities: [{ id: 'assign', action: 'set_fields', config: { assignments: [{ field: 'Status', value: 'Done' }] } }, { id: 'skill', action: 'run_skill' }], executingButtonKey: 'record_skill' };
    const actions = buildRecordActions(input);
    actions.forEach(item => item.onClick?.());
    expect(input.execute).toHaveBeenCalledTimes(1);
    expect(input.execute).toHaveBeenCalledWith(expect.objectContaining({ id: 'assign', config: { assignments: [{ field: 'Status', value: 'Done' }] } }));
    expect(actions[1]?.disabled).toBe(true);
  });
});


describe('configured website record actions', () => {
  it('uses actual destinations and active publication receipts', () => {
    const input = base();
    expect(buildRecordActions(input).some(item => item.key === 'publish_website')).toBe(false);
    const destinations = [{ site_id: 'site', site_name: 'Example', target_id: 'local', target_name: 'Local', environment: 'staging', url: '', published_page_ids: [input.note.id] }];
    const actions = buildRecordActions({ ...input, websiteDestinations: destinations });
    expect(actions.map(item => item.key)).toEqual(['withdraw_website']);
    actions[0]?.onClick?.();
    expect(input.setPendingAction).toHaveBeenCalledWith(expect.objectContaining({ noteId: input.note.id, action: 'withdraw_website' }));
    expect(buildRecordActions({ ...input, websiteDestinations: destinations, isPluginEnabled: () => false })).toEqual([]);
  });
  it('switches the action when publication changes and keeps translations independent', () => {
    const input = base();
    const destination = { site_id: 'site', site_name: 'Example', target_id: 'production', target_name: 'Production', environment: 'production', url: '', published_page_ids: [input.note.id] };
    const translated = { id: 'translation', metadata: { translation_lang: 'es', translation_of: input.note.id } };
    expect(buildRecordActions({ ...input, note: translated, websiteDestinations: [destination] }).map(item => item.key)).toEqual(['publish_website']);
    expect(buildRecordActions({ ...input, note: translated, websiteDestinations: [{ ...destination, published_page_ids: [input.note.id, translated.id] }] }).map(item => item.key)).toEqual(['withdraw_website']);
    const unpublished = buildRecordActions({ ...input, websiteDestinations: [{ ...destination, published_page_ids: [] }] });
    expect(unpublished.map(item => item.key)).toEqual(['publish_website']);
    unpublished[0]?.onClick?.();
    expect(input.setPendingAction).toHaveBeenCalledWith(expect.objectContaining({ noteId: input.note.id, action: 'publish_website' }));
  });
});
