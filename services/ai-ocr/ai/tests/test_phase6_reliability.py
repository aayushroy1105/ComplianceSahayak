"""Phase 6 extraction reliability, attribution, and zero-FP generalization tests (invented brands only)."""

import sys
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parents[1]
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

from services.extraction.extractor import DeclarationExtractor  # noqa: E402


def _as_map(blocks):
    return {d.field_name: d for d in DeclarationExtractor().extract(blocks)}


def test_phase6_w2_noise_filtering_short_logos_and_trademark_assembly():
    # Lowercase multi-word descriptor stack ending in category noun must not abort mid-stack
    d_stack = _as_map([
        {"text": "VELTRIX", "confidence": 0.99, "bbox": [100, 80, 420, 150], "source_image_id": "front"},
        {"text": "lush satin", "confidence": 0.97, "bbox": [100, 160, 380, 195], "source_image_id": "front"},
        {"text": "multivitamin brightening", "confidence": 0.96, "bbox": [100, 200, 520, 235], "source_image_id": "front"},
        {"text": "cream", "confidence": 0.98, "bbox": [100, 240, 260, 275], "source_image_id": "front"},
        {"text": "BATTERY EXPERTS", "confidence": 0.99, "bbox": [100, 320, 460, 355], "source_image_id": "front"},
        {"text": "AIRCOOL TECHNOLOGY", "confidence": 0.99, "bbox": [100, 360, 500, 395], "source_image_id": "front"},
        {"text": "Hot 48 Cold", "confidence": 0.99, "bbox": [100, 400, 340, 435], "source_image_id": "front"},
        {"text": "Nourishes", "confidence": 0.99, "bbox": [100, 440, 300, 475], "source_image_id": "front"},
    ])
    assert d_stack["PRODUCT_NAME"].extraction_status == "FOUND"
    val_low = d_stack["PRODUCT_NAME"].normalized_value.lower()
    assert "cream" in val_low
    assert "veltrix" in val_low
    assert "technology" not in val_low
    assert "battery experts" not in val_low

    # Short hero wordmarks ("Z7", "ko!") + registered trademark + Commodity assembly
    d_short = _as_map([
        {"text": "ko!", "confidence": 0.98, "bbox": [140, 100, 300, 185], "source_image_id": "front"},
        {"text": "Caramel Chocolate", "confidence": 0.98, "bbox": [140, 195, 580, 250], "source_image_id": "front"},
        {"text": "IFRA Certified", "confidence": 0.99, "bbox": [40, 400, 260, 425], "source_image_id": "front"},
        {"text": "NET WT 100g", "confidence": 0.95, "bbox": [40, 450, 220, 475], "source_image_id": "front"},
    ])
    assert d_short["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "Caramel Chocolate" in d_short["PRODUCT_NAME"].normalized_value
    assert d_short["PRODUCT_NAME"].normalized_value.lower().startswith("ko!")

    d_tm = _as_map([
        {"text": "Kovix is a registered trademark of Kovix Home Appliances.", "confidence": 0.97, "bbox": [40, 380, 740, 410]},
        {"text": "Generic Name of the Commodity: Insulated Bottle", "confidence": 0.98, "bbox": [40, 120, 620, 155]},
    ])
    assert d_tm["PRODUCT_NAME"].extraction_status == "FOUND"
    assert d_tm["PRODUCT_NAME"].normalized_value == "Kovix Insulated Bottle"


def test_phase6_w6_ambiguous_marketer_sea_imports_and_coded_unit_dedup():
    # Indian marketer on foreign-origin product MUST emit UNCERTAIN + NEEDS_REVIEW, NEVER FOUND IMPORTER
    d_ambig = _as_map([
        {"text": "Made in Malaysia", "confidence": 0.98, "bbox": [40, 80, 320, 110]},
        {"text": "Marketed by: Solara Consumer Products Pvt. Ltd., Pune 411001, India", "confidence": 0.98, "bbox": [40, 120, 760, 155]},
    ])
    assert d_ambig["IMPORTER"].extraction_status == "UNCERTAIN"
    assert d_ambig["IMPORTER"].review_status == "NEEDS_REVIEW"
    assert "Solara" in (d_ambig["IMPORTER"].raw_value or "")

    # Explicit SEA import phrasing routes to IMPORTER FOUND, never MANUFACTURER; Marketed by does not become MANUFACTURER
    d_sea = _as_map([
        {"text": "Diimport dan Diedarkan oleh: Aurela Trading Sdn Bhd", "confidence": 0.97, "bbox": [40, 100, 680, 135]},
        {"text": "Lot 12, Shah Alam, Selangor, Malaysia", "confidence": 0.96, "bbox": [40, 138, 520, 170]},
        {"text": "MARKETED BY: KELVO CONSUMER CARE LIMITED, Mumbai 400001, India", "confidence": 0.98, "bbox": [40, 220, 720, 255]},
    ])
    assert d_sea["IMPORTER"].extraction_status == "FOUND"
    assert "Aurela Trading" in d_sea["IMPORTER"].normalized_value
    assert d_sea["MANUFACTURER"].extraction_status != "FOUND"

    # Coded single entry duplicated across paragraph & line stays UNCERTAIN when char unread; spec lines rejected
    d_coded = _as_map([
        {"text": "REFER FIRST TWO CHARACTERS PRECEDING DATE OF MANUFACTURE", "confidence": 0.98, "bbox": [40, 80, 720, 110]},
        {"text": "K) Zentro Foods Ltd., Trichy 620001", "confidence": 0.98, "bbox": [40, 120, 520, 155]},
        {"text": "24. Minimum Thickness above 50 Microns", "confidence": 0.98, "bbox": [40, 170, 560, 200]},
    ])
    assert d_coded["MANUFACTURER"].extraction_status == "UNCERTAIN"
    assert d_coded["MANUFACTURER"].review_status == "NEEDS_REVIEW"

    # Spatial reading-order preceding line check immune to out-of-order block_idx from ROI passes
    d_roi_order = _as_map([
        {"text": "Customer Care: 1800-111-2222", "confidence": 0.96, "bbox": [40, 300, 420, 330]},
        {"text": "Solara Industries India Ltd.,", "confidence": 0.98, "bbox": [40, 100, 420, 135]},
        {"text": "14, Park Road, Kolkata 700001, India", "confidence": 0.97, "bbox": [40, 140, 460, 170]},
    ])
    assert d_roi_order["MANUFACTURER"].extraction_status == "FOUND"
    assert d_roi_order["MANUFACTURER"].normalized_value == "Solara Industries India Ltd."


def test_phase6_w3_w5_zero_fp_guards_mrp_quantity_origin_and_care():
    # URLs must never leak into IMPORTER; Option A drops trailing URL when phones exist; phone fragments rejected
    d_fp = _as_map([
        {"text": "Customer Care: L800-222-3333 care@solara.in www.solara.com/help", "confidence": 0.98, "bbox": [40, 80, 760, 115]},
        {"text": "1800 1800 80", "confidence": 0.97, "bbox": [40, 125, 220, 155]},
        {"text": "1-800-4254", "confidence": 0.97, "bbox": [240, 125, 400, 155]},
        {"text": "Imported by: ww.solara.com/import-info", "confidence": 0.95, "bbox": [40, 165, 500, 195]},
        {"text": "Made in China-Fabrique en Chine", "confidence": 0.97, "bbox": [40, 210, 460, 240]},
        {"text": "M.R.P.", "confidence": 0.96, "bbox": [40, 260, 130, 290]},
        {"text": "@160.00", "confidence": 0.85, "bbox": [145, 260, 260, 290]},
        {"text": "6001", "confidence": 0.62, "bbox": [520, 180, 560, 340]},
    ])
    assert d_fp["IMPORTER"].extraction_status != "FOUND"
    assert d_fp["CONSUMER_CARE"].extraction_status == "FOUND"
    assert d_fp["CONSUMER_CARE"].normalized_value == "1800-222-3333, care@solara.in"
    assert d_fp["COUNTRY_OF_ORIGIN"].normalized_value == "China"
    assert d_fp["MRP"].extraction_status == "FOUND"
    assert d_fp["MRP"].normalized_value == 160.0

    # Ingredients/nutrition sub-quantities blocked; European & split numeric+unit quantities accepted
    d_ingr_fp = _as_map([
        {"text": "Ingredients per 5 g sachet: Fiber (Inulin) 2.91g, Vitamin C 40mg", "confidence": 0.97, "bbox": [40, 100, 760, 135]},
    ])
    assert d_ingr_fp["NET_QUANTITY"].extraction_status == "MISSING"

    d_qty_ok = _as_map([
        {"text": "Nutrition Info per 100g: Energy 420kcal, Fat 7% RDA", "confidence": 0.97, "bbox": [40, 300, 700, 330]},
        {"text": "Sodium 1.5g", "confidence": 0.97, "bbox": [40, 335, 220, 365]},
        {"text": "200mle6.8fl.oz.", "confidence": 0.96, "bbox": [40, 100, 260, 140]},
    ])
    assert d_qty_ok["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_qty_ok["NET_QUANTITY"].normalized_value == 200.0
    assert d_qty_ok["NET_QUANTITY"].normalized_unit == "ml"

    d_split = _as_map([
        {"text": "Net Vol.", "confidence": 0.96, "bbox": [40, 100, 150, 130]},
        {"text": "675", "confidence": 0.97, "bbox": [180, 95, 260, 140]},
        {"text": "ml", "confidence": 0.97, "bbox": [268, 105, 315, 135]},
    ])
    assert d_split["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_split["NET_QUANTITY"].normalized_value == 675.0
    assert d_split["NET_QUANTITY"].normalized_unit == "ml"
