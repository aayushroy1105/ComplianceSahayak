"""Phase 3 W5 regression & generalization tests for NET_QUANTITY (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w5_rejects_multilingual_nutrition_serving_and_dimensions_as_false_positives():
    extractor = DeclarationExtractor()
    # Nutrition & serving noise must abstain
    nutr_blocks = [
        {"text": "Information nutritionnelle", "confidence": 0.99, "bbox": [40, 40, 280, 64]},
        {"text": "Pour 100g : Protéines 14 g", "confidence": 0.98, "bbox": [40, 72, 290, 96]},
        {"text": "Lipides 3g", "confidence": 0.98, "bbox": [40, 102, 160, 126]},
        {"text": "SERVE SIZE: 20 g PER SER", "confidence": 0.97, "bbox": [40, 134, 280, 158]},
        {"text": "It a serve is 70 g", "confidence": 0.96, "bbox": [40, 166, 230, 190]},
    ]
    d_nutr = {d.field_name: d for d in extractor.extract(nutr_blocks)}
    assert d_nutr["NET_QUANTITY"].extraction_status == "MISSING"

    # Paper/notebook dimensions must abstain while keeping explicit Net Quantity: 5 m
    dim_blocks = [
        {"text": "Zentro Notebook", "confidence": 0.99, "bbox": [40, 20, 220, 48]},
        {"text": "Size : 29.7 x 21 cm", "confidence": 0.98, "bbox": [40, 60, 260, 86]},
        {"text": "29.7 x 21 cm", "confidence": 0.98, "bbox": [40, 94, 210, 118]},
    ]
    d_dim = {d.field_name: d for d in extractor.extract(dim_blocks)}
    assert d_dim["NET_QUANTITY"].extraction_status == "MISSING"

    len_blocks = [
        {"text": "Net Quantity: 5 m", "confidence": 0.98, "bbox": [40, 40, 220, 66]},
    ]
    d_len = {d.field_name: d for d in extractor.extract(len_blocks)}
    assert d_len["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_len["NET_QUANTITY"].normalized_value == 5.0
    assert d_len["NET_QUANTITY"].normalized_unit == "m"


def test_w5_rejects_promo_bonus_over_base_quantity_and_groups_count_badge():
    extractor = DeclarationExtractor()
    # Base + free bonus across views must choose 110g base, never 45g FREE bonus
    promo_blocks = [
        {"text": "45 g FREE", "confidence": 0.99, "bbox": [180, 40, 340, 180], "source_image_id": "front"},
        {"text": "110g+45gFree", "confidence": 0.94, "bbox": [40, 120, 220, 148], "source_image_id": "back"},
    ]
    d_promo = {d.field_name: d for d in extractor.extract(promo_blocks)}
    assert d_promo["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_promo["NET_QUANTITY"].normalized_value == 110.0
    assert d_promo["NET_QUANTITY"].normalized_unit == "g"

    # Multi-block count badge ['16', 'LED', 'LIGHTS'] groups cleanly
    badge_blocks = [
        {"text": "Solara", "confidence": 0.99, "bbox": [40, 20, 160, 52]},
        {"text": "16", "confidence": 0.99, "bbox": [240, 80, 310, 130]},
        {"text": "LED", "confidence": 0.98, "bbox": [240, 136, 310, 164]},
        {"text": "LIGHTS", "confidence": 0.98, "bbox": [230, 168, 325, 196]},
    ]
    d_badge = {d.field_name: d for d in extractor.extract(badge_blocks)}
    assert d_badge["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_badge["NET_QUANTITY"].normalized_value == 16.0
    assert d_badge["NET_QUANTITY"].normalized_unit == "lights"

    # Clean front-panel unlabeled volume on separate image without nutrition must still extract
    front_clean = [
        {"text": "Aurela Cleanser", "confidence": 0.99, "bbox": [40, 40, 240, 74], "source_image_id": "front"},
        {"text": "150cl", "confidence": 0.98, "bbox": [100, 300, 180, 336], "source_image_id": "front"},
        {"text": "Nutrition Facts per 100ml: Energy 10kcal", "confidence": 0.98, "bbox": [40, 40, 320, 64], "source_image_id": "back"},
    ]
    d_front = {d.field_name: d for d in extractor.extract(front_clean)}
    assert d_front["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_front["NET_QUANTITY"].normalized_value == 150.0
    assert d_front["NET_QUANTITY"].normalized_unit == "cl"
