import type { DeclarationResponse, EvidenceResponse } from '../../api/types.ts';

export interface ImageRenderMetrics {
  clientWidth: number;
  clientHeight: number;
  naturalWidth: number;
  naturalHeight: number;
}

export interface ContainedImageRect {
  scale: number;
  contentWidth: number;
  contentHeight: number;
  offsetX: number;
  offsetY: number;
}

export interface OverlayRect {
  left: number;
  top: number;
  width: number;
  height: number;
}

export interface OverlayBoxItem {
  id: string;
  label: string;
  sublabel?: string | null;
  bbox: [number, number, number, number];
  kind: 'declaration' | 'evidence';
  status?: string | null;
}

export function isValidBbox(
  bbox: number[] | null | undefined,
): bbox is [number, number, number, number] {
  if (!Array.isArray(bbox) || bbox.length !== 4) {
    return false;
  }
  const [x1, y1, x2, y2] = bbox;
  if (![x1, y1, x2, y2].every((v) => typeof v === 'number' && Number.isFinite(v))) {
    return false;
  }
  return Math.max(x1, x2) > Math.min(x1, x2) && Math.max(y1, y2) > Math.min(y1, y2);
}

/**
 * Compute the rendered image content rectangle inside an object-contain <img> element,
 * accounting for uniform scaling and centered letterbox/pillarbox offsets.
 */
export function computeContainedImageRect(
  elementWidth: number,
  elementHeight: number,
  naturalWidth: number,
  naturalHeight: number,
): ContainedImageRect | null {
  const dims = [elementWidth, elementHeight, naturalWidth, naturalHeight];
  if (!dims.every((v) => typeof v === 'number' && Number.isFinite(v) && v > 0)) {
    return null;
  }

  const scale = Math.min(elementWidth / naturalWidth, elementHeight / naturalHeight);
  const contentWidth = naturalWidth * scale;
  const contentHeight = naturalHeight * scale;
  const offsetX = (elementWidth - contentWidth) / 2;
  const offsetY = (elementHeight - contentHeight) / 2;

  return {
    scale,
    contentWidth,
    contentHeight,
    offsetX,
    offsetY,
  };
}

/**
 * Map a bounding box in natural image pixel coordinates [0, naturalWidth] x [0, naturalHeight]
 * into CSS pixel coordinates relative to the <img> element box.
 */
export function mapBboxToOverlayRect(
  bbox: number[] | null | undefined,
  metrics: ImageRenderMetrics | null | undefined,
): OverlayRect | null {
  if (!metrics || !isValidBbox(bbox)) {
    return null;
  }

  const rect = computeContainedImageRect(
    metrics.clientWidth,
    metrics.clientHeight,
    metrics.naturalWidth,
    metrics.naturalHeight,
  );
  if (!rect) {
    return null;
  }

  const minX = Math.min(bbox[0], bbox[2]);
  const minY = Math.min(bbox[1], bbox[3]);
  const maxX = Math.max(bbox[0], bbox[2]);
  const maxY = Math.max(bbox[1], bbox[3]);

  const cx1 = Math.max(0, Math.min(metrics.naturalWidth, minX));
  const cy1 = Math.max(0, Math.min(metrics.naturalHeight, minY));
  const cx2 = Math.max(0, Math.min(metrics.naturalWidth, maxX));
  const cy2 = Math.max(0, Math.min(metrics.naturalHeight, maxY));

  if (cx1 >= cx2 || cy1 >= cy2) {
    return null;
  }

  return {
    left: rect.offsetX + cx1 * rect.scale,
    top: rect.offsetY + cy1 * rect.scale,
    width: (cx2 - cx1) * rect.scale,
    height: (cy2 - cy1) * rect.scale,
  };
}

function matchesActiveImage(
  itemImageId: string | null | undefined,
  activeImageId: string | null | undefined,
  totalImages: number,
): boolean {
  if (!activeImageId) {
    return false;
  }
  if (itemImageId != null && itemImageId !== '') {
    return itemImageId === activeImageId;
  }
  // Legacy single-image records without stored image provenance belong to the sole image;
  // multi-image inspections must never guess which image owns an unattributed box.
  return totalImages === 1;
}

/**
 * Filter declaration and evidence bounding boxes down to only those belonging
 * to the currently active inspection image.
 */
export function getOverlaysForActiveImage(
  declarations: DeclarationResponse[],
  evidence: EvidenceResponse[],
  activeImageId: string | null | undefined,
  totalImages: number,
): OverlayBoxItem[] {
  if (!activeImageId) {
    return [];
  }

  const items: OverlayBoxItem[] = [];
  const seenDeclarationBboxes = new Set<string>();

  for (const dec of declarations) {
    if (!isValidBbox(dec.bounding_box)) {
      continue;
    }
    if (!matchesActiveImage(dec.source_image_id, activeImageId, totalImages)) {
      continue;
    }
    const bboxTuple: [number, number, number, number] = [
      dec.bounding_box[0],
      dec.bounding_box[1],
      dec.bounding_box[2],
      dec.bounding_box[3],
    ];
    seenDeclarationBboxes.add(`${dec.field_name}:${bboxTuple.join(',')}`);
    items.push({
      id: `decl-${dec.id}`,
      label: dec.field_name.replace(/_/g, ' '),
      sublabel: dec.raw_value,
      bbox: bboxTuple,
      kind: 'declaration',
      status: dec.extraction_status,
    });
  }

  for (const ev of evidence) {
    if (!isValidBbox(ev.bounding_box)) {
      continue;
    }
    if (!matchesActiveImage(ev.image_id, activeImageId, totalImages)) {
      continue;
    }
    const bboxTuple: [number, number, number, number] = [
      ev.bounding_box[0],
      ev.bounding_box[1],
      ev.bounding_box[2],
      ev.bounding_box[3],
    ];
    const declKey = ev.declaration_reference
      ? `${ev.declaration_reference}:${bboxTuple.join(',')}`
      : null;
    if (declKey && seenDeclarationBboxes.has(declKey)) {
      continue;
    }
    items.push({
      id: `ev-${ev.id}`,
      label: ev.rule_id || ev.evidence_type,
      sublabel: ev.ocr_text || ev.description,
      bbox: bboxTuple,
      kind: 'evidence',
      status: ev.evidence_type,
    });
  }

  return items;
}
