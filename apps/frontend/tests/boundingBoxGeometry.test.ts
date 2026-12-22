import assert from 'node:assert/strict';
import test from 'node:test';

import type { DeclarationResponse, EvidenceResponse } from '../src/api/types.ts';
import {
  computeContainedImageRect,
  getOverlaysForActiveImage,
  mapBboxToOverlayRect,
} from '../src/components/ui/boundingBoxGeometry.ts';

test('computeContainedImageRect handles uniform fit and object-contain letterboxing', () => {
  const exact = computeContainedImageRect(400, 300, 800, 600);
  assert.deepEqual(exact, {
    scale: 0.5,
    contentWidth: 400,
    contentHeight: 300,
    offsetX: 0,
    offsetY: 0,
  });

  // Portrait image (1000x2000) in a 384x400 box -> width pillarboxed
  const portrait = computeContainedImageRect(384, 400, 1000, 2000);
  assert.deepEqual(portrait, {
    scale: 0.2,
    contentWidth: 200,
    contentHeight: 400,
    offsetX: 92,
    offsetY: 0,
  });

  // Landscape image (2000x1000) in a 400x400 box -> height letterboxed
  const landscape = computeContainedImageRect(400, 400, 2000, 1000);
  assert.deepEqual(landscape, {
    scale: 0.2,
    contentWidth: 400,
    contentHeight: 200,
    offsetX: 0,
    offsetY: 100,
  });
});

test('mapBboxToOverlayRect maps natural coords over letterboxed and resized image elements', () => {
  const portraitMetrics = {
    clientWidth: 384,
    clientHeight: 400,
    naturalWidth: 1000,
    naturalHeight: 2000,
  };
  const rect = mapBboxToOverlayRect([100, 200, 600, 400], portraitMetrics);
  assert.deepEqual(rect, {
    left: 112,
    top: 40,
    width: 100,
    height: 40,
  });

  // Responsive shrink scales proportionally while preserving relative alignment
  const shrunkMetrics = {
    clientWidth: 192,
    clientHeight: 200,
    naturalWidth: 1000,
    naturalHeight: 2000,
  };
  const shrunkRect = mapBboxToOverlayRect([100, 200, 600, 400], shrunkMetrics);
  assert.deepEqual(shrunkRect, {
    left: 56,
    top: 20,
    width: 50,
    height: 20,
  });

  // Out-of-bounds boxes return null without crashing
  assert.equal(mapBboxToOverlayRect([1500, 100, 1700, 200], portraitMetrics), null);
});

test('getOverlaysForActiveImage strictly filters boxes by active image in multi-image scans', () => {
  const declarations: DeclarationResponse[] = [
    {
      id: 'd1',
      field_name: 'MRP',
      raw_value: 'Rs. 100',
      normalized_value: 100,
      normalized_unit: 'INR',
      confidence: 0.98,
      extraction_status: 'FOUND',
      bounding_box: [10, 20, 100, 50],
      source_image_id: 'img-1',
    },
    {
      id: 'd2',
      field_name: 'MANUFACTURER',
      raw_value: 'Acme Corp',
      normalized_value: 'Acme Corp',
      normalized_unit: null,
      confidence: 0.95,
      extraction_status: 'FOUND',
      bounding_box: [50, 80, 300, 130],
      source_image_id: 'img-2',
    },
    {
      id: 'd3',
      field_name: 'COUNTRY_OF_ORIGIN',
      raw_value: 'India',
      normalized_value: 'India',
      normalized_unit: null,
      confidence: 0.9,
      extraction_status: 'FOUND',
      bounding_box: [20, 200, 150, 230],
      source_image_id: null,
    },
  ];

  const evidence: EvidenceResponse[] = [
    {
      id: 'e1',
      evidence_id_ai: 'E1',
      evidence_type: 'DECLARATION_EVIDENCE',
      ocr_text: 'Acme Corp',
      bounding_box: [50, 80, 300, 130],
      image_id: 'img-2',
      declaration_reference: 'MANUFACTURER',
      rule_id: 'LM-005',
      description: 'Mfg on back panel',
    },
    {
      id: 'e2',
      evidence_id_ai: 'E2',
      evidence_type: 'TEXT_EVIDENCE',
      ocr_text: 'Side lot',
      bounding_box: [400, 200, 520, 260],
      image_id: 'img-2',
      declaration_reference: null,
      rule_id: 'LM-006',
      description: 'Side panel evidence',
    },
  ];

  const overlaysImg1 = getOverlaysForActiveImage(declarations, evidence, 'img-1', 2);
  assert.equal(overlaysImg1.length, 1);
  assert.equal(overlaysImg1[0].id, 'decl-d1');

  const overlaysImg2 = getOverlaysForActiveImage(declarations, evidence, 'img-2', 2);
  // Deduplicates e1 since d2 already represents MANUFACTURER on the same bbox, keeps d2 + e2
  assert.deepEqual(
    overlaysImg2.map((o) => o.id),
    ['decl-d2', 'ev-e2'],
  );

  // Single-image legacy fallback includes null source_image_id declarations
  const singleImageOverlays = getOverlaysForActiveImage([declarations[2]], [], 'only-img', 1);
  assert.equal(singleImageOverlays.length, 1);
  assert.equal(singleImageOverlays[0].id, 'decl-d3');
});
