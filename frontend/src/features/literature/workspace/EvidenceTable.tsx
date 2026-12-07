import { useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { SelectionActionButton } from '../../../shared/ui/actions/SelectionActionsBar';
import {
  runLiteratureAi,
  retrieveLiteratureOpenText,
  updateLiteratureEvidence,
  updateLiteratureEvidenceColumns,
  type EvidenceColumn,
  type EvidenceCell,
  type EvidenceCellInput,
} from '../../../shared/api/literature';
import { fetchNotebooks, searchNotebook, type NotebookSearch, type NotebookSummary } from '../../../shared/api/notebooks';
import { useApi } from '../../../shared/api/use-api';
import { VaultMarkdown } from '../../../shared/editor/VaultMarkdown';
import { isCitationHref } from '../../../shared/resources/citationDeepLink';
import { isRecord, type LiteratureCandidate, type LiteratureReviewDetailView, type Translate } from './literatureTypes';

const defaultFields = ['design', 'population', 'intervention', 'comparison', 'sample', 'outcome'];
type Target = { candidate: LiteratureCandidate; field: string; label: string; current?: EvidenceCell; proposed?: { value: string; excerpt: string; sourceKind?: "open_text" } };

function EvidenceEditor({ target, reviewId, onSave, onClose, t }: {
  target: Target;
  reviewId: string;
  onSave: () => Promise<void>;
  onClose: () => void;
  t: Translate;
}) {
  const [value, setValue] = useState(target.proposed?.value ?? target.current?.value ?? '');
  const [excerpt, setExcerpt] = useState(target.proposed?.excerpt ?? target.current?.excerpt ?? '');
  const [notebooks, setNotebooks] = useState<NotebookSummary[]>([]);
  const [notebookId, setNotebookId] = useState('');
  const [search, setSearch] = useState('');
  const [result, setResult] = useState<NotebookSearch | null>(null);
  const [source, setSource] = useState<NotebookSearch['results'][number] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [useNotebook, setUseNotebook] = useState(false);
  const [openText, setOpenText] = useState(target.candidate.open_full_text);
  const [sourceKind, setSourceKind] = useState(target.proposed?.sourceKind ?? target.current?.source_kind ?? 'abstract');
  const [existingReference, setExistingReference] = useState(target.proposed ? undefined : target.current?.notebook);
  const tx = (key: string) => t(`literature.evidence.${key}`);
  const resourceId = target.candidate.resource_id ?? target.candidate.work.resource_id;

  async function save(remove = false) {
    setBusy(true);
    setError('');
    try {
      const notebook = source && result?.revision
        ? { notebook_id: notebookId, revision: result.revision, chunk_id: source.chunk_id }
        : existingReference ?? undefined;
      const cell: EvidenceCellInput['cell'] = remove ? null : { value, excerpt, notebook, source_kind: notebook ? undefined : sourceKind };
      await updateLiteratureEvidence(reviewId, target.candidate.id, { field: target.field, cell });
      await onSave();
    } catch {
      setError(tx('save_error'));
    } finally {
      setBusy(false);
    }
  }

  async function loadOpenText() {
    setBusy(true);
    setError('');
    try {
      const text = openText ?? await retrieveLiteratureOpenText(reviewId, target.candidate.id);
      setOpenText(text);
      setExistingReference(null);
      setUseNotebook(false);
      setSource(null);
      setSourceKind('open_text');
      setExcerpt('');
    } catch {
      setError(tx('open_text_error'));
    } finally {
      setBusy(false);
    }
  }

  async function selectSource() {
    setBusy(true);
    setError('');
    try {
      const items = [];
      let page = 1;
      for (;;) {
        const batch = await fetchNotebooks({ page, pageSize: 50 });
        items.push(...batch.items.filter((item) => item.visibility === 'workspace' && item.active_revision));
        if (page * batch.page_size >= batch.total || batch.items.length === 0) break;
        page += 1;
      }
      setNotebooks(items);
      setUseNotebook(true);
    } catch {
      setError(tx('source_error'));
    } finally {
      setBusy(false);
    }
  }

  async function findPassages() {
    setBusy(true);
    setError('');
    setSource(null);
    setResult(null);
    try {
      const response = await searchNotebook(notebookId, search, 50);
      setResult({
        ...response,
        results: response.results.filter((item) => item.resource_id === resourceId),
      });
    } catch {
      setError(tx('source_error'));
    } finally {
      setBusy(false);
    }
  }

  return (
    <fieldset className="literature-review-protocol" disabled={busy}>
      <legend>{target.candidate.title} · {target.label}</legend>
      <label>{tx('value')} <input maxLength={2000} value={value} onChange={(event) => { setValue(event.target.value); }} /></label>
      {resourceId && !useNotebook && (
        <button className="btn-gnosi-secondary" type="button" onClick={() => void selectSource()}>{tx('use_notebook')}</button>
      )}
      {useNotebook && (
        <>
          <label>{tx('notebook')} <select value={notebookId} onChange={(event) => {
            setNotebookId(event.target.value); setResult(null); setSource(null);
          }}>
            <option value="">{tx('choose_notebook')}</option>
            {notebooks.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
          </select></label>
          <label>{tx('query')} <input value={search} onChange={(event) => { setSearch(event.target.value); }} /></label>
          <button className="btn-gnosi-secondary" type="button" disabled={!notebookId || !search.trim()} onClick={() => void findPassages()}>{tx('find')}</button>
          {result && (result.results.length === 0 ? <p>{tx('no_passages')}</p> : (
            <ul>{result.results.map((item) => (
              <li key={item.chunk_id}><button type="button" aria-pressed={source?.chunk_id === item.chunk_id} onClick={() => {
                setSource(item); setExcerpt(item.text.trim().slice(0, 1500));
              }}>{item.citation.label} · {item.text.slice(0, 180)}</button></li>
            ))}</ul>
          ))}
          <button className="btn-gnosi-secondary" type="button" onClick={() => {
            setUseNotebook(false); setSource(null); setExistingReference(null); setExcerpt('');
          }}>{tx('use_abstract')}</button>
        </>
      )}
      {existingReference && !useNotebook && (
        <button className="btn-gnosi-secondary" type="button" onClick={() => {
          setExistingReference(null); setExcerpt('');
        }}>{tx('use_abstract')}</button>
      )}
      {!useNotebook && target.candidate.work.identifiers?.pmcid && sourceKind !== 'open_text' && (
        <button className="btn-gnosi-secondary" type="button" onClick={() => void loadOpenText()}>
          {tx('use_open_text')}
        </button>
      )}
      {!useNotebook && sourceKind === 'open_text' && openText && (
        <details open>
          <summary>{tx('open_text')}</summary>
          {openText.truncated && <p>{tx('open_text_truncated')}</p>}
          <a href={openText.url} target="_blank" rel="noreferrer">Europe PMC</a>
          {' · '}<a href={openText.license} target="_blank" rel="noreferrer">{tx('open_text_license')}</a>
          <p className="max-h-64 overflow-auto whitespace-pre-line">{openText.text}</p>
          <button className="btn-gnosi-secondary" type="button" onClick={() => {
            setSourceKind('abstract'); setExcerpt('');
          }}>{tx('use_abstract')}</button>
        </details>
      )}
      {!existingReference && !useNotebook && sourceKind === 'abstract' && target.candidate.work.abstract && (
        <details><summary>{tx('abstract')}</summary><p>{target.candidate.work.abstract}</p></details>
      )}
      {source && <blockquote>{source.text}</blockquote>}
      <label>{tx('excerpt')} <textarea maxLength={1500} rows={3} value={excerpt} onChange={(event) => { setExcerpt(event.target.value); }} /></label>
      {error && <p role="alert" className="is-error">{error}</p>}
      <button className="btn-gnosi-secondary" type="button" disabled={!value.trim() || !excerpt.trim() || (useNotebook && !source)} onClick={() => void save()}>{t('common.save')}</button>
      {target.current && <button className="btn-gnosi-secondary" type="button" onClick={() => void save(true)}>{tx('clear')}</button>}
      <button className="btn-gnosi-secondary" type="button" onClick={onClose}>{t('common.cancel')}</button>
    </fieldset>
  );
}

export function AbstractFragment({ text, excerpt }: { text: string; excerpt: string }) {
  const normalized = text.trim().replace(/\s+/g, ' ');
  const quote = excerpt.trim().replace(/\s+/g, ' ');
  const start = normalized.indexOf(quote);
  if (start < 0) return <p>{text}</p>;
  return (
    <p>{normalized.slice(0, start)}<mark>{quote}</mark>{normalized.slice(start + quote.length)}</p>
  );
}

export function EvidenceTable({ detail, extractTarget, selected, reload, t }: {
  detail: LiteratureReviewDetailView;
  extractTarget: HTMLElement | null;
  selected: ReadonlySet<string>;
  reload: () => Promise<void>;
  t: Translate;
}) {
  const canEdit = useApi().role !== "viewer";
  const tableDetails = useRef<HTMLDetailsElement>(null);
  const [target, setTarget] = useState<Target | null>(null);
  const [suggestions, setSuggestions] = useState<Target[]>([]);
  const [extracting, setExtracting] = useState(false);
  const [extractionError, setExtractionError] = useState(false);
  const [columns, setColumns] = useState<EvidenceColumn[] | null>(null);
  const [savingColumns, setSavingColumns] = useState(false);
  const [columnError, setColumnError] = useState(false);

  const tx = (key: string) => t(`literature.evidence.${key}`);
  const rawColumns = detail.review.configuration.evidence_columns;
  const custom = Array.isArray(rawColumns) ? rawColumns.flatMap((column): EvidenceColumn[] => (
    isRecord(column) && typeof column.id === 'string' && typeof column.label === 'string'
      ? [{ id: column.id, label: column.label }] : []
  )) : [];
  const fields = [...defaultFields.map((id) => ({ id, label: tx(id) })), ...custom];

  async function saveColumns() {
    if (!columns) return;
    setSavingColumns(true);
    setColumnError(false);
    try {
      await updateLiteratureEvidenceColumns(detail.review.id, columns);
      await reload();
      setSuggestions([]);
      setTarget(null);
      setColumns(null);
    } catch {
      setColumnError(true);
    } finally {
      setSavingColumns(false);
    }
  }

  async function extract() {
    setExtracting(true);
    setExtractionError(false);
    try {
      const candidates = detail.candidates.filter((candidate) => selected.has(candidate.id));
      const byWork = new Map(candidates.map((candidate) => [candidate.work.id, candidate]));
      const response = await runLiteratureAi({
        operation: 'extract', review_id: detail.review.id,
        payload: { works: candidates.map((candidate) => candidate.work) },
      });
      const cells = isRecord(response.result) ? response.result.cells : undefined;
      setSuggestions(Array.isArray(cells) ? cells.flatMap((cell): Target[] => {
        if (!isRecord(cell) || typeof cell.id !== 'string' || typeof cell.value !== 'string'
          || typeof cell.excerpt !== 'string') return [];
        const candidate = byWork.get(cell.id);
        const field = fields.find(({ id }) => id === cell.field);
        return candidate && field ? [{
          candidate, field: field.id, label: field.label, current: candidate.evidence_cells?.[field.id],
          proposed: { value: cell.value, excerpt: cell.excerpt, sourceKind: cell.source_kind === 'open_text' ? 'open_text' : undefined },
        }] : [];
      }) : []);
    } catch {
      setExtractionError(true);
    } finally {
      setExtracting(false);
    }
  }

  return (
    <details className="literature-review-protocol" ref={tableDetails}>
      <summary>{tx('title')}</summary>
      {canEdit && columns === null && <button className="btn-gnosi-secondary" type="button"
        onClick={() => { setColumns(custom); }}>{tx('manage_columns')}</button>}
      {canEdit && columns !== null && <fieldset disabled={savingColumns}>
        <legend>{tx('manage_columns')}</legend>
        {columns.map((column) => <div key={column.id}>
          <label>{tx('column_name')} <input value={column.label} maxLength={120}
            onChange={(event) => {
              const label = event.currentTarget.value;
              setColumns(columns.map((item) => item.id === column.id ? { ...item, label } : item));
            }} />
          </label>
          <button className="btn-gnosi-secondary" type="button"
            onClick={() => { setColumns(columns.filter((item) => item.id !== column.id)); }}>{tx('remove_column')}</button>
        </div>)}
        <button className="btn-gnosi-secondary" type="button" disabled={columns.length >= 12}
          onClick={() => { setColumns([...columns, { id: `custom_${crypto.randomUUID().replaceAll('-', '')}`, label: '' }]); }}>
          {tx('add_column')}
        </button>
        <button className="btn-gnosi-secondary" type="button" disabled={columns.some((item) => !item.label.trim())}
          onClick={() => void saveColumns()}>{t('common.save')}</button>
        <button className="btn-gnosi-secondary" type="button" onClick={() => { setColumns(null); }}>{t('common.cancel')}</button>
        {columnError && <p role="alert">{tx('column_error')}</p>}
      </fieldset>}
      {canEdit && extractTarget && selected.size > 0 && createPortal(
        <SelectionActionButton disabled={extracting} onClick={() => {
          if (tableDetails.current) tableDetails.current.open = true;
          void extract();
        }}>{tx('extract')}</SelectionActionButton>,
        extractTarget,
      )}
      {extractionError && <p role="alert">{tx('extract_error')}</p>}
      {suggestions.length > 0 && <ul>
        {suggestions.map((item) => <li key={`${item.candidate.id}:${item.field}`}>
          <button className="btn-gnosi-secondary" type="button" onClick={() => { setTarget(item); }}>
            {item.candidate.title} · {item.label} · {item.proposed?.value}
          </button>
        </li>)}
      </ul>}
      <div className="overflow-x-auto">
        <table className="w-full text-left">
          <thead><tr><th scope="col">{tx('study')}</th>{fields.map(({ id, label }) => <th className="p-2" scope="col" key={id}>{label}</th>)}</tr></thead>
          <tbody>
            {detail.candidates.map((candidate) => (
              <tr key={candidate.id}>
                <th scope="row">{candidate.title}</th>
                {fields.map(({ id: field, label }) => {
                  const cell = candidate.evidence_cells?.[field];
                  return (
                    <td className="p-2 align-top" key={field}>
                      {cell && <details>
                        <summary>{cell.value}</summary>
                        <blockquote>{cell.excerpt}</blockquote>
                        {isCitationHref(cell.href) ? (
                          <VaultMarkdown md={`[${tx('original')}](<${cell.href}>)`} />
                        ) : (
                          <details>
                            <summary>{tx('original')}</summary>
                            {cell.source_kind === 'open_text' && candidate.open_full_text && (
                              <a href={candidate.open_full_text.url} target="_blank" rel="noreferrer">Europe PMC</a>
                            )}
                            <AbstractFragment text={cell.source_kind === 'open_text' ? candidate.open_full_text?.text ?? '' : candidate.work.abstract ?? ''} excerpt={cell.excerpt} />
                          </details>
                        )}
                      </details>}
                      {canEdit && <button className="btn-gnosi-secondary" type="button" aria-label={`${tx(cell ? 'edit' : 'add')} · ${candidate.title} · ${label}`}
                        onClick={() => { setTarget({ candidate, field, label, current: cell ?? undefined }); }}>
                        {tx(cell ? 'edit' : 'add')}
                      </button>}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {canEdit && target && <EvidenceEditor
        key={`${target.candidate.id}:${target.field}`}
        target={target}
        reviewId={detail.review.id}
        t={t}
        onClose={() => { setTarget(null); }}
        onSave={async () => {
          await reload();
          setSuggestions((items) => items.filter((item) => item.candidate.id !== target.candidate.id || item.field !== target.field));
          setTarget(null);
        }}
      />}
    </details>
  );
}
