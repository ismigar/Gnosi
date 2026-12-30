import { useState } from 'react';
import { useMediaQuery } from '../../shared/hooks/useMediaQuery';
import { ConnectionList } from './panels/ConnectionList';
import { Controls } from './panels/Controls';
import { GraphLoadingState } from '../../shared/ui/loading/GraphLoadingState';
import { Layout } from '../../shared/ui/layout/Layout';
import { Legend } from './panels/Legend';
import './styles/viewer.css';
import './styles/sidebar.css';
import { GraphCanvasView } from './page/GraphCanvasView';
import { GraphSidebarView } from './page/GraphSidebarView';
import {
  useGraphPageController,
} from './page/useGraphPageController';


export default function GraphPage() {
  const { controller, graphViewerRef } = useGraphPageController();
  const compact = useMediaQuery('(max-width: 767px)');
  const [mobileMapOpen, setMobileMapOpen] = useState(false);
  if (controller.loading) {
    return <GraphLoadingState />;
  }
  return (
    <Layout
      sidebar={<GraphSidebarView controller={controller} />}
      controls={(
        <Controls
          minimap={compact ? {
            open: mobileMapOpen,
            toggle: () => { setMobileMapOpen(open => !open); },
          } : undefined}
          onZoomIn={() => { graphViewerRef.current?.zoomIn(); }}
          onZoomOut={() => { graphViewerRef.current?.zoomOut(); }}
          onCenter={() => { graphViewerRef.current?.center(); }}
          onFullscreen={() => { graphViewerRef.current?.fullscreen(); }}
          legend={(
            <Legend
              graphData={controller.graphData}
              colorMode={controller.colorMode}
              filteredNodesCount={controller.graphCounts.nodes}
              filteredEdgesCount={controller.graphCounts.edges}
              connectionTypeCounts={controller.graphCounts.types}
            />
          )}
        />
      )}
      bottomPanel={(
        <div style={{
          padding: '20px',
          background: controller.isDarkMode ? '#111' : '#f7f7f7',
        }}>
          <ConnectionList
            graphInstance={controller.graphInstance}
            graphData={controller.graphData}
            filters={controller.filters}
          />
        </div>
      )}
      containerStyle={{ display: 'block' }}
    >
      <GraphCanvasView showMinimap={!compact || mobileMapOpen} controller={controller} graphViewerRef={graphViewerRef} />
    </Layout>
  );
}
