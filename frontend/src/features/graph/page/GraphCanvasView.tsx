import { useEffect, type RefObject } from 'react';
import { AlertTriangle } from 'lucide-react';
import { useTranslation } from 'react-i18next';

import { GraphViewer } from '../../../shared/graph/viewer/GraphViewer';
import { Minimap } from '../../../shared/graph/minimap/Minimap';
import { NodeDetailsPanel } from '../panels/NodeDetailsPanel';
import type {
  GraphPageController,
  GraphViewerHandle,
} from './useGraphPageController';


interface GraphCanvasViewProps {
  readonly showMinimap: boolean;
  readonly controller: GraphPageController;
  readonly graphViewerRef: RefObject<GraphViewerHandle | null>;
}


export function GraphCanvasView({
  showMinimap,
  controller,
  graphViewerRef,
}: GraphCanvasViewProps) {
  const { t } = useTranslation();
  const renderer = controller.rendererInstance;
  useEffect(() => {
    // Opening the inspector resizes the canvas without resizing the window.
    if (!renderer || typeof ResizeObserver === 'undefined') return;
    const canvas = renderer.getContainer();
    const observer = new ResizeObserver(() => {
      const { width, height } = renderer.getDimensions();
      if (canvas.offsetWidth && canvas.offsetHeight && (canvas.offsetWidth !== width || canvas.offsetHeight !== height)) {
        renderer.scheduleRender();
      }
    });
    observer.observe(canvas);
    return () => { observer.disconnect(); };
  }, [renderer]);
  useEffect(() => { renderer?.scheduleRender(); }, [renderer, showMinimap]);
  const skippedFolders = controller.graphData?.skipped_dirs ?? [];
  const count = skippedFolders.length;
  const selectedAttributes = controller.selectedNode && controller.graphInstance
    ? controller.graphInstance.getNodeAttributes(controller.selectedNode)
    : null;
  return (
    <div style={{ height: '100%', position: 'relative' }}>
      {controller.graphData?.partial && (
        <div
          className="absolute top-4 left-1/2 -translate-x-1/2 z-30 max-w-xl px-4 py-2 bg-amber-50 dark:bg-amber-900/40 border border-amber-300 dark:border-amber-700 rounded-lg shadow-md flex items-center gap-3"
          title={count > 0 ? skippedFolders.join('\n') : undefined}
        >
          <AlertTriangle
            size={18}
            className="text-amber-600 dark:text-amber-400 shrink-0"
          />
          <span className="text-sm text-amber-800 dark:text-amber-200">
            <strong>{t('graph.partial_warning.title', 'Partial graph')}:</strong>{' '}
            {count > 0
              ? t('graph.partial_warning.message', { count, defaultValue: '{{count}} vault folders could not be read; the graph is incomplete.' })
              : t('graph.partial_warning.metadata', 'Some graph metadata could not be read; the graph is incomplete.')}
          </span>
          <button
            onClick={() => { void controller.fetchGraphData(); }}
            className="shrink-0 px-2.5 py-1 text-xs font-medium rounded-md bg-amber-600 hover:bg-amber-700 text-white"
          >
            {t('graph.partial_warning.retry', 'Retry')}
          </button>
        </div>
      )}
      <GraphViewer
        ref={handle => { graphViewerRef.current = handle; }}
        graphData={controller.graphData}
        setGraphInstance={controller.setGraphInstance}
        setRendererInstance={controller.setRendererInstance}
        filters={controller.filters}
        isPhysicsEnabled
        onNodeClick={controller.setSelectedNode}
        isPathfindingMode={controller.isPathfindingMode}
        pathSource={controller.pathSource}
        pathTarget={controller.pathTarget}
        onSelectPathNode={controller.selectPathNode}
        showArrows={controller.showArrows}
        labelThreshold={controller.labelThreshold}
        nodeSize={controller.nodeSize}
        edgeThickness={controller.edgeThickness}
        gravity={controller.gravity}
        repulsion={controller.repulsion}
        friction={controller.friction}
        edgeInfluence={controller.edgeInfluence}
        linLogMode={controller.linLogMode}
        strongGravityMode={controller.strongGravityMode}
        outboundAttractionDistribution={controller.outboundAttractionDistribution}
      />
      {showMinimap && <Minimap
        graph={controller.graphInstance}
        mainRenderer={controller.rendererInstance}
        isDarkMode={controller.isDarkMode}
        onPanToGraph={(x, y, ratio) => {
          graphViewerRef.current?.panToGraphPoint(x, y, ratio);
        }}
        onPanToNode={(nodeId, ratio) => {
          graphViewerRef.current?.panToNode(nodeId, ratio);
        }}
        onCenter={() => { graphViewerRef.current?.center(); }}
      />}
      <NodeDetailsPanel
        nodeId={controller.selectedNode}
        initialData={selectedAttributes}
        isOpen={Boolean(controller.selectedNode)}
        onClose={() => { controller.setSelectedNode(null); }}
      />
    </div>
  );
}
