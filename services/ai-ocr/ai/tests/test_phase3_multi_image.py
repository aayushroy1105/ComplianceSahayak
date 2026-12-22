"""Phase 3 multi-image integration test combining W2-W7 across front/back/top views (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_multi_image_front_back_top_full_statutory_extraction():
    extractor = DeclarationExtractor()
    blocks = [
        # Front panel: hero stacked brand + variant, noise claim skipped
        {"text": "Aurela", "confidence": 0.99, "bbox": [120, 60, 380, 140], "source_image_id": "img-front"},
        {"text": "DERMATOLOGIST TESTED", "confidence": 0.98, "bbox": [110, 148, 390, 174], "source_image_id": "img-front"},
        {"text": "Botanical", "confidence": 0.99, "bbox": [150, 184, 350, 234], "source_image_id": "img-front"},
        {"text": "Facewash", "confidence": 0.99, "bbox": [145, 240, 355, 292], "source_image_id": "img-front"},
        # Back panel: MRP, Net Qty, Manufacturer (vs Marketer), Consumer Care, Origin, Coding pointer
        {"text": "Maximum Retall Price R245.00 (Incl. of all taxes)", "confidence": 0.96, "bbox": [40, 40, 480, 68], "source_image_id": "img-back"},
        {"text": "Net Quantity: 150 ml", "confidence": 0.98, "bbox": [40, 80, 260, 108], "source_image_id": "img-back"},
        {"text": "Information nutritionnelle pour 100g : 12 g", "confidence": 0.97, "bbox": [520, 80, 860, 108], "source_image_id": "img-back"},
        {"text": "Mfg. By: Kovix Formulations Pvt. Ltd., V.P.O. Kala Amb", "confidence": 0.97, "bbox": [40, 120, 500, 148], "source_image_id": "img-back"},
        {"text": "Marketed By: Veltrix Consumer Ltd.", "confidence": 0.98, "bbox": [40, 156, 380, 184], "source_image_id": "img-back"},
        {"text": "Consumer Care: Aurela Desk, E-mailcare@aurela.example", "confidence": 0.97, "bbox": [40, 200, 500, 228], "source_image_id": "img-back"},
        {"text": "Call: 1800-22-9988, HUL REGN. N0. BO-14-000-03", "confidence": 0.97, "bbox": [40, 234, 480, 262], "source_image_id": "img-back"},
        {"text": "Made in the PRC", "confidence": 0.98, "bbox": [40, 280, 220, 308], "source_image_id": "img-back"},
        {"text": "MNg. Date & Use Before: See on top", "confidence": 0.92, "bbox": [40, 320, 340, 348], "source_image_id": "img-back"},
        # Top cap stamp
        {"text": "04/2026", "confidence": 0.98, "bbox": [80, 60, 200, 92], "source_image_id": "img-top"},
        {"text": "04/2029", "confidence": 0.98, "bbox": [80, 100, 200, 132], "source_image_id": "img-top"},
    ]

    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "Aurela" in str(decls["PRODUCT_NAME"].normalized_value)
    assert "Facewash" in str(decls["PRODUCT_NAME"].normalized_value)
    assert decls["MRP"].normalized_value == 245.0
    assert decls["NET_QUANTITY"].normalized_value == 150.0
    assert decls["NET_QUANTITY"].normalized_unit == "ml"
    assert decls["MANUFACTURER"].normalized_value == "Kovix Formulations Pvt. Ltd."
    assert decls["COUNTRY_OF_ORIGIN"].normalized_value == "China"
    assert decls["MANUFACTURING_DATE"].normalized_value == "2026-04"
    assert decls["EXPIRY_DATE"].normalized_value == "2029-04"
    cc = decls["CONSUMER_CARE"]
    assert cc.extraction_status == "FOUND"
    assert "care@aurela.example" in cc.structured_value["emails"]
    assert "1800-22-9988" in cc.structured_value["phones"]
    assert "REGN" not in str(cc.normalized_value).upper()
