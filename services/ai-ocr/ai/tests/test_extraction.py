import pytest
from services.extraction.extractor import DeclarationExtractor

def test_mrp_extraction():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "MRP Rs. 120.00", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    mrp = next(d for d in decls if d.field_name == "MRP")
    assert mrp.extraction_status == "FOUND"
    assert mrp.normalized_value == 120.0
    assert mrp.normalized_unit == "INR"
    assert mrp.raw_value == "MRP Rs. 120.00"

def test_quantity_extraction():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Net Qty: 1 kg", "confidence": 0.95, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    qty = next(d for d in decls if d.field_name == "NET_QUANTITY")
    assert qty.extraction_status == "FOUND"
    # Preserve the printed unit. The normalized unit standardizes spelling.
    assert qty.normalized_value == 1
    assert qty.normalized_unit == "kg"

def test_ocr_imperfection_uncertain():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "MRP8150", "confidence": 0.90, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    mrp = next(d for d in decls if d.field_name == "MRP")
    assert mrp.extraction_status == "UNCERTAIN"
    assert mrp.normalized_value is None
    assert mrp.raw_value == "MRP8150"
    assert mrp.bounding_box == [10, 10, 50, 50]
    assert mrp.review_status == "NEEDS_REVIEW"

def test_conflict_handling():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "MRP ₹120", "confidence": 0.99, "bbox": [10, 10, 50, 50]},
        {"text": "MRP ₹150", "confidence": 0.98, "bbox": [10, 60, 50, 90]}
    ]
    decls = extractor.extract(blocks)
    mrp = next(d for d in decls if d.field_name == "MRP")
    assert mrp.extraction_status == "CONFLICTING"
    assert mrp.normalized_value is None
    assert mrp.review_status == "NEEDS_REVIEW"
    assert mrp.raw_value == "MRP ₹120"
    assert any(c["normalized_value"] == "150.0" for c in mrp.rejected_candidates)

def test_missing_handling():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Random Text", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    mrp = next(d for d in decls if d.field_name == "MRP")
    assert mrp.extraction_status == "MISSING"
    assert mrp.normalized_value is None

def test_date_extraction():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Mfg Date: 05/09/2026", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    date = next(d for d in decls if d.field_name == "MANUFACTURING_DATE")
    assert date.extraction_status == "FOUND"
    assert date.normalized_value == "2026-09-05"

def test_country_of_origin():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "CountryofOrigin: India", "confidence": 0.99, "bbox": [0, 0, 10, 10]}
    ]
    decls = extractor.extract(blocks)
    coo = next(d for d in decls if d.field_name == "COUNTRY_OF_ORIGIN")
    assert coo.extraction_status == "FOUND"
    assert coo.normalized_value == "India"

from pydantic import ValidationError
from schemas.base import Declaration

def test_pydantic_rejects_arbitrary_object():
    with pytest.raises(ValidationError):
        Declaration(
            field_name="MRP",
            extraction_status="FOUND",
            normalized_value={"invalid": "object"},
            confidence=0.9
        )

def test_multiline_manufacturer_same_block():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured & Marketed By: HALDIRAM SNACKS PVT. LTD.,", "confidence": 0.99, "bbox": [10, 10, 500, 50]}
    ]
    decls = extractor.extract(blocks)
    mfg = next(d for d in decls if d.field_name == "MANUFACTURER")
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Haldiram Snacks Pvt. Ltd."

def test_multiline_manufacturer_nearby_value():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured & Marketed By:", "confidence": 0.99, "bbox": [10, 10, 200, 50]},
        {"text": "HALDIRAM SNACKS PVT. LTD.,", "confidence": 0.99, "bbox": [10, 60, 200, 90]}
    ]
    decls = extractor.extract(blocks)
    mfg = next(d for d in decls if d.field_name == "MANUFACTURER")
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Haldiram Snacks Pvt. Ltd."
    assert mfg.raw_value == "HALDIRAM SNACKS PVT. LTD."
    assert mfg.source_text == "Manufactured & Marketed By:\nHALDIRAM SNACKS PVT. LTD.,"
    assert mfg.bounding_box == [10, 60, 200, 90]

def test_multiline_manufacturer_ignore_unrelated():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured & Marketed By:", "confidence": 0.99, "bbox": [469, 247, 682, 269]},
        {"text": "NUTRITIONALINFORMATION", "confidence": 0.99, "bbox": [97, 259, 412, 273]}, # Horizontally far
        {"text": "Approximate Values)", "confidence": 0.99, "bbox": [96, 272, 264, 285]},   # Horizontally far
        {"text": "HALDIRAM SNACKS PVT. LTD.,", "confidence": 0.99, "bbox": [469, 263, 742, 285]} # Vertically below, same X
    ]
    decls = extractor.extract(blocks)
    mfg = next(d for d in decls if d.field_name == "MANUFACTURER")
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Haldiram Snacks Pvt. Ltd."
    assert "HALDIRAM" in mfg.raw_value
    assert "NUTRITIONAL" not in mfg.raw_value

def test_netweight_no_space():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "NETWEIGHT:440g", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    qty = next(d for d in decls if d.field_name == "NET_QUANTITY")
    assert qty.extraction_status == "FOUND"
    assert qty.normalized_value == 440
    assert qty.normalized_unit == "g"

def test_country_of_origin_product_of():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "PRODUCT OF INDIA", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    coo = next(d for d in decls if d.field_name == "COUNTRY_OF_ORIGIN")
    assert coo.extraction_status == "FOUND"
    assert coo.normalized_value == "India"

def test_mrpr_uncertain():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "MRPR", "confidence": 0.99, "bbox": [10, 10, 50, 50]}
    ]
    decls = extractor.extract(blocks)
    mrp = next(d for d in decls if d.field_name == "MRP")
    assert mrp.extraction_status == "UNCERTAIN"

def test_ambiguous_manufacturing_date():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Batch No. and Manufacturing Date) to :", "confidence": 0.99, "bbox": [10, 10, 50, 50]},
        {"text": "MFG: DATE:", "confidence": 0.99, "bbox": [10, 60, 50, 90]}
    ]
    decls = extractor.extract(blocks)
    date = next(d for d in decls if d.field_name == "MANUFACTURING_DATE")
    # A visible heading needs review, while no date token can be extracted.
    assert date.extraction_status == "MISSING"
    assert date.review_status == "NEEDS_REVIEW"
    assert date.normalized_value is None


def test_manufacturer_label_followed_by_value_bbox_and_confidence():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured by:", "confidence": 0.88, "bbox": [100, 200, 260, 225], "source_image_id": "img-a"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.96, "bbox": [100, 232, 410, 258], "source_image_id": "img-a"},
        {"text": "Packed by:", "confidence": 0.85, "bbox": [100, 300, 210, 325], "source_image_id": "img-a"},
        {"text": "Alpine Packers LLP", "confidence": 0.94, "bbox": [220, 300, 420, 325], "source_image_id": "img-a"},
        {"text": "Imported by:", "confidence": 0.84, "bbox": [100, 360, 220, 385], "source_image_id": "img-a"},
        {"text": "Global Imports Inc.", "confidence": 0.93, "bbox": [100, 392, 340, 416], "source_image_id": "img-a"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}

    mfg = decls["MANUFACTURER"]
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Zenith Foods Pvt. Ltd."
    assert mfg.raw_value == "Zenith Foods Pvt. Ltd."
    assert mfg.bounding_box == [100.0, 232.0, 410.0, 258.0]
    assert mfg.confidence == 0.96
    assert mfg.source_image_id == "img-a"

    assert "PACKER" not in decls and len(decls) == 9

    importer = decls["IMPORTER"]
    assert importer.extraction_status == "FOUND"
    assert importer.normalized_value == "Global Imports Inc."
    assert importer.bounding_box == [100.0, 392.0, 340.0, 416.0]
    assert importer.confidence == 0.93
    assert importer.source_image_id == "img-a"


def test_nearby_price_token_competing_with_manufacturer_text():
    extractor = DeclarationExtractor()

    # Exact live bug scenario: high-confidence "250.00" above "Manufactured by: Zenith Foods Pvt. Ltd."
    live_bug_blocks = [
        {"text": "250.00", "confidence": 0.999, "bbox": [115, 154, 233, 193], "source_image_id": "img-back"},
        {"text": "Manufactured by: Zenith Foods Pvt. Ltd.", "confidence": 0.94, "bbox": [118, 262, 757, 296], "source_image_id": "img-back"},
        {"text": "Country of Origin: India", "confidence": 0.97, "bbox": [118, 382, 492, 420], "source_image_id": "img-back"},
    ]
    live_decls = {d.field_name: d for d in extractor.extract(live_bug_blocks)}
    mfg_live = live_decls["MANUFACTURER"]
    assert mfg_live.extraction_status == "FOUND"
    assert mfg_live.normalized_value == "Zenith Foods Pvt. Ltd."
    assert mfg_live.bounding_box == [118.0, 262.0, 757.0, 296.0]
    assert mfg_live.confidence == 0.94
    assert mfg_live.source_image_id == "img-back"

    # Split label with competing price tokens closer than the true manufacturer value block
    split_competing_blocks = [
        {"text": "Manufactured by:", "confidence": 0.92, "bbox": [100, 200, 260, 225], "source_image_id": "img-back"},
        {"text": "250.00", "confidence": 0.999, "bbox": [100, 230, 180, 252], "source_image_id": "img-back"},
        {"text": "Rs. 250.00", "confidence": 0.995, "bbox": [270, 200, 360, 225], "source_image_id": "img-back"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.95, "bbox": [100, 260, 420, 286], "source_image_id": "img-back"},
    ]
    split_decls = {d.field_name: d for d in extractor.extract(split_competing_blocks)}
    mfg_split = split_decls["MANUFACTURER"]
    assert mfg_split.extraction_status == "FOUND"
    assert mfg_split.normalized_value == "Zenith Foods Pvt. Ltd."
    assert mfg_split.bounding_box == [100.0, 260.0, 420.0, 286.0]
    assert mfg_split.confidence == 0.95

    # Dangling label near only a price token must NOT emit the price token as manufacturer
    price_only_blocks = [
        {"text": "Manufactured by:", "confidence": 0.95, "bbox": [100, 200, 260, 225]},
        {"text": "250.00", "confidence": 0.99, "bbox": [100, 230, 180, 252]},
    ]
    price_only_decls = {d.field_name: d for d in extractor.extract(price_only_blocks)}
    assert price_only_decls["MANUFACTURER"].extraction_status == "UNCERTAIN"


def test_multiline_manufacturer_names_across_blocks_and_newlines():
    extractor = DeclarationExtractor()

    # (a) Label block + 2 value blocks + trailing address block (only value blocks merged)
    split_multiline_blocks = [
        {"text": "Manufactured by:", "confidence": 0.91, "bbox": [100, 100, 250, 122], "source_image_id": "img-ml"},
        {"text": "Zenith Foods", "confidence": 0.96, "bbox": [100, 130, 260, 152], "source_image_id": "img-ml"},
        {"text": "Private Limited", "confidence": 0.93, "bbox": [100, 158, 285, 180], "source_image_id": "img-ml"},
        {"text": "Plot 14, Industrial Area", "confidence": 0.98, "bbox": [100, 186, 360, 208], "source_image_id": "img-ml"},
    ]
    split_mfg = next(d for d in extractor.extract(split_multiline_blocks) if d.field_name == "MANUFACTURER")
    assert split_mfg.extraction_status == "FOUND"
    assert split_mfg.normalized_value == "Zenith Foods Private Limited"
    assert split_mfg.bounding_box == [100.0, 130.0, 285.0, 180.0]
    assert split_mfg.confidence == 0.93
    assert split_mfg.source_image_id == "img-ml"

    # (b) Label block + multiline OCR value block containing "\n"
    embedded_newline_blocks = [
        {"text": "Manufactured by:", "confidence": 0.90, "bbox": [100, 100, 250, 122]},
        {"text": "Zenith Foods\nPvt. Ltd.", "confidence": 0.97, "bbox": [100, 130, 300, 180]},
    ]
    newline_mfg = next(d for d in extractor.extract(embedded_newline_blocks) if d.field_name == "MANUFACTURER")
    assert newline_mfg.extraction_status == "FOUND"
    assert newline_mfg.normalized_value == "Zenith Foods Pvt. Ltd."
    assert newline_mfg.bounding_box == [100.0, 130.0, 300.0, 180.0]
    assert newline_mfg.confidence == 0.97

    # (c) Inline partial company name + continuation block below
    inline_cont_blocks = [
        {"text": "Manufactured by: Zenith Foods", "confidence": 0.95, "bbox": [100, 100, 380, 125]},
        {"text": "Pvt. Ltd.", "confidence": 0.92, "bbox": [100, 132, 220, 155]},
    ]
    inline_mfg = next(d for d in extractor.extract(inline_cont_blocks) if d.field_name == "MANUFACTURER")
    assert inline_mfg.extraction_status == "FOUND"
    assert inline_mfg.normalized_value == "Zenith Foods Pvt. Ltd."
    assert inline_mfg.bounding_box == [100.0, 100.0, 380.0, 155.0]
    assert inline_mfg.confidence == 0.92


def test_multiple_nearby_candidate_values_selection():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured by:", "confidence": 0.90, "bbox": [100, 100, 260, 122], "source_image_id": "img-cand"},
        {"text": "500 g", "confidence": 0.99, "bbox": [270, 100, 340, 122], "source_image_id": "img-cand"},
        {"text": "02/2026", "confidence": 0.98, "bbox": [100, 128, 190, 148], "source_image_id": "img-cand"},
        {"text": "Store in a cool dry place", "confidence": 0.97, "bbox": [100, 152, 340, 172], "source_image_id": "img-cand"},
        {"text": "See side panel", "confidence": 0.99, "bbox": [280, 128, 410, 150], "source_image_id": "img-cand"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.95, "bbox": [100, 178, 380, 200], "source_image_id": "img-cand"},
        {"text": "Random distant text", "confidence": 0.99, "bbox": [100, 420, 300, 445], "source_image_id": "img-cand"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    mfg = decls["MANUFACTURER"]
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Zenith Foods Pvt. Ltd."
    assert mfg.bounding_box == [100.0, 178.0, 380.0, 200.0]
    assert mfg.confidence == 0.95
    assert mfg.source_image_id == "img-cand"


def test_paired_declarations_confidence_and_bbox_attribution():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "MRP", "confidence": 0.80, "bbox": [50, 50, 110, 72], "source_image_id": "img-pair"},
        {"text": "250.00", "confidence": 0.97, "bbox": [120, 50, 200, 72], "source_image_id": "img-pair"},
        {"text": "500 g", "confidence": 0.99, "bbox": [210, 50, 280, 72], "source_image_id": "img-pair"},
        {"text": "Mfg Date:", "confidence": 0.81, "bbox": [50, 100, 150, 122], "source_image_id": "img-pair"},
        {"text": "02/2026", "confidence": 0.95, "bbox": [160, 100, 250, 122], "source_image_id": "img-pair"},
        {"text": "Exp Date:", "confidence": 0.82, "bbox": [50, 130, 150, 152], "source_image_id": "img-pair"},
        {"text": "02/2027", "confidence": 0.96, "bbox": [160, 130, 250, 152], "source_image_id": "img-pair"},
        {"text": "Manufactured by:", "confidence": 0.83, "bbox": [50, 200, 210, 222], "source_image_id": "img-pair"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.94, "bbox": [50, 228, 340, 252], "source_image_id": "img-pair"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}

    assert decls["MRP"].extraction_status == "FOUND"
    assert decls["MRP"].normalized_value == 250.0
    assert decls["MRP"].bounding_box == [120.0, 50.0, 200.0, 72.0]
    assert decls["MRP"].confidence == 0.97
    assert decls["MRP"].source_image_id == "img-pair"

    assert decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert decls["MANUFACTURING_DATE"].normalized_value == "2026-02"
    assert decls["MANUFACTURING_DATE"].bounding_box == [160.0, 100.0, 250.0, 122.0]
    assert decls["MANUFACTURING_DATE"].confidence == 0.95
    assert decls["MANUFACTURING_DATE"].source_image_id == "img-pair"

    assert decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert decls["EXPIRY_DATE"].normalized_value == "2027-02"
    assert decls["EXPIRY_DATE"].bounding_box == [160.0, 130.0, 250.0, 152.0]
    assert decls["EXPIRY_DATE"].confidence == 0.96
    assert decls["EXPIRY_DATE"].source_image_id == "img-pair"

    assert decls["MANUFACTURER"].extraction_status == "FOUND"
    assert decls["MANUFACTURER"].normalized_value == "Zenith Foods Pvt. Ltd."
    assert decls["MANUFACTURER"].bounding_box == [50.0, 228.0, 340.0, 252.0]
    assert decls["MANUFACTURER"].confidence == 0.94
    assert decls["MANUFACTURER"].source_image_id == "img-pair"


def test_different_source_images_with_identical_coordinates():
    extractor = DeclarationExtractor()
    blocks = [
        # Identical and adjacent coordinates across img-front and img-back must NEVER pair
        {"text": "Manufactured by:", "confidence": 0.94, "bbox": [100, 200, 260, 225], "source_image_id": "img-front"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.98, "bbox": [100, 200, 260, 225], "source_image_id": "img-back"},
        {"text": "Zenith Foods Pvt. Ltd.", "confidence": 0.97, "bbox": [100, 230, 380, 255], "source_image_id": "img-back"},
        {"text": "MRP", "confidence": 0.95, "bbox": [100, 300, 160, 322], "source_image_id": "img-front"},
        {"text": "250.00", "confidence": 0.99, "bbox": [100, 328, 200, 350], "source_image_id": "img-back"},
        {"text": "Net Quantity: 500 g", "confidence": 0.98, "bbox": [100, 400, 300, 425], "source_image_id": "img-front"},
        {"text": "Exp Date: 02/2027", "confidence": 0.97, "bbox": [100, 400, 300, 425], "source_image_id": "img-back"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["MANUFACTURER"].extraction_status == "UNCERTAIN"
    assert decls["MANUFACTURER"].source_image_id == "img-front"
    assert decls["MRP"].extraction_status == "MISSING"
    assert decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert decls["NET_QUANTITY"].source_image_id == "img-front"
    assert decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert decls["EXPIRY_DATE"].source_image_id == "img-back"

    # Multiline continuation must not bridge across different source images at adjacent coordinates
    cross_cont_blocks = [
        {"text": "Manufactured by: Zenith Foods", "confidence": 0.95, "bbox": [100, 200, 380, 225], "source_image_id": "img-front"},
        {"text": "Pvt. Ltd.", "confidence": 0.96, "bbox": [100, 230, 220, 255], "source_image_id": "img-back"},
    ]
    cross_mfg = next(d for d in extractor.extract(cross_cont_blocks) if d.field_name == "MANUFACTURER")
    assert cross_mfg.extraction_status == "FOUND"
    assert cross_mfg.normalized_value == "Zenith Foods"
    assert cross_mfg.bounding_box == [100.0, 200.0, 380.0, 225.0]
    assert cross_mfg.source_image_id == "img-front"


def test_existing_mrp_quantity_and_product_name_extraction_behavior():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Paracetamol 500 mg Tablets IP", "confidence": 0.98, "bbox": [50, 20, 350, 50], "source_image_id": "img-1"},
        {"text": "MRP Rs. 150.00 (Incl. of all taxes)", "confidence": 0.97, "bbox": [50, 80, 320, 105], "source_image_id": "img-1"},
        {"text": "Net Quantity: 10 Tablets", "confidence": 0.96, "bbox": [50, 120, 250, 145], "source_image_id": "img-1"},
        {"text": "Mfg. Date: 01/2026", "confidence": 0.95, "bbox": [50, 160, 230, 185], "source_image_id": "img-1"},
        {"text": "Best before 12 months", "confidence": 0.94, "bbox": [50, 200, 250, 225], "source_image_id": "img-1"},
        {"text": "Manufactured by: Zenith Bakers Pvt. Ltd.", "confidence": 0.93, "bbox": [50, 240, 380, 265], "source_image_id": "img-1"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert decls["PRODUCT_NAME"].normalized_value == "Paracetamol 500 mg Tablets IP"
    assert decls["MRP"].extraction_status == "FOUND"
    assert decls["MRP"].normalized_value == 150.0
    assert decls["MRP"].normalized_unit == "INR"
    assert decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert decls["NET_QUANTITY"].normalized_value == 10.0
    assert decls["NET_QUANTITY"].normalized_unit == "tablets"
    assert decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert decls["MANUFACTURING_DATE"].normalized_value == "2026-01"
    assert decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert decls["EXPIRY_DATE"].normalized_value == "12 months"
    assert decls["MANUFACTURER"].extraction_status == "FOUND"
    assert decls["MANUFACTURER"].normalized_value == "Zenith Bakers Pvt. Ltd."

    # Quantity declaration line alone must preserve volume quantity and not leak into PRODUCT_NAME
    qty_only_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Net Quantity: 250 ml", "confidence": 0.96, "bbox": [10, 10, 200, 35]}
        ])
    }
    assert qty_only_decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert qty_only_decls["NET_QUANTITY"].normalized_value == 250.0
    assert qty_only_decls["NET_QUANTITY"].normalized_unit == "ml"
    assert qty_only_decls["PRODUCT_NAME"].extraction_status == "MISSING"


def test_phone_number_never_extracted_as_manufacturing_date():
    """OR CALL US AT: 0120-2400286 must never become a manufacturing date (e.g. '2400-20')."""
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Batch No. and Manufacturing Date) to :", "confidence": 0.99, "bbox": [50, 100, 320, 122], "source_image_id": "img-1"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.99, "bbox": [50, 128, 300, 150], "source_image_id": "img-1"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["MANUFACTURING_DATE"].extraction_status != "FOUND"
    assert decls["MANUFACTURING_DATE"].normalized_value is None

    # Direct single-block phone text even with a date-like prefix must also be rejected
    direct_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Manufacturing Date: OR CALL US AT: 0120-2400286", "confidence": 0.98, "bbox": [10, 10, 380, 35]}
        ])
    }
    assert direct_decls["MANUFACTURING_DATE"].extraction_status != "FOUND"
    assert direct_decls["MANUFACTURING_DATE"].normalized_value is None


def test_consumer_care_mentioning_manufacturing_date_never_pairs_with_phone():
    """Consumer-care prose mentioning Manufacturing Date must not pair with nearby phone numbers, even date-like ones."""
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "For complaints quote Batch No. and Manufacturing Date", "confidence": 0.98, "bbox": [40, 100, 420, 122], "source_image_id": "img-care"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.99, "bbox": [40, 128, 300, 150], "source_image_id": "img-care"},
        {"text": "Helpline: 01-2026", "confidence": 0.97, "bbox": [40, 154, 220, 176], "source_image_id": "img-care"},
        {"text": "Mobile: 11-2025", "confidence": 0.97, "bbox": [40, 180, 210, 202], "source_image_id": "img-care"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["MANUFACTURING_DATE"].extraction_status != "FOUND"
    assert decls["MANUFACTURING_DATE"].normalized_value is None


def test_genuine_manufacturing_date_and_multiline_multi_image_preserved():
    """Genuine inline, multiline/multi-block, and multi-image manufacturing dates must remain accurate."""
    extractor = DeclarationExtractor()
    blocks = [
        # Consumer-care phone distractor on img-front
        {"text": "For complaints mention Batch No. and Manufacturing Date", "confidence": 0.98, "bbox": [40, 100, 420, 122], "source_image_id": "img-front"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.99, "bbox": [40, 128, 300, 150], "source_image_id": "img-front"},
        # Genuine multi-block manufacturing date on img-back
        {"text": "Mfg. Date:", "confidence": 0.91, "bbox": [40, 200, 140, 222], "source_image_id": "img-back"},
        {"text": "05/2026", "confidence": 0.96, "bbox": [40, 228, 130, 250], "source_image_id": "img-back"},
        # Genuine multiline manufacturer on img-back
        {"text": "Manufactured by:", "confidence": 0.92, "bbox": [40, 300, 180, 322], "source_image_id": "img-back"},
        {"text": "Zenith Foods", "confidence": 0.97, "bbox": [40, 328, 200, 350], "source_image_id": "img-back"},
        {"text": "Pvt. Ltd.", "confidence": 0.95, "bbox": [40, 354, 150, 376], "source_image_id": "img-back"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    mfg_date = decls["MANUFACTURING_DATE"]
    assert mfg_date.extraction_status == "FOUND"
    assert mfg_date.normalized_value == "2026-05"
    assert mfg_date.source_image_id == "img-back"
    assert mfg_date.bounding_box == [40.0, 228.0, 130.0, 250.0]
    assert mfg_date.confidence == 0.96

    mfg = decls["MANUFACTURER"]
    assert mfg.extraction_status == "FOUND"
    assert mfg.normalized_value == "Zenith Foods Pvt. Ltd."
    assert mfg.source_image_id == "img-back"
    assert mfg.bounding_box == [40.0, 328.0, 200.0, 376.0]


def test_net_quantity_no_whitespace_labels():
    """Whitespaceless OCR-merged labels like NETWEIGHT: 440g and NetQuantity: 250 g must match as primary."""
    extractor = DeclarationExtractor()
    for text, exp_val, exp_unit in [
        ("NETWEIGHT: 440g", 440.0, "g"),
        ("NetQuantity: 250 g", 250.0, "g"),
    ]:
        decls = {
            d.field_name: d
            for d in extractor.extract([
                {"text": text, "confidence": 0.98, "bbox": [50, 50, 220, 72], "source_image_id": "img-q"}
            ])
        }
        qty = decls["NET_QUANTITY"]
        assert qty.extraction_status == "FOUND"
        assert qty.normalized_value == exp_val
        assert qty.normalized_unit == exp_unit
        assert "label_tier=strong" in (qty.selection_reason or "")
        assert "qty_role=primary" in (qty.selection_reason or "")
        assert qty.confidence >= 0.90


def test_two_column_interleaved_nutrition_never_beats_net_quantity():
    """Two-column layouts with interleaved right-column fields must preserve nutrition context and prefer NETWEIGHT."""
    blocks = [
        {"text": "NUTRITIONALINFORMATION", "confidence": 0.99, "bbox": [230, 290, 425, 315], "source_image_id": "img-2col"},
        {"text": "Manufactured by:", "confidence": 0.99, "bbox": [460, 285, 610, 305], "source_image_id": "img-2col"},
        {"text": "Acme Snacks Pvt. Ltd.,", "confidence": 0.99, "bbox": [460, 308, 650, 326], "source_image_id": "img-2col"},
        {"text": "Per 100 g", "confidence": 0.99, "bbox": [380, 320, 430, 335], "source_image_id": "img-2col"},
        {"text": "PRODUCT OF INDIA", "confidence": 0.99, "bbox": [460, 345, 580, 365], "source_image_id": "img-2col"},
        {"text": "2.9g", "confidence": 0.99, "bbox": [385, 360, 422, 376], "source_image_id": "img-2col"},
        {"text": "34.5 g", "confidence": 0.96, "bbox": [385, 378, 422, 392], "source_image_id": "img-2col"},
        {"text": "NETWEIGHT: 440g", "confidence": 0.97, "bbox": [230, 620, 330, 642], "source_image_id": "img-2col"},
    ]
    from services.extraction.document import build_structured_document

    sdoc = build_structured_document(blocks)
    img_doc = sdoc.images["img-2col"]
    by_txt = {ln.text: ln for ln in img_doc.lines}
    assert by_txt["Per 100 g"].is_nutrition is True
    assert by_txt["2.9g"].is_nutrition is True
    assert by_txt["34.5 g"].is_nutrition is True
    assert by_txt["PRODUCT OF INDIA"].is_nutrition is False
    assert by_txt["NETWEIGHT: 440g"].is_nutrition is False

    decls = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
    qty = decls["NET_QUANTITY"]
    assert qty.extraction_status == "FOUND"
    assert qty.normalized_value == 440.0
    assert qty.normalized_unit == "g"


def test_consumer_service_manager_and_or_prefixed_sublabels():
    """THE CONSUMER SERVICE MANAGER and OR CALL/E-MAIL/VISIT US AT lines must group into complete CONSUMER_CARE."""
    blocks = [
        {"text": "For Feedback or Queries, Write (Indicating", "confidence": 0.99, "bbox": [460, 384, 697, 405], "source_image_id": "img-cc"},
        {"text": "Batch No. and Manufacturing Date) to :", "confidence": 0.98, "bbox": [460, 406, 682, 424], "source_image_id": "img-cc"},
        {"text": "THE CONSUMER SERVICE MANAGER,", "confidence": 0.99, "bbox": [460, 425, 670, 444], "source_image_id": "img-cc"},
        {"text": "ZENITH SNACKS PVT. LTD.", "confidence": 0.99, "bbox": [459, 446, 680, 465], "source_image_id": "img-cc"},
        {"text": "C-31, SECTOR-62, NOIDA-201307,", "confidence": 0.99, "bbox": [460, 466, 665, 484], "source_image_id": "img-cc"},
        {"text": "GAUTAM BUDH NAGAR (UP), INDIA.", "confidence": 0.99, "bbox": [460, 485, 677, 504], "source_image_id": "img-cc"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.98, "bbox": [460, 506, 647, 524], "source_image_id": "img-cc"},
        {"text": "OR E-MAIL US AT: SALES@EXAMPLE.COM", "confidence": 0.99, "bbox": [460, 525, 701, 545], "source_image_id": "img-cc"},
        {"text": "VISIT US AT: WWW.EXAMPLE.COM", "confidence": 0.99, "bbox": [461, 546, 701, 566], "source_image_id": "img-cc"},
        {"text": "READY-TO-EAT SAVOURIES (PROPRIETARY FOOD)", "confidence": 0.99, "bbox": [465, 568, 699, 588], "source_image_id": "img-cc"},
    ]
    decls = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
    care = decls["CONSUMER_CARE"]
    assert care.extraction_status == "FOUND"
    assert care.source_image_id == "img-cc"
    care_str = str(care.normalized_value)
    care_raw = str(care.raw_value)
    assert "0120-2400286" in care_str
    assert "SALES@EXAMPLE.COM" in care_str
    assert "ZENITH SNACKS PVT. LTD." in care_raw
    assert "WWW.EXAMPLE.COM" in care_raw
    assert "PROPRIETARY FOOD" not in care_str
    assert "PROPRIETARY FOOD" not in care_raw
    assert care.structured_value is not None
    assert care.structured_value["contact_person"] == "THE CONSUMER SERVICE MANAGER"
    assert "ZENITH SNACKS PVT. LTD." in (care.structured_value["contact_address"] or "")
    assert "0120-2400286" in care.structured_value["phones"]
    assert "SALES@EXAMPLE.COM" in care.structured_value["emails"]
    assert "WWW.EXAMPLE.COM" in care.structured_value["urls"]
    assert decls["MANUFACTURING_DATE"].extraction_status != "FOUND"


def test_consumer_care_vanity_and_alphanumeric_phone_classification():
    """Vanity toll-free numbers classify into structured_value['phones'] while addresses stay excluded."""
    extractor = DeclarationExtractor()

    for label_text, expected_phone in [
        ("Consumer Care: 1800-COFFEE", "1800-COFFEE"),
        ("ConsumerCare: 1800-COFFEE", "1800-COFFEE"),
        ("Toll-Free: 1-800-FLOWERS", "1-800-FLOWERS"),
        ("Helpline: 1800-222-HELP", "1800-222-HELP"),
    ]:
        blocks = [{"text": label_text, "confidence": 0.99, "bbox": [50, 50, 280, 72], "source_image_id": "img-van"}]
        decls = {d.field_name: d for d in extractor.extract(blocks)}
        care = decls["CONSUMER_CARE"]
        assert care.extraction_status == "FOUND", f"Failed on {label_text}"
        assert expected_phone in str(care.normalized_value)
        assert expected_phone in str(care.raw_value)
        assert care.structured_value is not None
        assert care.structured_value["phones"] == [expected_phone]
        assert care.structured_value["contact_address"] is None

    # Ordinary addresses, PINs, company codes, and numeric helplines must classify accurately
    mixed_blocks = [
        {"text": "Consumer Care: Acme Foods Ltd.", "confidence": 0.99, "bbox": [50, 50, 320, 72], "source_image_id": "img-addr"},
        {"text": "C-31, SECTOR-62, NOIDA-201307", "confidence": 0.99, "bbox": [50, 78, 320, 98], "source_image_id": "img-addr"},
        {"text": "1800 Main Street, Jaipur", "confidence": 0.99, "bbox": [50, 104, 300, 124], "source_image_id": "img-addr"},
        {"text": "Phone: 1800 103 6286", "confidence": 0.99, "bbox": [50, 130, 260, 150], "source_image_id": "img-addr"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.99, "bbox": [50, 156, 300, 176], "source_image_id": "img-addr"},
    ]
    mixed_care = next(d for d in extractor.extract(mixed_blocks) if d.field_name == "CONSUMER_CARE")
    assert mixed_care.extraction_status == "FOUND"
    assert mixed_care.structured_value is not None
    assert mixed_care.structured_value["phones"] == ["1800 103 6286", "0120-2400286"]
    addr = mixed_care.structured_value["contact_address"] or ""
    assert "C-31, SECTOR-62, NOIDA-201307" in addr
    assert "1800 Main Street, Jaipur" in addr


def test_product_name_rejects_promotional_tagline_stacking_and_preserves_legitimate_titles():
    """Promotional taglines/sentences must not stack onto prominent titles while valid stacked titles survive."""
    extractor = DeclarationExtractor()

    # Prominent short title + brand above + smaller promotional tagline + seal copy below
    snack_blocks = [
        {"text": "EASY SEAL TO KEEP THE CONTENTS FRESH", "confidence": 0.99, "bbox": [237, 124, 398, 143], "source_image_id": "img-snack"},
        {"text": "Acme Brand", "confidence": 0.99, "bbox": [414, 160, 522, 190], "source_image_id": "img-snack"},
        {"text": "CRUNCHMIX", "confidence": 1.00, "bbox": [330, 212, 604, 262], "source_image_id": "img-snack"},
        {"text": "RELISH THE GOODNESS OF DELIGHTFUL SAVOURY TREATS", "confidence": 0.99, "bbox": [317, 268, 619, 286], "source_image_id": "img-snack"},
        {"text": "Manufactured by: Acme Foods Pvt. Ltd.", "confidence": 0.99, "bbox": [460, 300, 660, 320], "source_image_id": "img-snack"},
        {"text": "(UP) India.", "confidence": 0.99, "bbox": [460, 325, 530, 342], "source_image_id": "img-snack"},
        {"text": "Net Weight: 200 g", "confidence": 0.99, "bbox": [237, 500, 380, 520], "source_image_id": "img-snack"},
    ]
    snack_decls = {d.field_name: d for d in extractor.extract(snack_blocks)}
    pn = str(snack_decls["PRODUCT_NAME"].normalized_value)
    assert snack_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert pn in {"Acme Brand CRUNCHMIX", "CRUNCHMIX"}
    assert "RELISH" not in pn and "DELIGHTFUL" not in pn and "EASY SEAL" not in pn

    # Single prominent title without brand above must still extract cleanly without concatenating tagline
    no_brand_blocks = [
        {"text": "CRUNCHMIX", "confidence": 1.00, "bbox": [330, 180, 604, 232], "source_image_id": "img-nb"},
        {"text": "RELISH THE GOODNESS OF DELIGHTFUL SAVOURY TREATS", "confidence": 0.99, "bbox": [317, 240, 619, 258], "source_image_id": "img-nb"},
        {"text": "Manufactured by: Acme Foods Pvt. Ltd.", "confidence": 0.99, "bbox": [320, 300, 620, 320], "source_image_id": "img-nb"},
        {"text": "Net Weight: 200 g", "confidence": 0.99, "bbox": [320, 330, 480, 350], "source_image_id": "img-nb"},
    ]
    nb_decls = {d.field_name: d for d in extractor.extract(no_brand_blocks)}
    assert nb_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert nb_decls["PRODUCT_NAME"].normalized_value == "CRUNCHMIX"

    # Legitimate stacked brand + model title and title + concentration qualifier stay intact
    stacked_blocks = [
        {"text": "nova", "confidence": 0.97, "bbox": [100, 100, 210, 130], "source_image_id": "img-ear"},
        {"text": "Pro Earbuds 2", "confidence": 0.99, "bbox": [100, 132, 320, 172], "source_image_id": "img-ear"},
        {"text": "MRP Rs. 1,999", "confidence": 0.98, "bbox": [100, 400, 260, 420], "source_image_id": "img-ear"},
    ]
    ear_decls = {d.field_name: d for d in extractor.extract(stacked_blocks)}
    assert ear_decls["PRODUCT_NAME"].normalized_value == "Nova Pro Earbuds 2"

    serum_blocks = [
        {"text": "Niacinamide", "confidence": 1.0, "bbox": [120, 200, 290, 232], "source_image_id": "img-ser"},
        {"text": "10%", "confidence": 1.0, "bbox": [230, 238, 290, 268], "source_image_id": "img-ser"},
        {"text": "Net Volume: 30 ml", "confidence": 0.98, "bbox": [120, 360, 280, 380], "source_image_id": "img-ser"},
    ]
    ser_decls = {d.field_name: d for d in extractor.extract(serum_blocks)}
    assert ser_decls["PRODUCT_NAME"].normalized_value == "Niacinamide 10%"


def test_relative_word_based_shelf_life_and_no_fabricated_calendar_date():
    """Word-based shelf-life phrases extract as relative EXPIRY_DATE without inventing calendar dates."""
    extractor = DeclarationExtractor()

    # 1. OCR-merged word duration + missing MFG date -> never invent a calendar date
    decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "MFG DATE :", "confidence": 0.89, "bbox": [50, 200, 140, 220], "source_image_id": "img-rel"},
            {"text": "BEST BEFOREFIVE MONTHS FROM MANUFACTURE", "confidence": 0.97, "bbox": [50, 260, 360, 290], "source_image_id": "img-rel"},
            {"text": "PACKAGED IN A PROTECTIVE ATMOSPHERE", "confidence": 0.99, "bbox": [370, 262, 620, 288], "source_image_id": "img-rel"},
        ])
    }
    exp = decls["EXPIRY_DATE"]
    assert exp.extraction_status == "FOUND"
    assert exp.normalized_value == "5 months"
    assert exp.raw_value == "FIVE MONTHS FROM MANUFACTURE"
    assert exp.structured_value is not None
    assert exp.structured_value["date_type"] == "relative_shelf_life"
    assert exp.structured_value["duration_value"] == 5
    assert exp.structured_value["duration_unit"] == "months"
    assert exp.structured_value["anchor"] == "manufacture"
    # MANUFACTURING_DATE remains missing/uncertain (no fabricated date)
    assert decls["MANUFACTURING_DATE"].extraction_status in {"MISSING", "UNCERTAIN"}
    assert decls["MANUFACTURING_DATE"].normalized_value is None

    # 2. Variants ("from date of packing", hyphenated numbers, days, split label/value blocks)
    packing_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Best before twelve months from date of packing", "confidence": 0.98, "bbox": [40, 40, 420, 64]}
        ])
    }
    assert packing_decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert packing_decls["EXPIRY_DATE"].normalized_value == "12 months"
    assert packing_decls["EXPIRY_DATE"].structured_value["anchor"] == "packaging"
    # Must NOT create false MANUFACTURING_DATE from "from date of packing"
    assert packing_decls["MANUFACTURING_DATE"].extraction_status == "MISSING"

    compound_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Best before twenty-four months", "confidence": 0.97, "bbox": [40, 40, 320, 64]}
        ])
    }
    assert compound_decls["EXPIRY_DATE"].normalized_value == "24 months"
    assert compound_decls["EXPIRY_DATE"].structured_value["duration_value"] == 24

    days_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Best before sixty days", "confidence": 0.97, "bbox": [40, 40, 280, 64]}
        ])
    }
    assert days_decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert days_decls["EXPIRY_DATE"].normalized_value == "60 days"
    assert days_decls["EXPIRY_DATE"].structured_value["duration_value"] == 60
    assert days_decls["EXPIRY_DATE"].structured_value["duration_unit"] == "days"
    split_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Best Before:", "confidence": 0.96, "bbox": [40, 40, 150, 64]},
            {"text": "Six Months from Manufacture", "confidence": 0.98, "bbox": [160, 40, 420, 64]},
        ])
    }
    assert split_decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert split_decls["EXPIRY_DATE"].normalized_value == "6 months"
    assert split_decls["EXPIRY_DATE"].structured_value["date_type"] == "relative_shelf_life"
    assert split_decls["EXPIRY_DATE"].structured_value["anchor"] == "manufacture"

    # 3. Absolute expiry date extraction preserved and marked absolute_date
    abs_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Exp. Date: 12/2028", "confidence": 0.98, "bbox": [40, 40, 220, 64]}
        ])
    }
    assert abs_decls["EXPIRY_DATE"].extraction_status == "FOUND"
    assert abs_decls["EXPIRY_DATE"].normalized_value == "2028-12"
    assert abs_decls["EXPIRY_DATE"].structured_value == {"date_type": "absolute_date"}


def test_workstream1_net_quantity_eu_cl_concentration_and_multicolumn_nutrition():
    extractor = DeclarationExtractor()

    # 1. EU estimated prefix/suffix & cl / fl oz
    for text, exp_val, exp_unit in [
        ("e80ml", 80.0, "ml"),
        ("330mle", 330.0, "ml"),
        ("75 cl", 75.0, "cl"),
        ("2.8 FL. OZ.", 2.8, "fl oz"),
    ]:
        decls = {d.field_name: d for d in extractor.extract([{"text": text, "confidence": 0.96, "bbox": [20, 20, 140, 44]}])}
        assert decls["NET_QUANTITY"].extraction_status == "FOUND", f"failed on {text}"
        assert decls["NET_QUANTITY"].normalized_value == exp_val
        assert decls["NET_QUANTITY"].normalized_unit == exp_unit

    # 2. Concentration ratios and Pour 100g nutrition must abstain
    conc_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Dry residue: 180 mg/L", "confidence": 0.96, "bbox": [20, 20, 220, 42]},
            {"text": "Sodium: 3 mg/l", "confidence": 0.96, "bbox": [20, 50, 180, 72]},
            {"text": "Pour 100g: 250 kJ, Glucides: 14g", "confidence": 0.96, "bbox": [20, 82, 280, 104]},
        ])
    }
    assert conc_decls["NET_QUANTITY"].extraction_status == "MISSING"

    # 3. Interleaved multi-column nutrition vs explicit Net Weight
    col_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "NUTRITIONALINTO", "confidence": 0.94, "bbox": [20, 20, 180, 40]},
            {"text": "NETWEIGHT: 440g", "confidence": 0.97, "bbox": [340, 22, 520, 44]},
            {"text": "Protein 12g", "confidence": 0.95, "bbox": [20, 48, 160, 68]},
            {"text": "Total Sugar 2.9 g", "confidence": 0.95, "bbox": [20, 74, 175, 94]},
        ])
    }
    assert col_decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert col_decls["NET_QUANTITY"].normalized_value == 440.0
    assert col_decls["NET_QUANTITY"].normalized_unit == "g"


def test_workstream2_product_name_noise_stacking_and_two_line_front():
    extractor = DeclarationExtractor()

    # 1. Two-line sparse front should keep large hero brand instead of normalizing against itself
    sparse_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "FERRERO", "confidence": 0.92, "bbox": [100, 40, 260, 74]},
            {"text": "nutella", "confidence": 0.96, "bbox": [40, 110, 420, 411]},
        ])
    }
    assert sparse_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert sparse_decls["PRODUCT_NAME"].normalized_value == "nutella"

    # 2. Exclude qualifier/warning/recycling noise; stack SUNBLOCK + CREAM and reconcile brand+title
    prod_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "TRESemme", "confidence": 0.97, "bbox": [120, 30, 340, 95], "source_image_id": "front"},
            {"text": "Flawless", "confidence": 0.96, "bbox": [130, 120, 330, 168], "source_image_id": "front"},
            {"text": "CURLS", "confidence": 0.96, "bbox": [140, 174, 320, 222], "source_image_id": "front"},
            {"text": "SPF 90", "confidence": 0.98, "bbox": [140, 250, 240, 290], "source_image_id": "front"},
            {"text": "CAUTION: Rinse eyes immediately if contact.", "confidence": 0.96, "bbox": [40, 60, 440, 84], "source_image_id": "back"},
            {"text": "Pensez au tri PAP 21", "confidence": 0.95, "bbox": [40, 92, 260, 114], "source_image_id": "back"},
        ])
    }
    assert prod_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert prod_decls["PRODUCT_NAME"].normalized_value != "SPF 90"
    assert "TRESemme" in prod_decls["PRODUCT_NAME"].normalized_value
    assert "Flawless CURLS" in prod_decls["PRODUCT_NAME"].normalized_value

    # 3. Cross-image consensus boosts verbatim full title over isolated hero brand word
    cons_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "ESENSUAL", "confidence": 0.99, "bbox": [100, 40, 380, 130], "source_image_id": "front"},
            {"text": "HAND AND", "confidence": 0.98, "bbox": [120, 200, 320, 232], "source_image_id": "front"},
            {"text": "BODY LOTION", "confidence": 0.98, "bbox": [120, 234, 340, 266], "source_image_id": "front"},
            {"text": "ESENSUAL HAND AND BODY LOTION", "confidence": 0.97, "bbox": [40, 40, 360, 68], "source_image_id": "back"},
            {"text": "Ingredients: Aqua, Glycerin", "confidence": 0.96, "bbox": [40, 100, 280, 124], "source_image_id": "back"},
        ])
    }
    assert cons_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert cons_decls["PRODUCT_NAME"].normalized_value == "ESENSUAL HAND AND BODY LOTION"


def test_workstream3_date_prefixes_pointers_and_dual_price_crimp():
    extractor = DeclarationExtractor()

    # 1. PD / EXD with concatenated lot/timestamp & dual-price crimp stamp
    direct_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "PD: 23/10/2025L07", "confidence": 0.95, "bbox": [20, 20, 220, 44]},
            {"text": "EXD: 23/10/202819:44", "confidence": 0.95, "bbox": [20, 50, 230, 74]},
            {"text": "MRP Rs. 190.00,1.90/ml", "confidence": 0.96, "bbox": [20, 84, 240, 108]},
        ])
    }
    assert direct_decls["MANUFACTURING_DATE"].normalized_value == "2025-10-23"
    assert direct_decls["EXPIRY_DATE"].normalized_value == "2028-10-23"
    assert direct_decls["MRP"].extraction_status == "FOUND"
    assert direct_decls["MRP"].normalized_value == 190.0

    # 2. Coding-area pointer + crimp stamps across batch photos must resolve cleanly without conflict
    crimp_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "#MFD SEE CODING AREA", "confidence": 0.95, "bbox": [30, 30, 260, 54], "source_image_id": "back1"},
            {"text": "#23/05/26/1B52K", "confidence": 0.96, "bbox": [60, 200, 250, 224], "source_image_id": "back1"},
            {"text": "13/02/25/2B40K", "confidence": 0.94, "bbox": [280, 60, 304, 240], "source_image_id": "back2"},
            {"text": "For complaints call 0120-2400286", "confidence": 0.96, "bbox": [30, 280, 340, 304], "source_image_id": "back1"},
        ])
    }
    assert crimp_decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert crimp_decls["MANUFACTURING_DATE"].normalized_value == "2026-05-23"

    # 3. Dual chronological dates via "Mfg. Date & Use Before: See on top"
    top_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Mfg. Date & Use Before: See on top", "confidence": 0.95, "bbox": [30, 30, 340, 54], "source_image_id": "back"},
            {"text": "01/04/2025L02", "confidence": 0.96, "bbox": [50, 40, 200, 66], "source_image_id": "top"},
            {"text": "01/04/202710:15", "confidence": 0.96, "bbox": [50, 72, 220, 98], "source_image_id": "top"},
        ])
    }
    assert top_decls["MANUFACTURING_DATE"].normalized_value == "2025-04-01"
    assert top_decls["EXPIRY_DATE"].normalized_value == "2027-04-01"


def test_workstream4_international_care_vanity_origin_by_and_pkg_mtrl():
    extractor = DeclarationExtractor()

    # 1. Made in Country by Company + vanity 1-888-4-LOREAL + Pkg. Mtrl. Mfd. By exclusion
    decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "Made in United Arab Emirates by Dabur International Ltd., P.O. Box 16944, Dubai-U.A.E.", "confidence": 0.96, "bbox": [20, 20, 520, 44]},
            {"text": "Pkg. Mtrl. Mfd. By: Huhtamaki PPL Ltd.", "confidence": 0.96, "bbox": [20, 52, 340, 74]},
            {"text": "INFO: Questions? 1-888-4-LOREAL", "confidence": 0.96, "bbox": [20, 82, 320, 104]},
            {"text": "Ingredients: Aqua, Glycerin, Fragrance", "confidence": 0.95, "bbox": [20, 120, 340, 142]},
            {"text": "Cosmetic Trading LLC, Dubai-U.A.E.", "confidence": 0.95, "bbox": [20, 148, 320, 170]},
        ])
    }
    assert decls["COUNTRY_OF_ORIGIN"].normalized_value == "UAE"
    assert decls["MANUFACTURER"].normalized_value == "Dabur International Ltd."
    assert decls["CONSUMER_CARE"].extraction_status == "FOUND"
    assert "1-888-4-LOREAL" in decls["CONSUMER_CARE"].structured_value["phones"]

    # 2. Regional UK/ROI blocks stay CONSUMER_CARE without false MANUFACTURER
    reg_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "(UK) Ferrero, 889 Greenford Road, Greenford, UB6 0HE.", "confidence": 0.96, "bbox": [20, 40, 440, 62]},
            {"text": "(ROI) Ferrero, Kinsale Road, Cork.", "confidence": 0.96, "bbox": [20, 66, 360, 88]},
        ])
    }
    assert reg_decls["MANUFACTURER"].extraction_status == "MISSING"
    assert reg_decls["CONSUMER_CARE"].extraction_status == "FOUND"
    assert "889 Greenford Road" in reg_decls["CONSUMER_CARE"].normalized_value

    # 3. Two-digit grouped standalone toll-free (e.g. 0800 00 34 34) and unlabeled corporate+postal block
    intl_decls = {
        d.field_name: d
        for d in extractor.extract([
            {"text": "www.example-brand.com Nordic Home AB", "confidence": 0.99, "bbox": [40, 100, 380, 124]},
            {"text": "AA-123456 SE-343 81 Almhult", "confidence": 0.98, "bbox": [40, 126, 340, 150]},
            {"text": "Sodium", "confidence": 0.99, "bbox": [40, 180, 120, 200]},
            {"text": "9", "confidence": 0.99, "bbox": [160, 180, 190, 200]},
            {"text": "0800 00 34 34", "confidence": 0.99, "bbox": [40, 230, 260, 254]},
        ])
    }
    assert intl_decls["MANUFACTURER"].extraction_status == "FOUND"
    assert intl_decls["MANUFACTURER"].normalized_value == "Nordic Home AB"
    assert intl_decls["CONSUMER_CARE"].extraction_status == "FOUND"
    assert "0800 00 34 34" in intl_decls["CONSUMER_CARE"].structured_value["phones"]




@pytest.mark.parametrize("printed", ["MRP109/-", "MRP8150.00", "MRP ₹8150"])
def test_mrp_explicit_price_format_disambiguates_glued_label(printed):
    declarations = DeclarationExtractor().extract([
        {"text": printed, "confidence": 0.99, "bbox": [10, 10, 90, 30]},
    ])
    mrp = next(field for field in declarations if field.field_name == "MRP")
    assert mrp.extraction_status == "FOUND"
    assert mrp.normalized_value == (109 if printed == "MRP109/-" else 8150)

def test_unresolved_date_heading_preserves_image_and_box():
    heading = {"text": "Manufacturing date:", "source_image_id": "label-back",
               "bbox": [10, 20, 160, 42], "confidence": 0.97}
    item = next(d for d in DeclarationExtractor().extract([heading]) if d.field_name == "MANUFACTURING_DATE")
    assert item.extraction_status == "MISSING" and item.review_status == "NEEDS_REVIEW"
    assert item.normalized_value is None
    assert item.source_image_id == "label-back"
    assert item.source_text == heading["text"]
    assert item.bounding_box == heading["bbox"]


def test_equivalent_quantities_share_comparison_value_and_preserve_printed_units():
    extractor = DeclarationExtractor()
    for printed, value, unit in [("1 kg", 1, "kg"), ("1000 g", 1000, "g")]:
        item = next(d for d in extractor.extract([{"text": f"Net Quantity: {printed}",
                    "bbox": [10, 20, 160, 42], "confidence": 0.97}]) if d.field_name == "NET_QUANTITY")
        assert printed in item.raw_value
        assert (item.normalized_value, item.normalized_unit) == (value, unit)
        assert item.structured_value["comparison_quantity"] == {"value": 1000, "unit": "g"}
    both = extractor.extract([{"text": f"Net Quantity: {q}", "source_image_id": image,
                               "bbox": [10, 20, 160, 42], "confidence": 0.97}
                              for q, image in [("1 kg", "front"), ("1000 g", "back")]])
    assert next(d for d in both if d.field_name == "NET_QUANTITY").extraction_status == "FOUND"


def test_manufacturer_keeps_the_postal_address_without_changing_the_name():
    from services.extraction.parsers.entity_parser import extract_postal_address
    text = ("Manufactured by:\nNimbus Orchard Pvt. Ltd.\nPlot 7, Sample Estate,\nTestpur - 560001, Karnataka\n"
            "Follow Us: @nimbus")
    assert extract_postal_address(text, "Nimbus Orchard Pvt. Ltd.") == "Plot 7, Sample Estate, Testpur - 560001, Karnataka"
    assert extract_postal_address("Mfd by Nimbus Orchard Pvt. Ltd. Shake well before use", "Nimbus Orchard Pvt. Ltd.") is None
    name = "Nimbus Orchard Pvt. Ltd."
    assert extract_postal_address(f"Mfd by {name}\nMade in India", name) is None
    assert extract_postal_address(f"Mfd by {name}\nCall 987 654 3210 today", name) is None
    assert extract_postal_address(f"Mfd by {name}\nUnit 4, Phase 2 560001", name) == "Unit 4, Phase 2 560001"
    blocks = [{"text": line, "bbox": [10, 10 + 30 * i, 400, 34 + 30 * i], "confidence": 0.95}
              for i, line in enumerate(text.split("\n"))]
    found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}["MANUFACTURER"]
    assert found.raw_value == "Nimbus Orchard Pvt. Ltd." and "560001" in found.address


def test_shelf_life_duration_that_wraps_to_the_next_line():
    blocks = [{"text": "USE BEFORE EIGHTEEN", "bbox": [100, 500, 520, 560], "confidence": 0.9},
              {"text": "MONTHS FROM DATE OF PACKING", "bbox": [90, 548, 530, 620], "confidence": 0.9}]
    found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}["EXPIRY_DATE"]
    assert found.extraction_status == "FOUND" and found.normalized_value == "18 months"
    # An unrelated line further down is not part of the statement.
    far = [blocks[0], {**blocks[1], "bbox": [90, 900, 530, 960]}]
    assert {d.field_name: d for d in DeclarationExtractor().extract(far)}["EXPIRY_DATE"].extraction_status != "FOUND"


def test_a_maker_label_with_a_dot_is_not_a_date_label():
    from services.extraction.lexicon import match_field_labels
    for text in ("Mfg. by: Acme Foods", "Mfd. by Acme Foods", "For mfg. unit see below", "Pkd. for Acme"):
        assert "MANUFACTURING_DATE" not in {match.field for match in match_field_labels(text)}, text
    for text in ("Mfg. 05/2031", "Mfd: 05/2031", "Pkd. on 05/2031"):
        assert "MANUFACTURING_DATE" in {match.field for match in match_field_labels(text)}, text


def test_a_pointer_to_the_maker_is_neither_a_company_nor_a_date():
    blocks = [{"text": "Pkd. by: for packing unit see cap", "bbox": [100, 100, 420, 130], "confidence": 0.95},
              {"text": "3/2031", "bbox": [440, 100, 560, 130], "confidence": 0.95}]
    found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}
    assert found["MANUFACTURER"].extraction_status != "FOUND"
    assert found["MANUFACTURING_DATE"].extraction_status != "FOUND"


def test_a_title_naming_the_commodity_beats_a_larger_brand():
    def block(text, y, height):
        return {"text": text, "bbox": [60, y, 700, y + height], "confidence": 0.95}
    body = [block(f"some small printed line number {i}", 600 + 30 * i, 20) for i in range(5)]
    found = {d.field_name: d for d in DeclarationExtractor().extract(
        [block("Zorvia", 40, 180), block("Iodised Crystal Salt", 320, 90), *body])}["PRODUCT_NAME"]
    assert "Crystal Salt" in found.raw_value
    # A kind-of-product line directly under a title completes it.
    found = {d.field_name: d for d in DeclarationExtractor().extract(
        [block("Vitamin C 10%", 100, 60), block("Face Serum", 165, 40), *body])}["PRODUCT_NAME"]
    assert "Vitamin C 10%" in found.raw_value and "Face Serum" in found.raw_value


def test_a_labelled_product_name_is_not_replaced_by_a_noun_headline():
    blocks = [{"text": "SOAP", "bbox": [60, 40, 700, 220], "confidence": 0.95},
              {"text": "Product Name: Zorvia Classic", "bbox": [60, 400, 500, 425], "confidence": 0.95},
              *({"text": f"small printed line number {i}", "bbox": [60, 600 + 30 * i, 500, 620 + 30 * i],
                 "confidence": 0.95} for i in range(5))]
    found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}["PRODUCT_NAME"]
    assert found.normalized_value and "Zorvia Classic" in str(found.normalized_value)


def test_a_period_after_opening_is_not_an_expiry():
    for first, second in (("Best before", "3 months after opening"), ("Use within", "3 months of opening")):
        blocks = [{"text": first, "bbox": [100, 500, 420, 540], "confidence": 0.9},
                  {"text": second, "bbox": [100, 545, 520, 585], "confidence": 0.9}]
        found = {d.field_name: d for d in DeclarationExtractor().extract(blocks)}["EXPIRY_DATE"]
        assert found.selection_reason != "shelf_life_across_two_lines"
