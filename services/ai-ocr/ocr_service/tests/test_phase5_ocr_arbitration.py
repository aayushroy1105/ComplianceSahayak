"""Phase 5 W1 OCR arbitration and dot-matrix ROI planner tests (synthetic fixtures only)."""

import sys
from pathlib import Path

OCR_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(OCR_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(OCR_SERVICE_ROOT))

from ocr_api.enhance import merge_detections, plan_dot_matrix_rois  # noqa: E402


def test_w1_high_conf_structured_date_and_mrp_resist_unstructured_dot_matrix_overwrite():
    # Crisp slash date from full pass (conf >= 0.90) must not be replaced by noisier dot_matrix_roi digit string
    date_blocks = [
        {
            "text": "08/11/2024",
            "confidence": 0.991,
            "bbox": [420.0, 610.0, 640.0, 650.0],
            "ocr_pass": "full",
        },
        {
            "text": "0811112024",
            "confidence": 0.932,
            "bbox": [418.0, 608.0, 642.0, 652.0],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
    ]
    kept_date, dups_date = merge_detections(date_blocks)
    assert dups_date == 1
    assert len(kept_date) == 1
    assert kept_date[0]["text"] == "08/11/2024"
    assert kept_date[0]["ocr_pass"] == "full"

    # Crisp dotted currency MRP (conf >= 0.90) must not be corrupted by unstructured dot_matrix_roi digits
    mrp_blocks = [
        {
            "text": "Rs. 149.00",
            "confidence": 0.96,
            "bbox": [120.0, 480.0, 310.0, 520.0],
            "ocr_pass": "full",
        },
        {
            "text": "149000",
            "confidence": 0.91,
            "bbox": [121.0, 481.0, 311.0, 521.0],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
    ]
    kept_mrp, _ = merge_detections(mrp_blocks)
    assert len(kept_mrp) == 1
    assert kept_mrp[0]["text"] == "Rs. 149.00"


def test_w1_scale_guard_keeps_distinct_nested_box_and_allows_low_conf_recovery():
    # Extreme height mismatch (h_ratio > 1.80) when containment >= 0.85 but IoU < 0.70 must NOT merge unrelated spans
    nested_blocks = [
        {
            "text": "08/2024",
            "confidence": 0.95,
            "bbox": [100.0, 200.0, 220.0, 230.0],
            "ocr_pass": "full",
        },
        {
            "text": "BEST BEFORE 18 MONTHS",
            "confidence": 0.88,
            "bbox": [95.0, 175.0, 225.0, 260.0],
            "ocr_pass": "dot_matrix_roi",
        },
    ]
    kept_nested, dups_nested = merge_detections(nested_blocks)
    assert dups_nested == 0
    assert len(kept_nested) == 2

    # Genuinely degraded low-conf dot-matrix reading is still upgraded by higher-conf structured dot_matrix_roi
    degraded_blocks = [
        {
            "text": "05/20",
            "confidence": 0.62,
            "bbox": [300.0, 500.0, 460.0, 540.0],
            "ocr_pass": "full",
        },
        {
            "text": "05/2026",
            "confidence": 0.91,
            "bbox": [301.0, 501.0, 462.0, 539.0],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 2,
        },
    ]
    kept_deg, _ = merge_detections(degraded_blocks)
    assert len(kept_deg) == 1
    assert kept_deg[0]["text"] == "05/2026"
    assert kept_deg[0]["is_dot_matrix_recovery"] is True


def test_w1_plan_dot_matrix_rois_budget_area_prose_skip_and_bounds():
    w, h = 1200, 1600
    pass1 = [
        # Crisp structured full-pass date must be skipped
        {"text": "08/11/2024", "confidence": 0.98, "bbox": [100.0, 100.0, 280.0, 140.0]},
        # Long prose > 45 chars containing date words must be skipped
        {
            "text": "For Aurela batch inquiries refer to the side panel date printed clearly here",
            "confidence": 0.79,
            "bbox": [100.0, 220.0, 1050.0, 265.0],
        },
        # Weak coding-area anchor triggers tightly padded ROI <= 0.28 * img_area
        {"text": "MFD:", "confidence": 0.85, "bbox": [120.0, 420.0, 220.0, 455.0]},
        {"text": "EXP", "confidence": 0.72, "bbox": [120.0, 620.0, 200.0, 655.0]},
        {"text": "LOT", "confidence": 0.68, "bbox": [120.0, 820.0, 200.0, 855.0]},
    ]
    rois = plan_dot_matrix_rois(pass1, w, h)
    assert len(rois) <= 2
    assert len(rois) >= 1
    img_area = float(w * h)
    total_roi_area = 0.0
    for r in rois:
        x1, y1, x2, y2 = r["crop"]
        assert 0.0 <= x1 < x2 <= float(w)
        assert 0.0 <= y1 < y2 <= float(h)
        total_roi_area += (x2 - x1) * (y2 - y1)
    assert total_roi_area <= 0.28 * img_area
