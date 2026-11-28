import { Bot, X } from 'lucide-react';

import type { LiteratureDeepReport } from '../../../shared/api/literature';

import { AbstractFragment } from './EvidenceTable';
import { asAiResult, asWork, isRecord, type LiteratureAiResultView, type LiteratureCandidate, type Translate } from './literatureTypes';

const positions = ['yes', 'no', 'possible', 'mixed', 'unclear'];

export function ReviewEvidenceAnalysis({ insight, candidates, t }: {
  insight: LiteratureAiResultView;
  candidates: readonly LiteratureCandidate[];
  t: Translate;
}) {
  const byId = new Map(candidates.map((candidate) => [candidate.work.id, candidate]));
  const records = (value: unknown) => Array.isArray(value) ? value.filter(isRecord) : [];
  const text = (value: unknown) => typeof value === 'string' ? value : '';
  const list = (key: string) => {
    const value = insight.result[key];
    const items = Array.isArray(value) ? value.filter((item): item is string => typeof item === 'string') : [];
    return items.length ? (
      <section key={key}>
        <h4>{t(`literature.review.analysis_${key}`)}</h4>
        <ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul>
      </section>
    ) : null;
  };
  const quote = (source: Record<string, unknown>) => {
    const study = byId.get(text(source.id));
    const excerpt = text(source.excerpt);
    return study && excerpt ? (
      <details key={`${study.id}:${excerpt}`}>
        <summary>{study.title} · {t('literature.evidence.original')}</summary>
        <AbstractFragment text={source.source_kind === 'open_text' ? study.open_full_text?.text ?? '' : study.work.abstract ?? ''} excerpt={excerpt} />
      </details>
    ) : null;
  };

  if (insight.operation === 'synthesize') {
    const claims = records(insight.result.claims);
    return (
      <>
        <h4>{t('literature.review.analysis_summary')}</h4>
        <p>{text(insight.result.summary)}</p>
        <h4>{t('literature.review.analysis_claims')}</h4>
        {claims.length === 0 && <p>{t('literature.review.no_verified_claims')}</p>}
        <ul>{claims.map((claim, index) => (
          <li key={index}>{text(claim.text)}{records(claim.sources).map(quote)}</li>
        ))}</ul>
        {['themes', 'contradictions', 'gaps', 'next_searches'].map(list)}
      </>
    );
  }

  if (insight.operation === 'positions') {
    const rows = records(insight.result.positions);
    return (
      <>
        <p>{t('literature.review.positions_scope')}</p>
        <ul>{positions.map((position) => (
          <li key={position}>{t(`literature.review.position_${position}`)} · {rows.filter((item) => item.position === position).length}/{rows.length}</li>
        ))}</ul>
        <ul>{rows.map((row) => (
          <li key={text(row.id)}>
            <strong>{byId.get(text(row.id))?.title ?? text(row.id)}</strong> · {t(`literature.review.position_${text(row.position)}`)}
            {quote(row)}
          </li>
        ))}</ul>
      </>
    );
  }
  if (insight.operation === 'snowball') {
    return <>{['backward_queries', 'forward_queries', 'identifiers', 'cautions'].map(list)}</>;
  }
  return <pre>{JSON.stringify(insight.result, null, 2)}</pre>;
}

export function ReviewAnalysisResults({
  report, insight, candidates, onClose, t,
}: {
  readonly report: LiteratureDeepReport | null;
  readonly insight: LiteratureAiResultView | null;
  readonly candidates: readonly LiteratureCandidate[];
  readonly onClose: () => void;
  readonly t: Translate;
}) {
  return (
    <>
      {report && (
        <section className="literature-review-protocol">
          <h3>{t('literature.review.deep_title')}</h3>
          <p>{t('literature.review.deep_scope', { count: report.works.length, fullTexts: Object.keys(report.full_texts).length })}</p>
          {report.partial && <p role="status">{t('literature.review.deep_partial')}</p>}
          <details>
            <summary>{t('literature.review.analysis_next_searches')}</summary>
            <ul>{report.queries.map((query) => <li key={query}>{query}</li>)}</ul>
          </details>
          <ReviewEvidenceAnalysis
            insight={asAiResult(report.analysis)}
            candidates={report.works.map((work) => ({
              id: work.id ?? '', title: work.title ?? '', phase: 'identified', work: asWork(work),
              open_full_text: report.full_texts[work.id ?? ''],
            }))}
            t={t}
          />
        </section>
      )}
      {insight && (
        <div className="literature-ai-proposal">
          <header>
            <Bot size={16} />
            <strong>{t(`literature.review.ai_${insight.operation}`)}</strong>
            <span>{insight.audit.model}</span>
            <button
              aria-label={t('common.close')}
              onClick={onClose}
              type="button"
            >
              <X size={14} />
            </button>
          </header>
          <ReviewEvidenceAnalysis insight={insight} candidates={candidates} t={t} />
          <small>{t('literature.ai.human_control')}</small>
        </div>
      )}
    </>
  );
}
