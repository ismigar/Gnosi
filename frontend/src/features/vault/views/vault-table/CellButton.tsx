import { BusySpinner } from '../../../../shared/ui/loading/ActivityIndicator';
import { Languages, Sparkles, Zap } from 'lucide-react';
import type React from 'react';
import { toast } from '../../../../shared/notifications/toast';
import { apiErrorDetail } from '../../../../shared/api/errors';
import { executeVaultTableButtonAction } from '../../../../shared/api/vault-table';
import { isRetiredTableAction } from '../../properties/tableFunctionalityUtils';
import { checkActionRequires } from '../../../../shared/records/model/optionCatalogUtils';
import { getTableFieldConfig } from './fieldConfig';
import { evaluateFormula as evaluateTableFormula } from '../../properties/formulaUtils';
import type { TableController } from './useTableController';

export function CellButton({ model, noteId, field }: { model: TableController, value: unknown; type: string; noteId: string; field: string; originalMetaKey: string; }) {
  const {
    noteById,
    schema,
    t,
    executingButtonKey,
    setPendingAction,
    setExecutingButtonKey,
    onTranslated,
  } = model;

  const cfg = getTableFieldConfig(schema, field);
  const action = cfg.button_action || 'translate_row';
  const label = cfg.button_label?.trim() || (action === 'translate_row'
    ? t('schema.button_label_translate', "Translate")
    : field);
  const btnKey = `${noteId}_${field}`;
  const isExecuting = executingButtonKey === btnKey;
  const Icon = isExecuting ? BusySpinner : (action === 'translate_row' ? Languages : (action === 'ai_prompt' ? Sparkles : Zap));

  if (isRetiredTableAction(action)) return null;
  if (action === 'publish_social' && (!model.isPluginEnabled('social-publishing')
    || noteById.get(noteId)?.metadata?.translation_lang)) return null;
  const gate = action === 'publish_social'
    ? checkActionRequires(schema, noteById.get(noteId)?.metadata || {}, action, model.actionRules)
    : { ok: true, reason: undefined };

  const handleButtonClick = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (isExecuting || !gate.ok) return;

    if (action === 'translate_row' || action === 'publish_social' || action === 'process_resource') {
      setPendingAction({ noteId, field, fieldConfig: cfg, action });
      return;
    }

    if (action === 'set_fields') {
      const assignments = cfg.button_config?.assignments || [];
      if (assignments.length === 0) {
        toast.error(t('schema.no_assignments_error', "No field assignments configured for this button"));
        return;
      }
      const note = noteById.get(noteId);
      const metadata = note?.metadata || {};
      const title = note?.title || '';
      const evaluatedAssignments = assignments.map(assign => {
        let val = assign.value ?? '';
        if (typeof val === 'string' && (val.includes('(') || val.includes('{') || val.includes('+'))) {
          const evaluated = evaluateTableFormula(val, metadata, title);
          if (evaluated !== null) val = evaluated;
        }
        return { field: assign.field || '', value: val };
      });
      setExecutingButtonKey(btnKey);
      try {
        const result = await executeVaultTableButtonAction({ note_id: noteId, button_action: 'set_fields',
          button_config: { assignments: evaluatedAssignments } });
        if (result.status === 'ok') {
          toast.success(t('schema.button_executed_success', "Acció executada correctament"));
          onTranslated?.({});
        }
      } catch (error) {
        toast.error(apiErrorDetail(error, t('schema.functionality_execute_error', 'Could not execute functionality')));
      } finally { setExecutingButtonKey(null); }
      return;
    }

    if (action === 'ai_prompt' || action === 'run_skill') {
      setExecutingButtonKey(btnKey);
      try {
        const res = await executeVaultTableButtonAction({
          note_id: noteId,
          button_action: action,
          button_config: cfg.button_config || {},
        });
        if (res.status === 'ok') {
          toast.success(t('schema.button_executed_success', "Acció executada correctament"));
          onTranslated?.({});
        }
      } catch (err) {
        toast.error(apiErrorDetail(err, "Error executing action"));
      } finally {
        setExecutingButtonKey(null);
      }
    }
  };

  return (
    <button
      type="button"
      disabled={isExecuting || !gate.ok}
      onClick={event => { void handleButtonClick(event); }}
      className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md text-xs font-semibold bg-[var(--gnosi-primary)]/10 text-[var(--gnosi-primary)] border border-[var(--gnosi-primary)]/30 hover:bg-[var(--gnosi-primary)]/20 transition-colors disabled:opacity-50"
      title={gate.reason || label}
    >
      <Icon size={12} />
      {isExecuting ? t('schema.button_executing', "Executant...") : label}
    </button>
  );

}
