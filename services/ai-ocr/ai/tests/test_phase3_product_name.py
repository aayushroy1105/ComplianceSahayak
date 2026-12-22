"""Phase 3 W2 regression & generalization tests for PRODUCT_NAME (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w2_statutory_content_and_common_generic_name_outrank_noise():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "BULB", "confidence": 0.99, "bbox": [120, 40, 320, 140], "source_image_id": "img-1"},
        {"text": "SPECIAL OFFER 20% EXTRA", "confidence": 0.99, "bbox": [100, 160, 380, 196], "source_image_id": "img-1"},
        {"text": "CONTENT : Kovix LED BULB B22", "confidence": 0.98, "bbox": [60, 260, 420, 286], "source_image_id": "img-2"},
        {"text": "Net Quantity: 1 Unit", "confidence": 0.97, "bbox": [60, 300, 240, 324], "source_image_id": "img-2"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert decls["PRODUCT_NAME"].normalized_value == "Kovix LED BULB B22"
    assert decls["NET_QUANTITY"].normalized_value == 1.0


def test_w2_contents_with_quantity_stays_net_quantity_not_product_name():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Net Contents: 250 ml", "confidence": 0.98, "bbox": [40, 40, 260, 66]},
        {"text": "Contents: 100 g", "confidence": 0.98, "bbox": [40, 80, 220, 106]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["PRODUCT_NAME"].extraction_status == "MISSING"
    assert decls["NET_QUANTITY"].extraction_status == "FOUND"


def test_w2_multiline_hero_stack_with_intermediate_claim_and_secondary_noun():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Zentro", "confidence": 0.99, "bbox": [140, 80, 360, 150], "source_image_id": "front"},
        {"text": "USED BY PROFESSIONALS", "confidence": 0.98, "bbox": [110, 162, 390, 188], "source_image_id": "front"},
        {"text": "Silk", "confidence": 0.99, "bbox": [160, 200, 340, 250], "source_image_id": "front"},
        {"text": "REPAIR", "confidence": 0.99, "bbox": [150, 254, 350, 304], "source_image_id": "front"},
        {"text": "5% GLYCOLIC ACID", "confidence": 0.98, "bbox": [120, 330, 360, 360], "source_image_id": "front"},
        {"text": "SHAMPOO", "confidence": 0.99, "bbox": [140, 110, 280, 140], "source_image_id": "back"},
        {"text": "Ingredients: Aqua, Glycerin, Laureth Sulfate", "confidence": 0.98, "bbox": [40, 200, 420, 224], "source_image_id": "back"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    pn = str(decls["PRODUCT_NAME"].normalized_value)
    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "Zentro" in pn and "Silk" in pn and "REPAIR" in pn and "Shampoo" in pn.title()
    assert "GLYCOLIC" not in pn.upper() and "USED BY" not in pn.upper()


def test_w2_vertical_hero_pairs_adjacent_subtitle_and_strips_leaked_quantity():
    extractor = DeclarationExtractor()
    vert_blocks = [
        {"text": "Aurela", "confidence": 0.99, "bbox": [670, 560, 770, 1040], "source_image_id": "front"},
        {"text": "Deep Clean Facewash", "confidence": 0.99, "bbox": [775, 600, 820, 1000], "source_image_id": "front"},
        {"text": "Aurela", "confidence": 0.85, "bbox": [620, 320, 880, 375], "source_image_id": "front"},
    ]
    decls_v = {d.field_name: d for d in extractor.extract(vert_blocks)}
    assert decls_v["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "Aurela" in str(decls_v["PRODUCT_NAME"].normalized_value)
    assert "Facewash" in str(decls_v["PRODUCT_NAME"].normalized_value)

    qty_leak_blocks = [
        {"text": "Veltrix", "confidence": 1.0, "bbox": [40, 80, 340, 220], "source_image_id": "img-q"},
        {"text": "CLASSIC", "confidence": 1.0, "bbox": [345, 86, 620, 175], "source_image_id": "img-q"},
        {"text": "330mle", "confidence": 1.0, "bbox": [480, 270, 720, 360], "source_image_id": "img-q"},
    ]
    decls_q = {d.field_name: d for d in extractor.extract(qty_leak_blocks)}
    assert decls_q["PRODUCT_NAME"].normalized_value == "Veltrix CLASSIC"


def test_w2_vetoes_nutrition_warnings_ingredients_and_marketer():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Valeurs énergétiques Kal 97 Jss", "confidence": 0.97, "bbox": [80, 180, 440, 240]},
        {"text": "Convient uniquement aux adultes.", "confidence": 0.98, "bbox": [80, 260, 420, 286]},
        {"text": "POWDER (ONION, GARLIC, PEPPER)", "confidence": 0.98, "bbox": [80, 300, 400, 326]},
        {"text": "Marketed By Solara Consumer Ltd.", "confidence": 0.98, "bbox": [80, 340, 420, 366]},
        {"text": "fromage doux frais", "confidence": 0.96, "bbox": [80, 410, 320, 446]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert decls["PRODUCT_NAME"].normalized_value == "fromage doux frais"
