"""Phase 3 W4 regression & generalization tests for MRP (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w4_corrupted_currency_with_fuzzy_retail_corroboration_and_columnar_taxes():
    extractor = DeclarationExtractor()
    # Corrupted 'R799.00' + 'Maximum Retall Price'
    b1 = [
        {"text": "Maximum Retall Price", "confidence": 0.95, "bbox": [40, 40, 260, 64]},
        {"text": "R799.00", "confidence": 0.94, "bbox": [270, 40, 360, 64]},
    ]
    d1 = {d.field_name: d for d in extractor.extract(b1)}
    assert d1["MRP"].extraction_status == "FOUND"
    assert d1["MRP"].normalized_value == 799.0
    assert d1["MRP"].normalized_unit == "INR"

    # Corrupted 's.30.00' + '(Incl, of all taxes)'
    b2 = [
        {"text": "s.30.00 (Incl, of all taxes)", "confidence": 0.95, "bbox": [40, 80, 320, 106]},
    ]
    d2 = {d.field_name: d for d in extractor.extract(b2)}
    assert d2["MRP"].extraction_status == "FOUND"
    assert d2["MRP"].normalized_value == 30.0

    # HRP paired with Rs.
    b3 = [
        {"text": "HRP : 380 Rs.", "confidence": 0.95, "bbox": [40, 120, 220, 146]},
    ]
    d3 = {d.field_name: d for d in extractor.extract(b3)}
    assert d3["MRP"].extraction_status == "FOUND"
    assert d3["MRP"].normalized_value == 380.0

    # Columnar MRP -> (INCL. OF ALL TAXES) -> bare 5.00
    b4 = [
        {"text": "MRP ₹", "confidence": 0.97, "bbox": [40, 200, 110, 226]},
        {"text": "(INCL. OF ALL TAXES)", "confidence": 0.96, "bbox": [40, 232, 220, 250]},
        {"text": "5.00", "confidence": 0.98, "bbox": [240, 212, 310, 240]},
    ]
    d4 = {d.field_name: d for d in extractor.extract(b4)}
    assert d4["MRP"].extraction_status == "FOUND"
    assert d4["MRP"].normalized_value == 5.0


def test_w4_rejects_electronics_model_codes_as_mrp():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Product Name: Kovix S500", "confidence": 0.98, "bbox": [40, 40, 280, 64]},
        {"text": "Product Model: R799", "confidence": 0.98, "bbox": [40, 74, 240, 98]},
        {"text": "Bulb Base B22 R1", "confidence": 0.97, "bbox": [40, 108, 220, 132]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["MRP"].extraction_status == "MISSING"


def test_w4_usp_consistency_gate_flags_500x_corruption():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Net Weight: 24 g", "confidence": 0.98, "bbox": [40, 40, 200, 64]},
        {"text": "MRP: 2500.00", "confidence": 0.92, "bbox": [40, 74, 220, 98]},
        {"text": "UNIT SALE PRICE : ₹ 0.21 PER g", "confidence": 0.97, "bbox": [40, 108, 340, 132]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    mrp = decls["MRP"]
    assert mrp.extraction_status == "FOUND"
    assert mrp.review_status == "NEEDS_REVIEW"
    assert mrp.confidence <= 0.45
    assert mrp.structured_value is not None
    assert abs(mrp.structured_value["usp_expected_mrp"] - 5.04) < 0.05


def test_unit_price_before_explicit_mrp_uses_total_and_its_source():
    from services.extraction.parsers.mrp_parser import parse_mrp_detailed

    for text, expected in [
        ("Unit Sale Price: Rs. 0.40/g MRP Rs. 199.00", 199),
        ("Unit price ₹2/ml; Maximum Retail Price ₹250", 250),
        ("MRP Rs. 140 Unit price Rs. 1.40/g", 140),
        ("Unit price Rs. 2/ml", None),
        ("Unit price Rs. 2/ml MRP 04", None),
        ("Unit price Rs. 2/ml MRP Rs. 199 per ml", None),
        ("MRP Rs. 199 per ml", None),
    ]:
        result = parse_mrp_detailed(text, text.lower())
        assert result["normalized_value"] == expected
