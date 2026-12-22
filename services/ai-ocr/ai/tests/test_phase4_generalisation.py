"""Phase 4 generalization & reliability tests (synthetic invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w2_product_name_multiline_descriptor_vertical_and_structured_model():
    extractor = DeclarationExtractor()

    # 1. Multi-line front title with lowercase descriptor + domain/claim/address rejection
    b_front = [
        {"text": "www.aurela.example", "confidence": 0.99, "bbox": [40, 20, 280, 44], "source_image_id": "front"},
        {"text": "DERMATOLOGIST TESTED", "confidence": 0.99, "bbox": [80, 60, 380, 86], "source_image_id": "front"},
        {"text": "Aurela", "confidence": 0.99, "bbox": [110, 120, 350, 195], "source_image_id": "front"},
        {"text": "mild daily", "confidence": 0.99, "bbox": [115, 200, 345, 240], "source_image_id": "front"},
        {"text": "cleanser", "confidence": 0.99, "bbox": [120, 245, 340, 290], "source_image_id": "front"},
        {"text": "Plot 14, Industrial Area, Mumbai-400099", "confidence": 0.98, "bbox": [40, 380, 480, 405], "source_image_id": "back"},
    ]
    d_front = {d.field_name: d for d in extractor.extract(b_front)}
    assert d_front["PRODUCT_NAME"].extraction_status == "FOUND"
    pn_front = str(d_front["PRODUCT_NAME"].normalized_value or "").lower()
    assert "aurela" in pn_front and "cleanser" in pn_front
    assert "dermatologist" not in pn_front and "industrial" not in pn_front

    # 2. Vertical hero title chaining on side/front panel
    b_vert = [
        {"text": "Zentro", "confidence": 0.99, "bbox": [60, 80, 130, 340], "source_image_id": "front"},
        {"text": "Botanical", "confidence": 0.98, "bbox": [138, 85, 195, 345], "source_image_id": "front"},
        {"text": "Shampoo", "confidence": 0.98, "bbox": [202, 90, 260, 350], "source_image_id": "front"},
        {"text": "Net Vol. 200 ml", "confidence": 0.98, "bbox": [400, 420, 560, 444], "source_image_id": "back"},
    ]
    d_vert = {d.field_name: d for d in extractor.extract(b_vert)}
    assert d_vert["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "zentro" in str(d_vert["PRODUCT_NAME"].normalized_value or "").lower()

    # 3. Structured Brand Name + Product Name / Model table assembly
    b_struct = [
        {"text": "Brand Name: Kovix", "confidence": 0.99, "bbox": [40, 40, 240, 68], "source_image_id": "back"},
        {"text": "Product Name/ Model: Steam Iron/ KX-1520/20", "confidence": 0.98, "bbox": [40, 80, 480, 108], "source_image_id": "back"},
        {"text": "MRP: 2499.00", "confidence": 0.99, "bbox": [40, 120, 220, 148], "source_image_id": "back"},
    ]
    d_struct = {d.field_name: d for d in extractor.extract(b_struct)}
    assert d_struct["PRODUCT_NAME"].extraction_status == "FOUND"
    pn_s = str(d_struct["PRODUCT_NAME"].normalized_value or "")
    assert "Kovix" in pn_s and "Steam Iron" in pn_s and "KX-1520" in pn_s


def test_w5_net_quantity_vertical_pairing_flow_rates_and_serving_pack():
    extractor = DeclarationExtractor()

    # 1. Rotated vertical Net Quantity + 1 Unit, rejecting flow rate 20g/min and water tank 250 ml
    b_rot = [
        {"text": "Net Quantity", "confidence": 0.98, "bbox": [959, 537, 999, 735]},
        {"text": "1 Unit", "confidence": 0.98, "bbox": [969, 974, 1010, 1078]},
        {"text": "Continuous steam output 20g/min", "confidence": 0.98, "bbox": [200, 200, 560, 232]},
        {"text": "Water Tank Capacity 250 ml", "confidence": 0.98, "bbox": [200, 250, 520, 282]},
    ]
    d_rot = {d.field_name: d for d in extractor.extract(b_rot)}
    assert d_rot["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_rot["NET_QUANTITY"].normalized_value == 1.0

    # 2. Bilingual unit 50 ml/mn extracted cleanly
    b_bi = [
        {"text": "Solara Cream", "confidence": 0.99, "bbox": [40, 40, 240, 76]},
        {"text": "50 ml/mn", "confidence": 0.96, "bbox": [80, 320, 220, 368]},
    ]
    d_bi = {d.field_name: d for d in extractor.extract(b_bi)}
    assert d_bi["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_bi["NET_QUANTITY"].normalized_value == 50.0
    assert d_bi["NET_QUANTITY"].normalized_unit == "ml"

    # 3. Serving size on same horizontal band as pack weight 56.5g must extract 56.5g
    b_pack = [
        {"text": "Serving Size: 18g (Approx. 4 Biscuits)", "confidence": 0.98, "bbox": [40, 120, 420, 160]},
        {"text": "56.5g", "confidence": 0.99, "bbox": [460, 118, 620, 198]},
        {"text": "Per serve 100g: Protein 7g", "confidence": 0.97, "bbox": [40, 220, 360, 250]},
    ]
    d_pack = {d.field_name: d for d in extractor.extract(b_pack)}
    assert d_pack["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_pack["NET_QUANTITY"].normalized_value == 56.5
    assert d_pack["NET_QUANTITY"].normalized_unit == "g"

    # 4. Vertical hero quantity (300g |100) beats large '3g' immediately above 'PER SERVING*'
    b_hero = [
        {"text": "Zentro Detergent", "confidence": 0.99, "bbox": [120, 80, 420, 120]},
        {"text": "3g", "confidence": 0.99, "bbox": [520, 280, 620, 360]},
        {"text": "PER SERVING*", "confidence": 0.99, "bbox": [500, 376, 660, 406]},
        {"text": "300g |100", "confidence": 0.99, "bbox": [60, 420, 155, 680]},
    ]
    d_hero = {d.field_name: d for d in extractor.extract(b_hero)}
    assert d_hero["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_hero["NET_QUANTITY"].normalized_value == 300.0
    assert d_hero["NET_QUANTITY"].normalized_unit == "g"


def test_w6_entities_dates_and_mrp_generalisation():
    extractor = DeclarationExtractor()

    # 1. Cross-row MRP across bare currency token + Multi-role vertical manufacturer
    b_cross = [
        {"text": "MRP (Inclusive of all taxes)", "confidence": 0.99, "bbox": [100, 200, 360, 240]},
        {"text": "2:", "confidence": 0.81, "bbox": [100, 265, 130, 298]},
        {"text": "486.00 (Rs. 4.86/ml)", "confidence": 0.99, "bbox": [420, 260, 760, 315]},
        {"text": "Manufactured By and Contact Customer Service Executive at", "confidence": 0.99, "bbox": [680, 400, 730, 920]},
        {"text": "VERTIX HOME APPLIANCES LTD.", "confidence": 0.99, "bbox": [620, 405, 672, 860]},
        {"text": "Marketed & Distributed By: Veltrix Digital Pvt. Ltd., New Delhi-110075", "confidence": 0.99, "bbox": [80, 420, 600, 450]},
    ]
    d_cross = {d.field_name: d for d in extractor.extract(b_cross)}
    assert d_cross["MRP"].extraction_status == "FOUND"
    assert d_cross["MRP"].normalized_value == 486.0
    assert d_cross["MANUFACTURER"].extraction_status == "FOUND"
    assert "Vertix Home Appliances" in str(d_cross["MANUFACTURER"].normalized_value or "")
    assert d_cross["IMPORTER"].extraction_status == "MISSING"

    # 2. Coded unit (M) without pointer and Copyright/Trademark blocked from unlabeled fallback
    b_fb_guard = [
        {"text": "(M) Aurela Formulations Ltd., Plot No. 13, Sector 4", "confidence": 0.98, "bbox": [40, 80, 560, 108]},
        {"text": "Trademark © Kovix Labs (Pty) Ltd 2024, SE-343 81 Almhult", "confidence": 0.98, "bbox": [40, 130, 580, 158]},
        {"text": "Email: care@kovix.example", "confidence": 0.98, "bbox": [40, 170, 320, 198]},
    ]
    d_guard = {d.field_name: d for d in extractor.extract(b_fb_guard)}
    assert d_guard["MANUFACTURER"].extraction_status == "MISSING"

    # 3. Single unverified READ CHARACTER(S) unit emits UNCERTAIN + NEEDS_REVIEW
    b_unver = [
        {"text": "MFG. BY READ CHARACTER(S)", "confidence": 0.99, "bbox": [40, 40, 380, 68]},
        {"text": "FOLLOWING ©: K) SOLARA LTD.", "confidence": 0.98, "bbox": [40, 76, 420, 104]},
    ]
    d_unver = {d.field_name: d for d in extractor.extract(b_unver)}
    assert d_unver["MANUFACTURER"].extraction_status == "UNCERTAIN"
    assert d_unver["MANUFACTURER"].review_status == "NEEDS_REVIEW"

    # 4. Coding area dates: EXP + P <date> and symbol pointer Mfd.()/Expiry date (#) + Y03/24.#02/26
    b_dates_p = [
        {"text": "A007K0 EXP 12/26 P 07/24", "confidence": 0.99, "bbox": [40, 80, 380, 112]},
    ]
    d_dp = {d.field_name: d for d in extractor.extract(b_dates_p)}
    assert d_dp["EXPIRY_DATE"].normalized_value == "2026-12"
    assert d_dp["MANUFACTURING_DATE"].normalized_value == "2024-07"

    b_sym = [
        {"text": "Mfd.()", "confidence": 0.92, "bbox": [40, 40, 130, 66], "source_image_id": "front"},
        {"text": "Expiry date (#)", "confidence": 0.97, "bbox": [40, 72, 220, 98], "source_image_id": "front"},
        {"text": "Y03/24.#02/26", "confidence": 0.94, "bbox": [100, 100, 320, 136], "source_image_id": "back"},
    ]
    d_sym = {d.field_name: d for d in extractor.extract(b_sym)}
    assert d_sym["MANUFACTURING_DATE"].normalized_value == "2024-03"
    assert d_sym["EXPIRY_DATE"].normalized_value == "2026-02"

    # 5. Relative shelf-life OCR typos: Expry + 24 Monthu From MFD. and EXPIRY 24 MON
    b_rel1 = [
        {"text": "Expry", "confidence": 0.98, "bbox": [40, 40, 120, 68]},
        {"text": "24 Monthu From MFD.", "confidence": 0.98, "bbox": [130, 40, 380, 68]},
    ]
    d_rel1 = {d.field_name: d for d in extractor.extract(b_rel1)}
    assert d_rel1["EXPIRY_DATE"].extraction_status == "FOUND"
    assert d_rel1["EXPIRY_DATE"].normalized_value == "24 months"

    b_rel2 = [
        {"text": "EXPIRY 24 MON", "confidence": 0.97, "bbox": [40, 40, 260, 68]},
    ]
    d_rel2 = {d.field_name: d for d in extractor.extract(b_rel2)}
    assert d_rel2["EXPIRY_DATE"].extraction_status == "FOUND"
    assert d_rel2["EXPIRY_DATE"].normalized_value == "24 months"
