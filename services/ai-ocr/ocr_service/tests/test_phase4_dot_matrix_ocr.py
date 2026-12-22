"""Phase 4 unit, coordinate-provenance, and engine wiring tests for W1 targeted dot-matrix OCR."""

import cv2
import numpy as np

from ocr_api.paddle_engine import OCREngine
from ocr_api.enhance import (
    apply_dot_matrix_enhance,
    build_crop_affine,
    merge_detections,
    plan_dot_matrix_rois,
)
from ocr_api.geometry import apply_affine, bbox_to_corners, invert_polygon, polygon_to_bbox


def _encode_png(img_bgr: np.ndarray) -> bytes:
    ok, buf = cv2.imencode(".png", img_bgr)
    assert ok
    return buf.tobytes()


def test_apply_dot_matrix_enhance_preserves_scale_and_invert_polarity():
    # Light crop with dark dotted pattern
    crop = np.full((60, 180, 3), 235, dtype=np.uint8)
    for x in range(20, 140, 6):
        cv2.circle(crop, (x, 30), 2, (30, 30, 30), -1)

    out_light, sx, sy = apply_dot_matrix_enhance(crop, scale=3.0, max_dim=1280, invert=False)
    assert out_light.shape == (180, 540, 3)
    assert abs(sx - 3.0) < 1e-6
    assert abs(sy - 3.0) < 1e-6

    # Dark strip with pale/bright inkjet dots
    dark_crop = np.full((60, 180, 3), 25, dtype=np.uint8)
    for x in range(20, 140, 6):
        cv2.circle(dark_crop, (x, 30), 2, (220, 220, 220), -1)

    out_inv, sx_i, sy_i = apply_dot_matrix_enhance(dark_crop, scale=3.0, max_dim=1280, invert=True)
    assert out_inv.shape == (180, 540, 3)
    assert abs(sx_i - 3.0) < 1e-6
    assert abs(sy_i - 3.0) < 1e-6
    # Inverted output renders dark coding background as light paper around dark ink
    assert float(out_inv.mean()) > float(dark_crop.mean())


def test_dot_matrix_affine_round_trip_within_1px():
    crop = np.full((80, 220, 3), 240, dtype=np.uint8)
    _, sx, sy = apply_dot_matrix_enhance(crop, scale=3.0, max_dim=1280, invert=False)
    x0, y0 = 145, 290
    aff = build_crop_affine(
        x0=x0,
        y0=y0,
        scale_x=sx,
        scale_y=sy,
        rot_cw=0,
        crop_w=crop.shape[1],
        crop_h=crop.shape[0],
    )
    orig_box = [170.0, 310.0, 320.0, 352.0]
    fwd_poly = apply_affine(bbox_to_corners(orig_box), aff, allow_negative=True)
    fwd_int = [[round(pt[0]), round(pt[1])] for pt in fwd_poly]
    inv_poly = invert_polygon(fwd_int, affine_matrix=aff, allow_negative=True)
    restored = polygon_to_bbox(inv_poly, allow_negative=True)
    for r, o in zip(restored, orig_box):
        assert abs(r - o) <= 1.0


def test_plan_dot_matrix_rois_triggers_and_abstains():
    w, h = 1600, 1200

    # Clean high-confidence non-coding text must NOT trigger dot-matrix ROI retries
    clean_blocks = [
        {"text": "Aurela Botanical Serum", "confidence": 0.99, "bbox": [200, 180, 920, 260]},
        {"text": "DERMATOLOGIST TESTED", "confidence": 0.98, "bbox": [220, 300, 760, 340]},
        {"text": "Mild Daily Cleanser", "confidence": 0.99, "bbox": [220, 360, 680, 410]},
    ]
    assert plan_dot_matrix_rois(clean_blocks, w, h) == []

    # Pointer without inline value, smeared MRP, and hash-prefixed low-conf coding stamp must trigger
    dirty_blocks = [
        {"text": "Mfd.", "confidence": 0.99, "bbox": [120, 820, 210, 860]},
        {"text": "MRP.2", "confidence": 0.87, "bbox": [120, 700, 240, 740]},
        {"text": "Y03/24.#02/25", "confidence": 0.89, "bbox": [640, 820, 890, 865]},
        {"text": "FOR *MRP SEE CODING AREA", "confidence": 0.98, "bbox": [950, 420, 1420, 465]},
    ]
    plans = plan_dot_matrix_rois(dirty_blocks, w, h, max_rois=3)
    assert 1 <= len(plans) <= 3
    for p in plans:
        rx1, ry1, rx2, ry2 = p["crop"]
        assert 0 <= rx1 < rx2 <= w
        assert 0 <= ry1 < ry2 <= h


def test_merge_detections_dot_matrix_agreement_and_digit_upgrade():
    # Matching text across passes increments variant_agreement and preserves recovery flag
    same_blocks = [
        {"text": "05/2025", "confidence": 0.86, "bbox": [100, 200, 240, 240], "ocr_pass": "full"},
        {
            "text": "05/2025",
            "confidence": 0.89,
            "bbox": [102, 201, 241, 241],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
    ]
    kept_same, dups = merge_detections(same_blocks)
    assert len(kept_same) == 1
    assert dups == 1
    assert kept_same[0]["variant_agreement"] == 2
    assert kept_same[0]["is_dot_matrix_recovery"] is True

    # Smeared short MRP upgraded to full multi-digit price by dot_matrix_roi
    upgrade_blocks = [
        {"text": "MRP.2", "confidence": 0.90, "bbox": [200, 300, 340, 345], "ocr_pass": "full"},
        {
            "text": "MRP Rs. 10.00",
            "confidence": 0.85,
            "bbox": [198, 298, 345, 347],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
        {
            "text": "NET WT 100g",
            "confidence": 0.98,
            "bbox": [600, 300, 820, 345],
            "ocr_pass": "full",
        },
    ]
    kept_up, _ = merge_detections(upgrade_blocks)
    assert len(kept_up) == 2
    assert any(b["text"] == "MRP Rs. 10.00" for b in kept_up)

    # Higher-confidence dot-matrix date replaces misread slash date on identical box
    date_blocks = [
        {"text": "Y03/24.#02/25", "confidence": 0.88, "bbox": [400, 500, 620, 545], "ocr_pass": "full"},
        {
            "text": "Y03/24.#02/26",
            "confidence": 0.92,
            "bbox": [401, 501, 619, 544],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
    ]
    kept_date, _ = merge_detections(date_blocks)
    assert len(kept_date) == 1
    assert kept_date[0]["text"] == "Y03/24.#02/26"


def test_engine_extract_text_detailed_runs_dot_matrix_roi_with_exact_bounds():
    w, h = 1000, 800
    img = np.full((h, w, 3), 240, dtype=np.uint8)

    class _MockPaddleOCR:
        def __init__(self):
            self.calls = 0

        def ocr(self, arr, **kwargs):
            self.calls += 1
            ch, cw = arr.shape[:2]
            dpr = {
                "angle": 0,
                "model_settings": {
                    "use_doc_orientation_classify": bool(kwargs.get("use_doc_orientation_classify", False)),
                    "use_doc_unwarping": False,
                },
                "output_img": arr,
            }
            if self.calls == 1:
                return [{
                    "doc_preprocessor_res": dpr,
                    "rec_texts": ["MRP.2", "Mfd."],
                    "rec_scores": [0.88, 0.99],
                    "rec_polys": [
                        [[100, 600], [220, 600], [220, 640], [100, 640]],
                        [[100, 660], [190, 660], [190, 700], [100, 700]],
                    ],
                }]
            # Return centered box inside crop
            return [{
                "doc_preprocessor_res": dpr,
                "rec_texts": ["MRP Rs. 10.00"],
                "rec_scores": [0.86],
                "rec_polys": [
                    [[round(cw * 0.2), round(ch * 0.2)], [round(cw * 0.7), round(ch * 0.2)], [round(cw * 0.7), round(ch * 0.7)], [round(cw * 0.2), round(ch * 0.7)]],
                ],
            }]

    eng = object.__new__(OCREngine)
    eng.initialized = True
    eng.ocr = _MockPaddleOCR()
    eng.version = "mock_v6"
    eng.enhanced = True

    res = eng.extract_text_detailed(_encode_png(img))
    assert res["metrics"]["dot_matrix_rois_run"] >= 1
    assert any(b["text"] == "MRP Rs. 10.00" for b in res["blocks"])
    for blk in res["blocks"]:
        x1, y1, x2, y2 = blk["bbox"]
        assert 0.0 <= x1 < x2 <= float(w)
        assert 0.0 <= y1 < y2 <= float(h)
