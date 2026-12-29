"""Unit and coordinate-provenance tests for W1 enhanced OCR preprocessing (ocr_api/enhance.py & engine.py)."""

import os
import re

import cv2
import numpy as np
import pytest

from ocr_api.paddle_engine import OCREngine
from ocr_api.enhance import (
    only_new_text,
    apply_unsharp_enhance,
    assess_quality,
    build_crop_affine,
    merge_detections,
    plan_orientation_retries,
    plan_rois,
    plan_tiles,
)
from ocr_api.geometry import apply_affine, bbox_iou, bbox_to_corners, invert_polygon, polygon_to_bbox


def _encode_png(img_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img_bgr)
    assert ok
    return buf.tobytes()


def _make_engine(mock_ocr, *, enhanced: bool) -> OCREngine:
    eng = object.__new__(OCREngine)
    eng.initialized = True
    eng.ocr = mock_ocr
    eng.version = "test_mock"
    eng.enhanced = enhanced
    return eng


@pytest.mark.parametrize("rot_cw", [0, 90, 180, 270])
@pytest.mark.parametrize("scale", [1.0, 1.5, 2.0])
def test_build_crop_affine_round_trip_within_1px(rot_cw, scale):
    x0, y0, crop_w, crop_h = 135, 220, 420, 310
    aff = build_crop_affine(
        x0=x0,
        y0=y0,
        scale_x=scale,
        scale_y=scale,
        rot_cw=rot_cw,
        crop_w=crop_w,
        crop_h=crop_h,
    )
    orig_box = [180.0, 260.0, 360.0, 325.0]
    fwd_poly = apply_affine(bbox_to_corners(orig_box), aff, allow_negative=True)
    # Round to integer pixels as PaddleOCR detection polygons would be
    fwd_poly_int = [[round(pt[0]), round(pt[1])] for pt in fwd_poly]

    inv_poly = invert_polygon(fwd_poly_int, affine_matrix=aff, allow_negative=True)
    restored = polygon_to_bbox(inv_poly, allow_negative=True)
    for r, o in zip(restored, orig_box):
        assert abs(r - o) <= 1.0


def test_enhanced_mocked_multi_pass_coordinate_provenance():
    w, h = 2200, 1600
    # Ground-truth regions placed across the full image:
    gt_full = [100, 100, 460, 180]
    gt_vert = [1800, 250, 1840, 620]      # vertical box (h >= 2*w) in right strip
    gt_inv = [300, 1200, 520, 1230]       # tiny low-conf coding string

    p1_blks = [
        {"text": "BRAND HERO", "confidence": 0.99, "bbox": gt_full},
        {"text": "X", "confidence": 0.55, "bbox": gt_vert},
        {"text": "62/800", "confidence": 0.55, "bbox": gt_inv},
    ]
    tile_boxes = plan_tiles(w, h, p1_blks)
    ori_plans = plan_orientation_retries(p1_blks, w, h)
    roi_boxes = plan_rois(p1_blks, w, h)
    assert len(tile_boxes) >= 1
    assert len(ori_plans) >= 1

    inv_plan = next(p for p in ori_plans if p["kind"] == "inverted")
    ix0, iy0, ix1, iy1 = inv_plan["crop"]

    class MultiPassMockOCR:
        def __init__(self):
            self.tile_idx = 0
            self.ori_seen = False

        def ocr(self, image, **kwargs):
            dpr = {"output_img": image}
            ih, iw = image.shape[:2]
            if kwargs.get("use_doc_orientation_classify"):
                dpr["angle"] = 0
                dpr["model_settings"] = {"use_doc_orientation_classify": True, "use_doc_unwarping": False}
                sx_p1, sy_p1 = float(iw) / float(w), float(ih) / float(h)
                aff_p1 = [[sx_p1, 0.0, 0.0], [0.0, sy_p1, 0.0]]
                return [{
                    "doc_preprocessor_res": dpr,
                    "rec_texts": ["BRAND HERO", "X", "62/800"],
                    "rec_scores": [0.99, 0.55, 0.55],
                    "rec_polys": [
                        [list(p) for p in apply_affine(bbox_to_corners(gt_full), aff_p1, allow_negative=True)],
                        [list(p) for p in apply_affine(bbox_to_corners(gt_vert), aff_p1, allow_negative=True)],
                        [list(p) for p in apply_affine(bbox_to_corners(gt_inv), aff_p1, allow_negative=True)],
                    ],
                }]

            # Inverted 180 retry matches exact scaled inverted plan dimensions BEFORE tile/ROI passes
            exp_is = min(2.0, 1280.0 / float(max(ix1 - ix0, iy1 - iy0)))
            exp_iw = max(1, int(round((ix1 - ix0) * exp_is)))
            exp_ih = max(1, int(round((iy1 - iy0) * exp_is)))
            if not self.ori_seen and (iw, ih) == (exp_iw, exp_ih):
                self.ori_seen = True
                aff = build_crop_affine(ix0, iy0, float(exp_iw) / float(ix1 - ix0), float(exp_ih) / float(iy1 - iy0), 180, ix1 - ix0, iy1 - iy0)
                poly = [list(p) for p in apply_affine(bbox_to_corners(gt_inv), aff, allow_negative=True)]
                return [{"doc_preprocessor_res": dpr, "rec_texts": ["08/29"], "rec_scores": [0.91], "rec_polys": [poly]}]

            # Tile passes run sequentially in tile_boxes order (capped to max_dim=1280)
            if self.tile_idx < len(tile_boxes):
                tx0, ty0, tx1, ty1 = tile_boxes[self.tile_idx]
                tw, th = tx1 - tx0, ty1 - ty0
                ts = min(1.0, 1280.0 / float(max(tw, th)))
                exp_tw = max(1, int(round(tw * ts)))
                exp_th = max(1, int(round(th * ts)))
                if (iw, ih) == (exp_tw, exp_th):
                    self.tile_idx += 1
                    gt_t = [120, 400, 320, 445]
                    if gt_t[0] >= tx0 and gt_t[2] <= tx1 and gt_t[1] >= ty0 and gt_t[3] <= ty1:
                        aff = build_crop_affine(tx0, ty0, float(iw) / float(tw), float(ih) / float(th), 0, tw, th)
                        poly = [list(p) for p in apply_affine(bbox_to_corners(gt_t), aff, allow_negative=True)]
                        return [{"doc_preprocessor_res": dpr, "rec_texts": ["MRP Rs. 99.00"], "rec_scores": [0.96], "rec_polys": [poly]}]

            # ROI pass: map a separate box inside the last matching ROI
            for rx0, ry0, rx1, ry1 in roi_boxes:
                rw, rh = rx1 - rx0, ry1 - ry0
                rs = min(2.0, 1280.0 / float(max(rw, rh)))
                if (iw, ih) == (max(1, int(round(rw * rs))), max(1, int(round(rh * rs)))):
                    gt_r = [max(rx0, gt_inv[0] + 5), max(ry0, gt_inv[1] - 25), min(rx1, gt_inv[0] + 160), max(ry0 + 15, gt_inv[1] - 5)]
                    if gt_r[0] < gt_r[2] and gt_r[1] < gt_r[3]:
                        aff = build_crop_affine(rx0, ry0, float(iw) / float(rw), float(ih) / float(rh), 0, rw, rh)
                        poly = [list(p) for p in apply_affine(bbox_to_corners(gt_r), aff, allow_negative=True)]
                        return [{"doc_preprocessor_res": dpr, "rec_texts": ["ROI_OK"], "rec_scores": [0.92], "rec_polys": [poly]}]

            return [{"doc_preprocessor_res": dpr, "rec_texts": [], "rec_scores": [], "rec_polys": []}]

    eng = _make_engine(MultiPassMockOCR(), enhanced=True)
    img = np.full((h, w, 3), 240, dtype=np.uint8)
    detailed = eng.extract_text_detailed(_encode_png(img))
    blocks = detailed["blocks"]

    by_txt = {b["text"]: b for b in blocks}
    assert "MRP Rs. 99.00" in by_txt
    assert all(abs(a - b) <= 1 for a, b in zip(by_txt["MRP Rs. 99.00"]["bbox"], [120, 400, 320, 445]))
    assert "08/29" in by_txt
    assert all(abs(a - b) <= 2 for a, b in zip(by_txt["08/29"]["bbox"], gt_inv))
    for b in blocks:
        x1, y1, x2, y2 = b["bbox"]
        assert 0 <= x1 < x2 <= w and 0 <= y1 < y2 <= h
    assert detailed["metrics"]["mode"] == "enhanced"
    assert detailed["metrics"]["tiles_run"] >= 1


def test_merge_detections_geometric_and_distinct_locations():
    raw = [
        {"text": "MRP Rs. 50", "confidence": 0.91, "bbox": [100, 100, 240, 140], "ocr_pass": "full"},
        {"text": "MRP Rs. 50", "confidence": 0.96, "bbox": [102, 101, 238, 139], "ocr_pass": "tile"},  # duplicate -> replaces full
        {"text": "MRP Rs. 50", "confidence": 0.92, "bbox": [100, 900, 240, 940], "ocr_pass": "tile"},  # distinct location -> KEEP
        {"text": "Pvt. Ltd.", "confidence": 0.85, "bbox": [310, 200, 390, 230], "ocr_pass": "full"},
        {"text": "Aurela Foods Pvt. Ltd.", "confidence": 0.94, "bbox": [120, 198, 400, 232], "ocr_pass": "roi"},  # superstring -> replace
    ]
    merged, dup_count = merge_detections(raw)
    assert dup_count == 2
    assert len(merged) == 3
    mrps = [b for b in merged if b["text"] == "MRP Rs. 50"]
    assert len(mrps) == 2
    assert mrps[0]["confidence"] == 0.96
    assert any(b["text"] == "Aurela Foods Pvt. Ltd." for b in merged)


def test_merge_detections_preserves_crisp_pass1_and_caps_upscale_max_dim():
    # Low-confidence secondary pass must not clobber crisp 0.999 Pass-1 block with 1-char noise
    raw = [
        {"text": "10.6", "confidence": 0.999, "bbox": [845, 158, 871, 178], "ocr_pass": "full"},
        {"text": "10.60", "confidence": 0.746, "bbox": [846, 157, 874, 180], "ocr_pass": "edge_strip"},
        {"text": "594kJ/", "confidence": 0.995, "bbox": [200, 120, 290, 145], "ocr_pass": "full"},
        {"text": "594KJ1", "confidence": 0.72, "bbox": [201, 120, 292, 146], "ocr_pass": "roi"},
    ]
    merged, dup_count = merge_detections(raw)
    assert dup_count == 2
    texts = {b["text"] for b in merged}
    assert texts == {"10.6", "594kJ/"}

    # Tall/large crops must stay capped at max_dim=1280 while preserving exact scale ratios
    tall = np.zeros((4080, 900, 3), dtype=np.uint8)
    out_tall, sx_t, sy_t = apply_unsharp_enhance(tall, scale=2.0, max_dim=1280)
    assert max(out_tall.shape[:2]) == 1280
    assert (out_tall.shape[1], out_tall.shape[0]) == (282, 1280)
    assert abs(sx_t - 282.0 / 900.0) < 1e-6 and abs(sy_t - 1280.0 / 4080.0) < 1e-6

    med = np.zeros((1000, 600, 3), dtype=np.uint8)
    out_med, sx_m, sy_m = apply_unsharp_enhance(med, scale=2.0, max_dim=1280)
    assert max(out_med.shape[:2]) == 1280
    assert abs(sx_m - sy_m) < 0.01 and sx_m < 2.0


def test_plan_gating_rules():
    # Small image with normal text triggers neither tiles nor ROIs
    small_blks = [{"text": "Zentro Drink", "confidence": 0.96, "bbox": [40, 40, 220, 90]}]
    assert plan_tiles(600, 400, small_blks) == []
    assert plan_rois(small_blks, 600, 400) == []

    # Large image with small text triggers tiles + ROI + rot90 + rot180
    large_blks = [
        {"text": "MRP:", "confidence": 0.72, "bbox": [100, 100, 160, 118]},       # small + low conf + keyword
        {"text": "VERT", "confidence": 0.65, "bbox": [2200, 100, 2230, 320]},   # h >= 2*w
        {"text": "62/800", "confidence": 0.62, "bbox": [500, 800, 620, 825]},   # low conf numeric/date
    ]
    assert len(plan_tiles(2400, 1800, large_blks)) == 4
    assert len(plan_rois(large_blks, 2400, 1800)) >= 1
    oris = plan_orientation_retries(large_blks, 2400, 1800)
    kinds = {o["kind"] for o in oris}
    assert "vertical" in kinds and "inverted" in kinds


def test_assess_quality_sharp_blur_and_glare():
    # Sharp checkerboard image (high Laplacian variance)
    sharp = np.full((900, 1200, 3), 180, dtype=np.uint8)
    for y in range(100, 700, 40):
        cv2.putText(sharp, "AURELA HERBAL SERUM MRP 199", (80, y), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (20, 20, 20), 2)
    assert "SEVERE_BLUR" not in assess_quality(sharp, [])
    assert "GLARE" not in assess_quality(sharp, [])

    # Heavily blurred image -> SEVERE_BLUR
    blurred = cv2.GaussianBlur(sharp, (31, 31), 9.0)
    assert "SEVERE_BLUR" in assess_quality(blurred, [])

    # Textured gray image with strong specular white ellipse -> GLARE
    base = np.full((900, 1200, 3), 110, dtype=np.uint8)
    cv2.putText(base, "ZENTRO", (50, 120), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (20, 20, 20), 2)
    cv2.ellipse(base, (600, 450), (320, 200), 0, 0, 360, (255, 255, 255), -1)
    assert "GLARE" in assess_quality(base, [])

    # Low resolution + unreadable keyword region
    tiny = np.full((400, 500, 3), 255, dtype=np.uint8)
    warns = assess_quality(tiny, [{"text": "MRP", "confidence": 0.41, "bbox": [10, 10, 50, 30]}])
    assert "LOW_RESOLUTION" in warns
    assert any(w.startswith("UNREADABLE_DECLARATION_REGION:") for w in warns)


def test_legacy_mode_toggle_preserves_exact_three_calls():
    calls = []

    class RecordingOCR:
        def ocr(self, image, **kwargs):
            calls.append((image.shape[:2], kwargs))
            return [{
                "doc_preprocessor_res": {
                    "angle": 0,
                    "model_settings": {"use_doc_orientation_classify": True, "use_doc_unwarping": False}
                    if kwargs.get("use_doc_orientation_classify")
                    else {"use_doc_orientation_classify": False, "use_doc_unwarping": False},
                    "output_img": image,
                },
                "rec_texts": [],
                "rec_scores": [],
                "rec_polys": [],
            }]

    eng = _make_engine(RecordingOCR(), enhanced=False)
    img = np.full((400, 600, 3), 255, dtype=np.uint8)
    blocks, _ = eng.extract_text(_encode_png(img))
    assert blocks == []
    assert [c[0] for c in calls] == [(400, 600), (360, 800), (360, 800)]


@pytest.mark.skipif(os.environ.get("RUN_PADDLE_SMOKE") != "1", reason="Live PaddleOCR smoke test gated by RUN_PADDLE_SMOKE=1")
def test_live_paddle_smoke_2400x1800_and_180_patch():
    canvas = np.full((1800, 2400, 3), 255, dtype=np.uint8)
    cv2.putText(canvas, "MRP Rs. 45.00", (120, 220), cv2.FONT_HERSHEY_SIMPLEX, 2.0, (0, 0, 0), 4)
    patch = np.full((140, 420, 3), 255, dtype=np.uint8)
    cv2.putText(patch, "EXP 11/2028", (20, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (0, 0, 0), 3)
    patch_rot = cv2.rotate(patch, cv2.ROTATE_180)
    canvas[1300:1440, 1400:1820] = patch_rot

    eng = OCREngine()
    eng.enhanced = True
    detailed = eng.extract_text_detailed(_encode_png(canvas))
    texts = " ".join(b["text"] for b in detailed["blocks"])
    assert re.search(r"45", texts)
    assert any(bbox_iou(b["bbox"], [100, 140, 650, 260]) >= 0.3 for b in detailed["blocks"] if "45" in b["text"])


def test_edge_strip_suffix_preserves_full_ingredient_line():
    full = {"text": "Ingredients: wheat flour, sugar, salt", "bbox": [10, 10, 360, 30],
            "confidence": .81, "ocr_pass": "full"}
    suffix = {"text": "sugar, salt", "bbox": [250, 10, 360, 30],
              "confidence": .999, "ocr_pass": "edge_strip"}
    assert merge_detections([full, suffix]) == ([full], 1)
    assert merge_detections([suffix, full]) == ([full], 1)
    assert merge_detections([dict(full, confidence=.50), suffix]) == ([suffix], 1)


def test_edge_strip_clipped_letters_preserve_isolated_text_and_dates():
    from ocr_api.enhance import merge_detections

    detected = [
        {"text": "Product manufacturer", "bbox": [10, 10, 100, 30], "confidence": .98, "ocr_pass": "full"},
        {"text": "r", "bbox": [92, 9, 102, 28], "confidence": .96, "ocr_pass": "edge_strip"},
        {"text": "7", "bbox": [94, 9, 104, 28], "confidence": .90, "ocr_pass": "edge_strip"},
        {"text": "XL", "bbox": [100, 90, 120, 110], "confidence": .93, "ocr_pass": "edge_strip"},
    ]
    merged, removed = merge_detections(detected)
    assert [b["text"] for b in merged] == ["Product manufacturer", "7", "XL"]
    assert removed == 1


def test_small_copy_pass_reads_the_reduced_photo_and_maps_boxes_back(monkeypatch):
    class SmallCopyOCR:
        def __init__(self):
            self.sizes = []

        def ocr(self, image, **kwargs):
            h, w = image.shape[:2]
            self.sizes.append((w, h))
            dpr = {"output_img": image, "angle": 0, "model_settings": {
                "use_doc_orientation_classify": bool(kwargs.get("use_doc_orientation_classify")),
                "use_doc_unwarping": False}}
            found = [] if (w, h) != (448, 112) else [("DATE 01/02/2030", [112, 56, 336, 70])]
            return [{"doc_preprocessor_res": dpr,
                     "rec_texts": [text for text, _ in found], "rec_scores": [0.95] * len(found),
                     "rec_polys": [bbox_to_corners(box) for _, box in found]}]

    photo = _encode_png(np.full((320, 1280, 3), 240, dtype=np.uint8))
    engine = _make_engine(SmallCopyOCR(), enhanced=True)
    result = engine.extract_text_detailed(photo)
    block = next(b for b in result["blocks"] if b["text"] == "DATE 01/02/2030")
    assert block["ocr_pass"] == "lowres"
    assert (448, 112) in engine.ocr.sizes
    assert all(abs(a - b) <= 2 for a, b in zip(block["bbox"], [320, 160, 960, 200]))

    monkeypatch.setattr("ocr_api.paddle_engine.settings.OCR_LOWRES_MAX_SIDE", 0)
    engine = _make_engine(SmallCopyOCR(), enhanced=True)
    assert not engine.extract_text_detailed(photo)["blocks"]
    assert (448, 112) not in engine.ocr.sizes


def test_small_copy_adds_only_text_that_was_not_read_at_that_place():
    earlier = [{"text": "GREEN LEAF TEA", "bbox": [100, 100, 500, 160]},
               {"text": "42.50 ONLY", "bbox": [600, 100, 800, 140]}]
    later = [{"text": "GREENLEAF TEA", "bbox": [95, 92, 505, 168]},
             {"text": "RS.42.50 ONLY", "bbox": [560, 98, 800, 142]},
             {"text": "DATE 01/02/2030", "bbox": [100, 300, 600, 340]}]
    assert [block["text"] for block in only_new_text(later, earlier)] == ["RS.42.50 ONLY", "DATE 01/02/2030"]
