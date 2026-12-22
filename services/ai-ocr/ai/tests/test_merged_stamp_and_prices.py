"""Regression on stored OCR text and geometry. No OCR service or dossier writes."""

import copy

import pytest

from services.extraction.extractor import DeclarationExtractor


def block(text, bbox, confidence=0.99, source="back", **metadata):
    return {"text": text, "bbox": bbox, "confidence": confidence,
            "source_image_id": source, **metadata}


def extract(blocks):
    return {item.field_name: item for item in DeclarationExtractor().extract(blocks)}


def headers(left="DATE OF MANUFACTURE", right="DATE OF EXPIRY"):
    return [block(left, [376, 1273, 670, 1314]), block(right, [797, 1266, 992, 1310])]


def test_glucon_d_retained_stamp_and_promo():
    stamp = "A02105N29/01/2628/07/27L9"
    stamp_box = [220, 1347, 915, 1420]
    blocks = headers() + [
        block("LOTNO.", [146, 1278, 242, 1315]),
        block(stamp, stamp_box, 0.99926, ocr_pass="dot_matrix_roi"),
        block("Rs.215.00 (Rs.0.48.Per 9) 10:29", [217, 1398, 912, 1468], 0.99291),
        block("MRP Rs. (Incl. of all taxes); (Unit Sale Price Rs. per g)", [166, 1501, 749, 1540]),
        block("Pock worth Rs.55/-", [473, 203, 900, 244], 0.94173),
        block("Pock worth Rs.55/-", [533, 443, 863, 479], 0.93808, "front"),
    ]
    before = copy.deepcopy(blocks)
    result = extract(blocks)
    for name, raw, iso, kind in (
        ("MANUFACTURING_DATE", "29/01/26", "2026-01-29", "manufacture"),
        ("EXPIRY_DATE", "28/07/27", "2027-07-28", "expiry"),
    ):
        value = result[name]
        assert value.extraction_status == "FOUND"
        assert (value.raw_value, value.normalized_value) == (raw, iso)
        assert value.structured_value["label_meaning"] == kind
        assert value.source_text == stamp
        assert value.bounding_box == stamp_box
        assert value.source_image_id == "back"
        assert value.value_bounding_box is None
        assert len(value.source_block_indices) == 2
    mrp = result["MRP"]
    assert mrp.extraction_status == "FOUND"
    assert mrp.normalized_value == 215.0
    promo = mrp.structured_value["promotional_prices"]
    assert {r["source_image_id"] for r in promo} == {"front", "back"}
    assert {r["amount"] for r in promo} == {55.0}
    assert all("Pock worth" in r["source_text"] and r["bounding_box"] for r in promo)
    unit = mrp.structured_value["unit_sale_prices"][0]
    assert unit["amount"] == 0.48
    assert unit["raw_unit"] == "9"
    assert unit["unit"] is None
    assert blocks == before


@pytest.mark.parametrize("stamp", ["29/01/2628/07/27", "29.01.2628.07.27LOT7",
                                  "29-01-202628-07-2027B7"])
def test_adjacent_dates_in_labeled_columns(stamp):
    boxes = headers()
    boxes[1]["bbox"] = [710, 1266, 935, 1310]
    result = extract(boxes + [block(stamp, [435, 1347, 890, 1420])])
    assert result["MANUFACTURING_DATE"].normalized_value == "2026-01-29"
    assert result["EXPIRY_DATE"].normalized_value == "2027-07-28"


def test_reversed_columns_follow_printed_labels_and_keep_packing_and_use_by():
    boxes = headers("USE BY", "PKD. DATE")
    boxes[1]["bbox"] = [710, 1266, 935, 1310]
    result = extract(boxes + [block("28/07/2729/01/26", [435, 1347, 890, 1420])])
    assert result["MANUFACTURING_DATE"].normalized_value == "2026-01-29"
    assert result["MANUFACTURING_DATE"].structured_value["label_meaning"] == "packing"
    assert result["EXPIRY_DATE"].normalized_value == "2027-07-28"
    assert result["EXPIRY_DATE"].structured_value["label_meaning"] == "use_by"


def test_separate_value_regions_and_best_before_keep_existing_association():
    result = extract([
        block("DATE OF MANUFACTURE", [30, 100, 270, 120]),
        block("29.01.26", [288, 100, 390, 120]),
        block("BEST BEFORE", [30, 198, 185, 218]),
        block("28/07/27", [198, 198, 300, 218]),
    ])
    assert result["MANUFACTURING_DATE"].normalized_value == "2026-01-29"
    assert result["EXPIRY_DATE"].normalized_value == "2027-07-28"
    assert result["EXPIRY_DATE"].structured_value["label_meaning"] == "best_before"


@pytest.mark.parametrize(("stamp", "confidence", "bbox"), [
    ("31/02/2628/07/27", 0.99, [435, 1347, 890, 1420]),
    ("29/0128/07/27", 0.99, [435, 1347, 890, 1420]),
    ("LOT20260126280727 DATE", 0.99, [435, 1347, 890, 1420]),
    ("LOT20260126 10:29 215.00", 0.99, [435, 1347, 890, 1420]),
    ("01/02/2603/04/27", 0.99, [435, 1347, 890, 1420]),
    ("29/01/2628/07/27", 0.65, [435, 1347, 890, 1420]),
    ("29/01/2628/07/27", 0.99, [570, 1347, 630, 1420]),
])
def test_adversarial_date_stamps_do_not_invent_associations(stamp, confidence, bbox):
    result = extract(headers() + [block(stamp, bbox, confidence, ocr_pass="dot_matrix_roi")])
    for field in ("MANUFACTURING_DATE", "EXPIRY_DATE"):
        assert result[field].normalized_value is None
        assert result[field].extraction_status in {"MISSING", "UNCERTAIN"}
        assert result[field].review_status == "NEEDS_REVIEW"


def test_joined_stamp_without_date_headings_is_not_assigned():
    result = extract([block("LOT29/01/2628/07/27L9", [435, 1347, 890, 1420])])
    assert all(result[f].normalized_value is None for f in ("MANUFACTURING_DATE", "EXPIRY_DATE"))


@pytest.mark.parametrize("pack_word", ["Pack", "Pock"])
def test_promo_and_unit_price_on_same_line_as_mrp(pack_word):
    p = extract([block(f"MRP Rs.215.00; {pack_word} worth Rs.55/-; Rs.0.48 per g",
                       [20, 80, 600, 112])])["MRP"]
    assert p.extraction_status == "FOUND"
    assert p.normalized_value == 215.0
    assert p.structured_value["promotional_prices"][0]["amount"] == 55.0
    assert p.structured_value["unit_sale_prices"][0]["unit"] == "g"


def test_separate_promo_label_and_currency_on_same_row():
    p = extract([
        block("Pack worth", [20, 75, 200, 100]),
        block("Rs.55/-", [210, 75, 280, 100]),
        block("MRP Rs.215.00", [20, 130, 220, 155]),
    ])["MRP"]
    assert p.extraction_status == "FOUND"
    assert p.normalized_value == 215.0
    assert p.structured_value["promotional_prices"][0]["amount"] == 55.0


def test_genuine_mrp_conflict_survives_promotion_classification():
    p = extract([
        block("MRP Rs.215.00", [20, 75, 220, 100]),
        block("MRP Rs.250.00", [20, 75, 220, 100], source="front"),
        block("Pack worth Rs.55/-", [20, 130, 240, 155]),
    ])["MRP"]
    assert p.extraction_status == "CONFLICTING"
    assert p.review_status == "NEEDS_REVIEW"
    assert p.structured_value["promotional_prices"][0]["amount"] == 55.0


def test_multiple_unqualified_amounts_in_one_block_require_review():
    p = extract([block("Rs.215.00   Rs.250.00", [20, 75, 300, 100])])["MRP"]
    assert p.extraction_status in {"UNCERTAIN", "CONFLICTING"}
    assert p.normalized_value is None
    assert p.review_status == "NEEDS_REVIEW"
    assert "215.00" in p.source_text and "250.00" in p.source_text


def test_joined_candidate_cannot_leak_through_standalone_date_parsing():
    result = extract([
        block("DATE OF MANUFACTURE 29/01/2026/07/27", [20, 80, 480, 110]),
        block("DATE OF EXPIRY", [20, 130, 240, 155]),
    ])
    for field in ("MANUFACTURING_DATE", "EXPIRY_DATE"):
        assert result[field].normalized_value is None
        assert result[field].review_status == "NEEDS_REVIEW"


def test_two_explicit_mrps_in_one_line_are_not_hidden_by_unit_price():
    p = extract([block("MRP Rs.215.00; MRP Rs.250.00, Rs.0.48/g", [20, 80, 600, 112])])["MRP"]
    assert p.extraction_status in {"CONFLICTING", "UNCERTAIN"}
    assert p.normalized_value is None
    assert p.review_status == "NEEDS_REVIEW"
    assert p.structured_value["unit_sale_prices"][0]["amount"] == 0.48


def test_promo_only_preserves_evidence_without_producing_mrp():
    p = extract([block("Free pack worth Rs.55/-", [20, 80, 400, 112])])["MRP"]
    assert p.extraction_status == "MISSING"
    assert p.normalized_value is None
    assert p.structured_value["promotional_prices"][0]["amount"] == 55.0


def test_equivalent_mrp_formats_do_not_create_a_conflict():
    p = extract([block("MRP Rs.215; MRP Rs.215.00", [20, 80, 600, 112])])["MRP"]
    assert p.extraction_status == "FOUND"
    assert p.normalized_value == 215.0
