import React from 'react';
import {
  mapBboxToOverlayRect,
  type ImageRenderMetrics,
  type OverlayBoxItem,
} from './boundingBoxGeometry.ts';

interface BoundingBoxOverlayProps {
  visible: boolean;
  overlays: OverlayBoxItem[];
  metrics: ImageRenderMetrics | null;
}

const BoundingBoxOverlay: React.FC<BoundingBoxOverlayProps> = ({
  visible,
  overlays,
  metrics,
}) => {
  if (!visible || !metrics || overlays.length === 0) {
    return null;
  }

  return (
    <div
      className="absolute inset-0 pointer-events-none z-10 overflow-hidden"
      aria-hidden="true"
      data-testid="bounding-box-overlay"
    >
      {overlays.map((item) => {
        const rect = mapBboxToOverlayRect(item.bbox, metrics);
        if (!rect) {
          return null;
        }

        const isEvidence = item.kind === 'evidence';
        const isUncertainOrConflict =
          item.status === 'CONFLICTING' || item.status === 'UNCERTAIN';

        const boxBorderClass = isEvidence
          ? 'border-amber-400 bg-amber-400/15'
          : isUncertainOrConflict
            ? 'border-rose-400 bg-rose-400/15'
            : 'border-emerald-400 bg-emerald-400/15';

        const labelBgClass = isEvidence
          ? 'bg-amber-500 text-slate-950'
          : isUncertainOrConflict
            ? 'bg-rose-600 text-white'
            : 'bg-emerald-500 text-slate-950';

        return (
          <div
            key={item.id}
            data-overlay-id={item.id}
            className={`absolute border-2 rounded-xs transition-none ${boxBorderClass}`}
            style={{
              left: `${rect.left}px`,
              top: `${rect.top}px`,
              width: `${rect.width}px`,
              height: `${rect.height}px`,
            }}
          >
            <span
              className={`absolute left-0 max-w-[180px] truncate px-1 py-0.5 text-[9px] leading-none font-mono font-bold rounded-xs shadow-sm ${rect.top >= 18 ? '-top-4' : 'top-0'} ${labelBgClass}`}
            >
              {item.label}
            </span>
          </div>
        );
      })}
    </div>
  );
};

export default BoundingBoxOverlay;
