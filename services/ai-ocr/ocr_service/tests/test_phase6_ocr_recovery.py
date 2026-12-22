"""Phase 6 W1 dot-matrix recovery planner & coordinate-bounds tests (synthetic fixtures only)."""

import sys
from pathlib import Path

OCR_SERVICE_ROOT = Path(__file__).resolve().parents[1]
if str(OCR_SERVICE_ROOT) not in sys.path:
    sys.path.insert(0, str(OCR_SERVICE_ROOT))

from ocr_api.enhance import merge_detections, plan_dot_matrix_rois  # noqa: E402


def test_phase6_w1_unprefixed_smeared_mrp_triggers_roi_within_budget_and_bounds():
    w, h = 1200, 1600
    pass1_and_roi_blocks = [
        {"text": "PKD. on", "confidence": 0.94, "bbox": [40.0, 700.0, 140.0, 735.0], "ocr_pass": "full"},
        {"text": "MRP", "confidence": 0.91, "bbox": [160.0, 700.0, 230.0, 735.0], "ocr_pass": "roi"},
        {"text": "@160.00", "confidence": 0.79, "bbox": [240.0, 695.0, 360.0, 735.0], "ocr_pass": "roi"},
    ]
    plans = plan_dot_matrix_rois(pass1_and_roi_blocks, w, h, max_rois=2)
    assert 1 <= len(plans) <= 2
    img_area = float(w * h)
    for p in plans:
        rx1, ry1, rx2, ry2 = p["crop"]
        assert 0 <= rx1 < rx2 <= w
        assert 0 <= ry1 < ry2 <= h
        assert float((rx2 - rx1) * (ry2 - ry1)) <= 0.28 * img_area
    # Expanded rightward & upward padding around PKD. on / MRP covers @160.00 region
    assert any(p["crop"][2] >= 360 and p["crop"][1] <= 695 for p in plans)


def test_phase6_w1_crisp_date_and_currency_mrp_skip_redundant_dot_matrix_crop():
    w, h = 1200, 1600
    crisp_blocks = [
        {"text": "MFD:", "confidence": 0.98, "bbox": [100.0, 400.0, 180.0, 440.0], "ocr_pass": "full"},
        {"text": "08/11/2024", "confidence": 0.99, "bbox": [190.0, 400.0, 390.0, 440.0], "ocr_pass": "full"},
        {"text": "MRP Rs. 149.00", "confidence": 0.97, "bbox": [100.0, 460.0, 360.0, 500.0], "ocr_pass": "full"},
    ]
    plans = plan_dot_matrix_rois(crisp_blocks, w, h, max_rois=2)
    assert plans == []

    # Merge also preserves crisp 08/11/2024 against degraded dot_matrix_roi overwrite
    kept, dups = merge_detections([
        {"text": "08/11/2024", "confidence": 0.99, "bbox": [190.0, 400.0, 390.0, 440.0], "ocr_pass": "full"},
        {
            "text": "08112024",
            "confidence": 0.92,
            "bbox": [188.0, 398.0, 392.0, 442.0],
            "ocr_pass": "dot_matrix_roi",
            "is_dot_matrix_recovery": True,
            "variant_agreement": 1,
        },
    ])
    assert dups == 1
    assert len(kept) == 1
    assert kept[0]["text"] == "08/11/2024"
