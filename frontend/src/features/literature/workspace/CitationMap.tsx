import { lazy, Suspense, useMemo, useState } from 'react';
import type { LiteratureCitationMap } from '../../../shared/api/literature';
import type { VaultGraphData, VaultGraphEdge } from '../../../shared/api/graph';
import type { Translate } from './literatureTypes';

const GraphViewer = lazy(async () => ({
  default: (await import('../../../shared/graph/viewer/GraphViewer')).GraphViewer,
}));

function graphEdge(source: string, target: string, directed: boolean, size: number): VaultGraphEdge {
  const kind = directed ? 'link' : 'relation';
  return {
    id: JSON.stringify([kind, source, target]), source, target, src: source, dst: target,
    directed, size, dashed: !directed, kind, color: directed ? '#658597' : '#8e78a6',
    unresolved: false, body_link: directed,
  };
}

export function CitationMap({ bibliography, external, t }: { bibliography: LiteratureCitationMap; external: boolean; t: Translate }) {
  const [showSimilarity, setShowSimilarity] = useState(true);
  const [selected, setSelected] = useState<string | null>(null);
  const tx = (key: string) => t(`literature.citation_map.${key}`);
  const graphData = useMemo<VaultGraphData>(() => ({
    nodes: bibliography.papers.map(({ key, origin, work }) => ({
      id: key, key, label: work.title ?? key, color: origin ? '#358e80' : '#7896bb',
      size: origin ? 12 : 8, metadata: {}, kind: 'page', cluster: null, path: '',
      table_id: null, database_id: null,
    })),
    edges: showSimilarity
      ? bibliography.similarity.map(({ source, target, shared_references, shared_citers, weight }) => (
        graphEdge(source, target, false, Math.min(5, 1 + (weight ?? ((shared_references ?? 0) + (shared_citers ?? 0)))))
      ))
      : bibliography.citations.map(({ source, target }) => graphEdge(source, target, true, 1)),
    legend: { kinds: [], clusters: [] },
  }), [bibliography, showSimilarity]);
  const paper = bibliography.papers.find(({ key }) => key === selected);
  return (
    <section className="literature-review-protocol">
      <h3>{tx('title')}</h3>
      <p>{tx(external ? 'external_scope' : 'scope')}</p>
      {!external && <button className="btn-gnosi-secondary" type="button" aria-pressed={showSimilarity}
        onClick={() => { setShowSimilarity((current) => !current); }}>
        {showSimilarity ? tx('show_citations') : tx('show_similarity')}
      </button>}
      {graphData.nodes.length ? (
        <div className="h-96">
          {typeof WebGL2RenderingContext !== 'undefined' && (
            <Suspense fallback={null}>
              <GraphViewer graphData={graphData} onNodeClick={setSelected} showArrows={!showSimilarity} isPhysicsEnabled />
            </Suspense>
          )}
        </div>
      ) : <p>{tx('empty')}</p>}
      <div className="flex flex-wrap gap-2">
        {bibliography.papers.map(({ key, work }) => (
          <button key={key} type="button" className="btn-gnosi-secondary" aria-pressed={selected === key} onClick={() => { setSelected(key); }}>
            {work.title ?? key}
          </button>
        ))}
      </div>
      {paper && <section aria-live="polite">
        <h4>{paper.work.title}</h4>
        <ul>{bibliography.similarity.flatMap((edge) => {
          const otherKey = edge.source === selected ? edge.target : edge.target === selected ? edge.source : null;
          const other = bibliography.papers.find(({ key }) => key === otherKey);
          return other ? [<li key={other.key}>{other.work.title} · {edge.weight != null ? `${tx('weight')} ${edge.weight.toFixed(2)}` : `${tx('references')} ${String(edge.shared_references ?? 0)} · ${tx('citers')} ${String(edge.shared_citers ?? 0)}`}</li>] : [];
        })}</ul>
      </section>}
      {(['prior', 'derivative'] as const).map((direction) => (
        <details key={direction} open>
          <summary>{tx(direction)}</summary>
          <p>{tx('count')}</p>
          {bibliography[direction].length === 0 ? <p>{tx('empty')}</p> : (
            <ol>{bibliography[direction].map(({ work, count }) => (
              <li key={work.id}>{work.title} · {count}</li>
            ))}</ol>
          )}
        </details>
      ))}
    </section>
  );
}
