import { useEffect, useMemo, useRef, useState } from 'react';
import { WikilinkHoverPreview } from '../../../shared/editor/WikilinkHoverPreview';
import { buildPageLinksGraphModel, truncateGraphLabel } from './pageLinksGraphModel';

const HOVER_OPEN_DELAY = 450;
const HOVER_CLOSE_DELAY = 180;
const VIEWBOX_WIDTH = 720;
const CENTER_X = VIEWBOX_WIDTH / 2;
const RING_CAPACITIES = [10, 16, 22] as const;
const CONNECTED_NODE_RADIUS = 8;
const CENTER_NODE_RADIUS = 14;

type GraphNode = ReturnType<typeof buildPageLinksGraphModel>[number];
type ConnectionKind = GraphNode['kinds'][number];
type VisualKind = GraphNode['visualKind'];

interface PositionedGraphNode extends GraphNode {
    x: number;
    y: number;
}

interface GraphLayout {
    readonly centerY: number;
    readonly height: number;
    readonly nodes: readonly PositionedGraphNode[];
}

export interface PageLinksGraphLabels extends Readonly<Record<ConnectionKind, string>> {
    readonly ariaLabel: string;
    readonly empty: string;
    readonly untitled: string;
}

type PageTitle = string | number | bigint | boolean | null | undefined;

export interface PageLinksGraphProps {
    readonly currentTitle?: PageTitle;
    readonly incomingLinks?: unknown;
    readonly labels: PageLinksGraphLabels;
    readonly onOpenPage: (pageId: string) => unknown;
    readonly outgoingLinks?: unknown;
    readonly relatedPages?: unknown;
}

const KIND_STYLES: Readonly<Record<VisualKind, {
    readonly edge: string;
    readonly fill: string;
}>> = {
    outgoing: {
        fill: 'var(--gnosi-primary)',
        edge: 'var(--gnosi-primary)',
    },
    incoming: {
        fill: 'var(--text-secondary)',
        edge: 'var(--text-tertiary)',
    },
    relation: {
        fill: '#6366f1',
        edge: '#6366f1',
    },
    mixed: {
        fill: '#8b5cf6',
        edge: '#8b5cf6',
    },
};

function positionGraphNodes(nodes: readonly GraphNode[]): GraphLayout {
    let cursor = 0;
    let ringIndex = 0;
    const positioned: PositionedGraphNode[] = [];

    while (cursor < nodes.length) {
        const capacity = RING_CAPACITIES[
            Math.min(ringIndex, RING_CAPACITIES.length - 1)
        ] ?? RING_CAPACITIES[0];
        const ringNodes = nodes.slice(cursor, cursor + capacity);
        const radiusX = 205 + ringIndex * 62;
        const radiusY = 78 + ringIndex * 58;

        ringNodes.forEach((node, index) => {
            const angle = (-Math.PI / 2) + ((Math.PI * 2 * index) / ringNodes.length);
            positioned.push({
                ...node,
                x: CENTER_X + Math.cos(angle) * radiusX,
                y: Math.sin(angle) * radiusY,
            });
        });

        cursor += ringNodes.length;
        ringIndex += 1;
    }

    const rings = Math.max(1, ringIndex);
    const height = 272 + Math.max(0, rings - 1) * 116;
    const centerY = height / 2;
    positioned.forEach((node) => {
        node.y += centerY;
    });

    return { nodes: positioned, height, centerY };
}

export function PageLinksGraph({
    currentTitle,
    outgoingLinks,
    incomingLinks,
    relatedPages,
    onOpenPage,
    labels,
}: PageLinksGraphProps) {
    const model = useMemo(
        () => buildPageLinksGraphModel({ outgoingLinks, incomingLinks, relatedPages }),
        [outgoingLinks, incomingLinks, relatedPages],
    );
    const layout = useMemo(() => positionGraphNodes(model), [model]);
    const safeCurrentTitle = String(currentTitle || labels.untitled).trim() || labels.untitled;

    const [preview, setPreview] = useState<{ pageId: string; anchorRect: DOMRect } | null>(null);
    const timer = useRef<number | undefined>(undefined);
    const cancelTimer = (): void => {
        window.clearTimeout(timer.current);
    };
    useEffect(() => cancelTimer, []);

    const schedulePreview = (pageId: string, anchor: SVGGElement): void => {
        cancelTimer();
        if (preview?.pageId === pageId) return;
        timer.current = window.setTimeout(() => {
            if (anchor.isConnected) setPreview({ pageId, anchorRect: anchor.getBoundingClientRect() });
        }, HOVER_OPEN_DELAY);
    };

    const scheduleClose = (): void => {
        cancelTimer();
        timer.current = window.setTimeout(() => { setPreview(null); }, HOVER_CLOSE_DELAY);
    };

    if (model.length === 0) {
        return (
            <div className="flex min-h-32 items-center justify-center text-xs text-[var(--text-tertiary)]/70">
                {labels.empty}
            </div>
        );
    }

    const activateNode = (node: GraphNode): void => {
        if (!node.id) return;
        cancelTimer();
        setPreview(null);
        onOpenPage(node.id);
    };

    return (
        <div className="w-full overflow-x-auto" data-testid="page-links-graph">
            <svg
                viewBox={`0 0 ${String(VIEWBOX_WIDTH)} ${String(layout.height)}`}
                className="block min-w-[560px] w-full"
                role="img"
                aria-label={labels.ariaLabel}
            >
                {layout.nodes.map((node) => {
                    const style = KIND_STYLES[node.visualKind];
                    return (
                        <line
                            key={`edge-${node.key}`}
                            x1={CENTER_X}
                            y1={layout.centerY}
                            x2={node.x}
                            y2={node.y}
                            stroke={style.edge}
                            strokeWidth={node.visualKind === 'mixed' ? 2.25 : 1.5}
                            strokeOpacity="0.4"
                        />
                    );
                })}

                {layout.nodes.map((node) => {
                    const style = KIND_STYLES[node.visualKind];
                    const kindText = node.kinds.map((kind) => labels[kind]).join(', ');
                    const tooltip = `${node.title} — ${kindText}`;
                    const isInteractive = Boolean(node.id);
                    return (
                        <g
                            key={node.key}
                            data-graph-node="connected"
                            role={isInteractive ? 'button' : undefined}
                            tabIndex={isInteractive ? 0 : undefined}
                            aria-label={isInteractive ? tooltip : undefined}
                            className={isInteractive ? 'cursor-pointer outline-none group' : undefined}
                            onMouseEnter={isInteractive ? (event) => {
                                schedulePreview(node.id, event.currentTarget);
                            } : undefined}
                            onMouseLeave={isInteractive ? scheduleClose : undefined}
                            onClick={() => {
                                activateNode(node);
                            }}
                            onKeyDown={(event) => {
                                if (!isInteractive || (event.key !== 'Enter' && event.key !== ' ')) return;
                                event.preventDefault();
                                activateNode(node);
                            }}
                        >
                            {!isInteractive && <title>{tooltip}</title>}
                            <circle
                                cx={node.x}
                                cy={node.y}
                                r={CONNECTED_NODE_RADIUS}
                                fill={style.fill}
                                fillOpacity={isInteractive ? '0.92' : '0.45'}
                                stroke={style.fill}
                                strokeWidth="1.5"
                                strokeOpacity={isInteractive ? '1' : '0.55'}
                                className={isInteractive ? 'group-hover:fill-opacity-100 group-focus:fill-opacity-100' : undefined}
                            />
                            <text
                                x={node.x}
                                y={node.y + 23}
                                textAnchor="middle"
                                fontSize="11"
                                fontWeight="600"
                                fill="var(--text-secondary)"
                            >
                                {truncateGraphLabel(node.title)}
                            </text>
                        </g>
                    );
                })}

                <g data-graph-node="center">
                    <title>{safeCurrentTitle}</title>
                    <circle
                        cx={CENTER_X}
                        cy={layout.centerY}
                        r={CENTER_NODE_RADIUS}
                        fill="var(--gnosi-primary)"
                        fillOpacity="0.95"
                        stroke="var(--gnosi-primary)"
                        strokeWidth="2"
                    />
                    <text
                        x={CENTER_X}
                        y={layout.centerY + 34}
                        textAnchor="middle"
                        fontSize="12"
                        fontWeight="700"
                        fill="var(--text-primary)"
                    >
                        {truncateGraphLabel(safeCurrentTitle, 26)}
                    </text>
                </g>
            </svg>
            {preview && model.some((node) => node.id === preview.pageId) && (
                <WikilinkHoverPreview
                    key={preview.pageId}
                    pageId={preview.pageId}
                    anchorRect={preview.anchorRect}
                    onMouseEnter={cancelTimer}
                    onMouseLeave={scheduleClose}
                />
            )}
        </div>
    );
}
