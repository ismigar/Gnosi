import { Database, Palette, Share2, Zap } from 'lucide-react';
import { FormGroup, GnosiToggle } from '../../../shared/ui/settings/SettingsPrimitives';
import { SettingsSectionTabs } from '../../../shared/ui/settings/SettingsSectionTabs';
import { GraphDatabases } from './GraphDatabases';
import { GraphEntities } from './GraphEntities';
import './GraphPanel.css';
import type { SettingsController } from './useGlobalSettingsController';

type Props = { context: SettingsController };

export function GraphPanel({ context }: Props) {
  const { draft, graphSection, setDraft, setGraphSection, tn } = context;
  return (<>
    <SettingsSectionTabs
      ariaLabel={tn('graph.sections_label')}
      activeId={graphSection}
      onChange={setGraphSection}
      items={[
        { id: 'engine', icon: Share2, label: tn('graph.visual_engine') },
        { id: 'structures', icon: Database, label: tn('graph.visible_structures') },
      ]}
    />
    {graphSection === 'engine' && (
      <section className="settings-graph-engine" aria-label={tn('graph.section_title')}>
        <div>
          <h3><Palette size={18} aria-hidden="true" />{tn('graph.aesthetics')}</h3>
          <label className="settings-label">
            {tn('graph.node_size_value', { value: draft.graph.node_size.toFixed(1) })}
            <input type="range" className="gnosi-range" min="0.1" max="5" step="0.1" value={draft.graph.node_size} onChange={e => { setDraft({ ...draft, graph: { ...draft.graph, node_size: parseFloat(e.target.value) } }); }} />
          </label>
          <label className="settings-label">
            {tn('graph.edge_thickness_value', { value: draft.graph.edge_thickness.toFixed(1) })}
            <input type="range" className="gnosi-range" min="0.1" max="5" step="0.1" value={draft.graph.edge_thickness} onChange={e => { setDraft({ ...draft, graph: { ...draft.graph, edge_thickness: parseFloat(e.target.value) } }); }} />
          </label>
          <div className="settings-hover-card">
            <FormGroup label={tn('graph.directionality')} description={tn('graph.directionality_desc')} horizontal>
              <GnosiToggle
                active={draft.graph.show_arrows}
                label={tn('graph.directionality')}
                onChange={() => { setDraft({ ...draft, graph: { ...draft.graph, show_arrows: !draft.graph.show_arrows } }); }}
              />
            </FormGroup>
          </div>
        </div>
        <div>
          <h3><Zap size={18} aria-hidden="true" />{tn('graph.physics_realtime')}</h3>
          <label className="settings-label">
            {tn('graph.gravity_value', { value: draft.graph.physics.gravity })}
            <input type="range" className="gnosi-range" min="0" max="2" step="0.05" value={draft.graph.physics.gravity} onChange={e => { setDraft({ ...draft, graph: { ...draft.graph, physics: { ...draft.graph.physics, gravity: parseFloat(e.target.value) } } }); }} />
          </label>
          <label className="settings-label">
            {tn('graph.repulsion_value', { value: draft.graph.physics.repulsion })}
            <input type="range" className="gnosi-range" min="0" max="10000" step="100" value={draft.graph.physics.repulsion} onChange={e => { setDraft({ ...draft, graph: { ...draft.graph, physics: { ...draft.graph.physics, repulsion: parseInt(e.target.value) } } }); }} />
          </label>
          <label className="settings-label">
            {tn('graph.friction_value', { value: draft.graph.physics.friction })}
            <input type="range" className="gnosi-range" min="1" max="20" step="1" value={draft.graph.physics.friction} onChange={e => { setDraft({ ...draft, graph: { ...draft.graph, physics: { ...draft.graph.physics, friction: parseInt(e.target.value) } } }); }} />
          </label>
        </div>
      </section>
    )}
    {graphSection === 'structures' && (
      <section aria-label={tn('graph.visible_structures')} className="flex flex-col gap-7">
        {/* Databases and Tables */}
        <GraphDatabases context={context} />

        {/* System Entities */}
        <GraphEntities context={context} />
      </section>
    )}
  </>);
}
