import { Map as MapIcon } from 'lucide-react';
import { useState } from 'react';
import type { FocusEvent, ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

export interface ControlsProps {
    readonly minimap?: { open: boolean; toggle: () => void };
    readonly legend?: ReactNode;
    readonly onCenter: () => void;
    readonly onFullscreen: () => void;
    readonly onZoomIn: () => void;
    readonly onZoomOut: () => void;
}

export function Controls({
    onZoomIn,
    onZoomOut,
    onCenter,
    onFullscreen,
    minimap,
    legend,
}: ControlsProps) {
    const { t } = useTranslation();
    const [isLegendHovered, setIsLegendHovered] = useState(false);
    const [isLegendFocused, setIsLegendFocused] = useState(false);
    const [isLegendPinned, setIsLegendPinned] = useState(false);
    const isLegendOpen = isLegendHovered || isLegendFocused || isLegendPinned;

    const closeLegendOnBlur = (event: FocusEvent<HTMLDivElement>) => {
        if (!(event.relatedTarget instanceof Node)
            || !event.currentTarget.contains(event.relatedTarget)) {
            setIsLegendFocused(false);
        }
    };

    return (
        <div className="graph-controls">
            {legend && (
                <div
                    className="graph-legend-control"
                    onMouseEnter={() => {
                        setIsLegendHovered(true);
                    }}
                    onMouseLeave={() => {
                        setIsLegendHovered(false);
                    }}
                    onFocus={() => {
                        setIsLegendFocused(true);
                    }}
                    onBlur={closeLegendOnBlur}
                >
                    <button
                        id="btn-legend"
                        type="button"
                        title={t('graph.controls.legend', 'Graph legend')}
                        aria-label={t('graph.controls.legend', 'Graph legend')}
                        aria-expanded={isLegendOpen}
                        aria-controls="graph-legend-tooltip"
                        onClick={() => {
                            setIsLegendPinned((isPinned) => !isPinned);
                        }}
                    >
                        ⓘ
                    </button>
                    <div
                        id="graph-legend-tooltip"
                        role="tooltip"
                        className={`graph-legend-tooltip${isLegendOpen ? ' graph-legend-tooltip--visible' : ''}`}
                    >
                        {legend}
                    </div>
                </div>
            )}
            {minimap && (
                <button
                    type="button"
                    title={t('graph.controls.minimap', 'Minimap')}
                    aria-label={t('graph.controls.minimap', 'Minimap')}
                    aria-expanded={minimap.open}
                    onClick={minimap.toggle}
                >
                    <MapIcon className="mx-auto" size={16} aria-hidden />
                </button>
            )}
            <button id="btn-fullscreen" title={t('graph.controls.fullscreen', "Fullscreen")} onClick={onFullscreen}>⛶</button>
            <button
                id="btn-center"
                title={`${t('graph.controls.recenter', "Recenter")} (0)`}
                aria-keyshortcuts="0"
                onClick={onCenter}
            >
                ⨁
            </button>
            <button
                id="btn-zoom-in"
                title={`${t('graph.controls.zoom_in', "Zoom in")} (+)`}
                aria-keyshortcuts="+"
                onClick={onZoomIn}
            >
                ＋
            </button>
            <button
                id="btn-zoom-out"
                title={`${t('graph.controls.zoom_out', "Zoom out")} (-)`}
                aria-keyshortcuts="-"
                onClick={onZoomOut}
            >
                －
            </button>
        </div>
    );
}
