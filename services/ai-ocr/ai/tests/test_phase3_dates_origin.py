"""Phase 3 W7 regression & generalization tests for DATES & COUNTRY_OF_ORIGIN (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w7_stacked_split_labels_and_cross_column_date_pairing():
    extractor = DeclarationExtractor()
    # Left column: MFD. and stacked USE / BEFORE; right column: 05/26 and 05/29 with slight baseline offset
    blocks = [
        {"text": "MFD.", "confidence": 0.98, "bbox": [40, 100, 100, 124]},
        {"text": "05/26", "confidence": 0.98, "bbox": [420, 104, 510, 130]},
        {"text": "USE", "confidence": 0.98, "bbox": [40, 140, 95, 162]},
        {"text": "BEFORE", "confidence": 0.98, "bbox": [40, 164, 125, 186]},
        {"text": "05/29", "confidence": 0.98, "bbox": [420, 152, 510, 178]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert decls["MANUFACTURING_DATE"].normalized_value == "2026-05"
    assert decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert decls["EXPIRY_DATE"].normalized_value == "2029-05"


def test_w7_fuzzy_ocr_pointer_and_dom_bbe():
    extractor = DeclarationExtractor()
    # OCR-garbled MNg. Date & Use Before: See op + batch-prefixed stamps
    b_ptr = [
        {"text": "MNg. Date & Use Before: See op", "confidence": 0.88, "bbox": [40, 200, 340, 226], "source_image_id": "back"},
        {"text": "B24008,11/2024", "confidence": 0.98, "bbox": [100, 80, 280, 108], "source_image_id": "top"},
        {"text": "11/2026", "confidence": 0.99, "bbox": [120, 114, 240, 140], "source_image_id": "top"},
    ]
    d_ptr = {d.field_name: d for d in extractor.extract(b_ptr)}
    assert d_ptr["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert d_ptr["MANUFACTURING_DATE"].normalized_value == "2024-11"
    assert d_ptr["EXPIRY_DATE"].extraction_status == "FOUND"
    assert d_ptr["EXPIRY_DATE"].normalized_value == "2026-11"

    b_dom = [
        {"text": "DOM 03/2026", "confidence": 0.97, "bbox": [40, 40, 180, 64]},
        {"text": "BBE 03/2028", "confidence": 0.97, "bbox": [40, 72, 180, 96]},
    ]
    d_dom = {d.field_name: d for d in extractor.extract(b_dom)}
    assert d_dom["MANUFACTURING_DATE"].normalized_value == "2026-03"
    assert d_dom["EXPIRY_DATE"].normalized_value == "2028-03"


def test_w7_country_of_origin_canonical_the_prc_stacked_and_no_address_india():
    extractor = DeclarationExtractor()

    for txt, exp in [
        ("Made in The PRC", "China"),
        ("MADEINPR.C", "China"),
        ("MADE IN BHARAT", "India"),
    ]:
        decls = {d.field_name: d for d in extractor.extract([{"text": txt, "confidence": 0.98, "bbox": [20, 20, 260, 46]}])}
        assert decls["COUNTRY_OF_ORIGIN"].extraction_status == "FOUND"
        assert decls["COUNTRY_OF_ORIGIN"].normalized_value == exp

    # Stacked badge PROUDLY / MADEIN / INDIA
    stacked = [
        {"text": "PROUDLY", "confidence": 0.98, "bbox": [100, 40, 220, 64]},
        {"text": "MADEIN", "confidence": 0.98, "bbox": [105, 68, 215, 92]},
        {"text": "INDIA", "confidence": 0.99, "bbox": [110, 96, 210, 120]},
    ]
    d_st = {d.field_name: d for d in extractor.extract(stacked)}
    assert d_st["COUNTRY_OF_ORIGIN"].extraction_status == "FOUND"
    assert d_st["COUNTRY_OF_ORIGIN"].normalized_value == "India"

    # Street address ending in 'India.' or non-country after 'Made in' must abstain
    addr_only = [
        {"text": "Manufactured by: Kovix Foods Pvt. Ltd., Noida 201307, India.", "confidence": 0.98, "bbox": [40, 40, 460, 66]},
        {"text": "Made in quality facility", "confidence": 0.96, "bbox": [40, 80, 260, 104]},
    ]
    d_addr = {d.field_name: d for d in extractor.extract(addr_only)}
    assert d_addr["COUNTRY_OF_ORIGIN"].extraction_status in {"MISSING", "UNCERTAIN"}
    assert d_addr["COUNTRY_OF_ORIGIN"].normalized_value is None
