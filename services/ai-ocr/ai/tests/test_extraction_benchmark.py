"""Multi-category general extraction benchmark & architectural invariant tests.

Covers real captured OCR failure traces, 6 held-out product categories
(Food, Electronics, Pharmaceuticals, Cosmetics, Garments, Household),
and adversarial provenance/noise/conflict/abstention cases.
"""

from services.classification.product_classifier import ProductClassifier
from services.extraction.document import build_structured_document
from services.extraction.extractor import DeclarationExtractor


def _by_field(declarations):
    return {d.field_name: d for d in declarations}


def test_xiaomi_back_and_front_architectural_trace():
    """Verify general extraction fixes all confirmed failure modes across back+front views."""
    back_blocks = [
        {"text": "Private Limited", "confidence": 0.90, "bbox": [310, 267, 396, 279], "source_image_id": "img-back"},
        {"text": "BO-19-000-06-AAACX1645B-22", "confidence": 0.97, "bbox": [311, 281, 476, 294], "source_image_id": "img-back"},
        {"text": "60 Microns", "confidence": 0.95, "bbox": [311, 297, 375, 309], "source_image_id": "img-back"},
        {"text": "Buyback Price: 0.01 paise", "confidence": 0.96, "bbox": [311, 311, 444, 323], "source_image_id": "img-back"},
        {"text": "xiaomi Type-C Earphones 1", "confidence": 0.95, "bbox": [128, 304, 623, 343], "source_image_id": "img-back"},
        {"text": "Product Name: Earphones", "confidence": 0.99, "bbox": [127, 366, 319, 385], "source_image_id": "img-back"},
        {"text": "Product Model: M2413E1", "confidence": 0.99, "bbox": [498, 365, 676, 383], "source_image_id": "img-back"},
        {"text": "Net Quantity: 1 Unit", "confidence": 0.99, "bbox": [127, 386, 307, 403], "source_image_id": "img-back"},
        {"text": "Colour: White", "confidence": 0.99, "bbox": [580, 384, 678, 401], "source_image_id": "img-back"},
        {"text": "1 Unit Contains: Earphones 1 Unit , Eartips 3 Pairs (S/M/L,", "confidence": 0.97, "bbox": [128, 405, 678, 421], "source_image_id": "img-back"},
        {"text": "M installed) , User Manual 1 Unit", "confidence": 0.97, "bbox": [127, 423, 428, 439], "source_image_id": "img-back"},
        {"text": "MRP Rs. 999 (inclusive of all taxes)", "confidence": 0.99, "bbox": [127, 441, 378, 458], "source_image_id": "img-back"},
        {"text": "Manufacturer: Xiaomi Communications Co., Ltd. #019, 9th Floor, Building", "confidence": 0.98, "bbox": [127, 457, 659, 476], "source_image_id": "img-back"},
        {"text": "6, 33 Xi'erqi Middle Road, Haidian District, Beijing, China, 100085.", "confidence": 0.99, "bbox": [127, 475, 597, 495], "source_image_id": "img-back"},
        {"text": "Imported by: Xiaomi Technology India Private Limited., Orchid (Block E),", "confidence": 0.99, "bbox": [127, 495, 655, 513], "source_image_id": "img-back"},
        {"text": "Embassy Tech Village, Devarabeesanahalli, Marathahalli-Sarjapur Outer Ring", "confidence": 0.98, "bbox": [127, 514, 675, 531], "source_image_id": "img-back"},
        {"text": "Road, Bangalore - 560103, Karnataka, India.", "confidence": 0.99, "bbox": [126, 532, 439, 550], "source_image_id": "img-back"},
        {"text": "For Consumer Complaints Contact:", "confidence": 0.99, "bbox": [126, 551, 391, 567], "source_image_id": "img-back"},
        {"text": "Manager, Customer Care,", "confidence": 0.99, "bbox": [125, 570, 311, 588], "source_image_id": "img-back"},
        # Interleaved right-side barcode digit at same y must NOT split Consumer Care section
        {"text": "9", "confidence": 0.90, "bbox": [468, 582, 482, 595], "source_image_id": "img-back"},
        {"text": "Xiaomi Technology India Pvt.Ltd., Ground", "confidence": 0.99, "bbox": [125, 588, 425, 606], "source_image_id": "img-back"},
        {"text": "Floor, AKR Infinity, Sy. No.113, Krishna", "confidence": 0.99, "bbox": [126, 608, 398, 626], "source_image_id": "img-back"},
        {"text": "Reddy Industrial Area, 7th Mile, Hosur", "confidence": 0.98, "bbox": [126, 626, 398, 644], "source_image_id": "img-back"},
        {"text": "Road, Bangalore-560068, Karnataka,", "confidence": 0.99, "bbox": [125, 644, 397, 662], "source_image_id": "img-back"},
        {"text": "India.", "confidence": 0.99, "bbox": [124, 663, 163, 680], "source_image_id": "img-back"},
        {"text": "Phone No. 1800 103 6286,", "confidence": 0.99, "bbox": [124, 682, 320, 699], "source_image_id": "img-back"},
        {"text": "Email: service.in@xiaomi.com", "confidence": 0.99, "bbox": [124, 701, 338, 718], "source_image_id": "img-back"},
        {"text": "Month & Year of Manufacture: Jul. 2026", "confidence": 0.99, "bbox": [123, 719, 415, 738], "source_image_id": "img-back"},
        {"text": "For further information,", "confidence": 0.99, "bbox": [124, 738, 304, 756], "source_image_id": "img-back"},
        {"text": "please go to www.mi.com", "confidence": 0.99, "bbox": [124, 757, 323, 775], "source_image_id": "img-back"},
        {"text": "Country of Origin. Made in China", "confidence": 0.99, "bbox": [123, 795, 377, 813], "source_image_id": "img-back"},
        # Noisy strip / vertical fragments
        {"text": "S63", "confidence": 0.72, "bbox": [430, 560, 460, 580], "source_image_id": "img-back"},
        {"text": "Mager", "confidence": 0.65, "bbox": [126, 570, 210, 587], "source_image_id": "img-back"},
        {"text": "Xiaomi Type-C Earphones 1", "confidence": 0.96, "bbox": [650, 565, 670, 740], "source_image_id": "img-back"},
    ]
    front_blocks = [
        {"text": "xiaomi", "confidence": 0.966, "bbox": [132, 293, 253, 324], "source_image_id": "img-front"},
        {"text": "MI", "confidence": 0.978, "bbox": [506, 291, 569, 339], "source_image_id": "img-front"},
        {"text": "Type-C Earphones 1", "confidence": 0.999, "bbox": [134, 323, 360, 364], "source_image_id": "img-front"},
        {"text": "E", "confidence": 0.265, "bbox": [537, 281, 581, 360], "source_image_id": "img-front"},
        # Higher detector confidence clipped sliver overlapping 'xiaomi' must still be deduplicated
        {"text": "eix", "confidence": 0.994, "bbox": [132, 294, 192, 330], "source_image_id": "img-front"},
        {"text": "Type", "confidence": 0.961, "bbox": [131, 331, 192, 368], "source_image_id": "img-front"},
    ]

    extractor = DeclarationExtractor()
    for subset_blocks in (back_blocks, back_blocks + front_blocks):
        decls = _by_field(extractor.extract(subset_blocks))
        assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
        assert decls["PRODUCT_NAME"].normalized_value == "Xiaomi Type-C Earphones 1"
        assert decls["NET_QUANTITY"].extraction_status == "FOUND"
        assert decls["NET_QUANTITY"].normalized_value == 1.0
        assert decls["NET_QUANTITY"].normalized_unit == "unit"
        assert decls["MRP"].extraction_status == "FOUND"
        assert decls["MRP"].normalized_value == 999.0
        assert decls["MANUFACTURER"].extraction_status == "FOUND"
        assert decls["MANUFACTURER"].normalized_value == "Xiaomi Communications Co., Ltd."
        assert decls["IMPORTER"].extraction_status == "FOUND"
        assert decls["IMPORTER"].normalized_value == "Xiaomi Technology India Private Limited"
        assert decls["MANUFACTURING_DATE"].extraction_status == "FOUND"
        assert decls["MANUFACTURING_DATE"].normalized_value == "2026-07"
        assert decls["COUNTRY_OF_ORIGIN"].extraction_status == "FOUND"
        assert decls["COUNTRY_OF_ORIGIN"].normalized_value == "China"
        assert decls["CONSUMER_CARE"].extraction_status == "FOUND"
        care = str(decls["CONSUMER_CARE"].normalized_value)
        assert "1800 103 6286" in care
        assert "service.in@xiaomi.com" in care
        assert "2026" not in care
        assert "Made in China" not in care

    # Front image alone should also assemble "Xiaomi Type-C Earphones 1" instead of noise
    front_decls = _by_field(extractor.extract(front_blocks))
    assert front_decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert front_decls["PRODUCT_NAME"].normalized_value == "Xiaomi Type-C Earphones 1"
    assert front_decls["PRODUCT_NAME"].source_image_id == "img-front"


def test_1310003997_phone_not_parsed_as_date_regression():
    """Verify referential date prose + nearby phone number never yields bogus '2400-20'."""
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Manufactured by:", "confidence": 0.95, "bbox": [50, 50, 200, 70], "source_image_id": "img-snack"},
        {"text": "Zenith Snacks Pvt. Ltd.", "confidence": 0.96, "bbox": [50, 75, 290, 95], "source_image_id": "img-snack"},
        {"text": "Batch No. and Manufacturing Date) to :", "confidence": 0.94, "bbox": [50, 120, 320, 142], "source_image_id": "img-snack"},
        {"text": "OR CALL US AT: 0120-2400286", "confidence": 0.98, "bbox": [50, 148, 280, 170], "source_image_id": "img-snack"},
    ]
    decls = _by_field(extractor.extract(blocks))
    assert decls["MANUFACTURER"].normalized_value == "Zenith Snacks Pvt. Ltd."
    assert decls["MANUFACTURING_DATE"].extraction_status in {"MISSING", "UNCERTAIN"}
    assert decls["MANUFACTURING_DATE"].normalized_value != "2400-20"


# Held-out validation benchmark across 6 distinct categories
_HELD_OUT_PACKAGES = [
    (
        "FOOD",
        [
            {"text": "Sunrise Oat Digestive Biscuits", "confidence": 0.97, "bbox": [40, 20, 420, 62]},
            {"text": "Nutritional Information", "confidence": 0.96, "bbox": [40, 90, 240, 110]},
            {"text": "Per 100 g: Energy 450 kcal, Protein 8 g", "confidence": 0.95, "bbox": [40, 115, 360, 135]},
            {"text": "Net Weight: 200 g", "confidence": 0.98, "bbox": [40, 160, 220, 182]},
            {"text": "M.R.P. ₹ 45.00 (Incl. of all taxes)", "confidence": 0.98, "bbox": [40, 190, 340, 212]},
            {"text": "PKD: 12/04/2026", "confidence": 0.97, "bbox": [40, 220, 200, 242]},
            {"text": "Best before 6 months", "confidence": 0.96, "bbox": [40, 250, 230, 272]},
            {"text": "Manufactured by: Sunrise Biscuits Pvt. Ltd., Plot 9, Jaipur", "confidence": 0.97, "bbox": [40, 280, 520, 302]},
            {"text": "Country of Origin: India", "confidence": 0.98, "bbox": [40, 310, 260, 332]},
        ],
        {
            "PRODUCT_NAME": "Sunrise Oat Digestive Biscuits",
            "NET_QUANTITY": (200.0, "g"),
            "MRP": (45.0, "INR"),
            "MANUFACTURING_DATE": "2026-04-12",
            "EXPIRY_DATE": "6 months",
            "MANUFACTURER": "Sunrise Biscuits Pvt. Ltd.",
            "COUNTRY_OF_ORIGIN": "India",
        },
    ),
    (
        "ELECTRONICS",
        [
            {"text": "Product Name: Wireless Optical Mouse", "confidence": 0.98, "bbox": [40, 20, 360, 42]},
            {"text": "Net Quantity: 1 N", "confidence": 0.98, "bbox": [40, 50, 220, 70]},
            {"text": "1 Unit Contains: Mouse 1 Unit, Receiver 1 Unit, Battery 1 Pc", "confidence": 0.95, "bbox": [40, 76, 520, 96]},
            {"text": "M.R.P. Rs. 1,499/-", "confidence": 0.98, "bbox": [40, 102, 240, 124]},
            {"text": "S63", "confidence": 0.70, "bbox": [480, 102, 520, 124]},
            {"text": "Buyback Price: 0.01 paise", "confidence": 0.95, "bbox": [40, 130, 260, 150]},
            {"text": "Imported by: Apex Tech India Pvt. Ltd., Bengaluru, Karnataka, India.", "confidence": 0.97, "bbox": [40, 160, 580, 182]},
            {"text": "Month & Year of Manufacture: Mar. 2026", "confidence": 0.98, "bbox": [40, 190, 380, 212]},
            {"text": "Made in Vietnam", "confidence": 0.98, "bbox": [40, 220, 220, 242]},
        ],
        {
            "PRODUCT_NAME": "Wireless Optical Mouse",
            "NET_QUANTITY": (1.0, "nos"),
            "MRP": (1499.0, "INR"),
            "IMPORTER": "Apex Tech India Pvt. Ltd.",
            "MANUFACTURING_DATE": "2026-03",
            "COUNTRY_OF_ORIGIN": "Vietnam",
        },
    ),
    (
        "PHARMACEUTICALS",
        [
            {"text": "Paracetamol 500 mg Tablets IP", "confidence": 0.98, "bbox": [40, 20, 380, 52]},
            {"text": "Each tablet contains: Paracetamol IP 500 mg", "confidence": 0.97, "bbox": [40, 65, 420, 85]},
            {"text": "Mfg. Lic. No.: 25/12/2018", "confidence": 0.96, "bbox": [40, 92, 260, 112]},
            {"text": "Net Qty: 10 Tablets", "confidence": 0.98, "bbox": [40, 120, 240, 142]},
            {"text": "Mfg. Date: Jan 2026", "confidence": 0.98, "bbox": [40, 150, 240, 172]},
            {"text": "Exp. Date: Dec 2028", "confidence": 0.98, "bbox": [40, 180, 240, 202]},
            {"text": "MRP Rs. 32.50", "confidence": 0.98, "bbox": [40, 210, 200, 232]},
            {"text": "Manufactured by: MediCure Formulations Ltd., Baddi", "confidence": 0.97, "bbox": [40, 240, 480, 262]},
        ],
        {
            "PRODUCT_NAME": "Paracetamol 500 mg Tablets IP",
            "NET_QUANTITY": (10.0, "tablets"),
            "MRP": (32.5, "INR"),
            "MANUFACTURING_DATE": "2026-01",
            "EXPIRY_DATE": "2028-12",
            "MANUFACTURER": "MediCure Formulations Ltd.",
        },
    ),
    (
        "COSMETICS",
        [
            {"text": "Botanica Herbal Glow Face Wash", "confidence": 0.98, "bbox": [40, 20, 420, 60]},
            {"text": "Net Vol.: 150 ml", "confidence": 0.98, "bbox": [40, 80, 220, 102]},
            {"text": "M.R.P.: ₹ 299", "confidence": 0.98, "bbox": [40, 110, 210, 132]},
            {"text": "Manufactured & Marketed by: Botanica Labs Co., Ltd., Survey No. 45, Pune", "confidence": 0.97, "bbox": [40, 140, 620, 162]},
            {"text": "Customer Care: 1800-222-3333", "confidence": 0.97, "bbox": [40, 170, 320, 192]},
            {"text": "Use Before: 11/2027", "confidence": 0.98, "bbox": [40, 200, 240, 222]},
            {"text": "Product of France", "confidence": 0.98, "bbox": [40, 230, 230, 252]},
        ],
        {
            "PRODUCT_NAME": "Botanica Herbal Glow Face Wash",
            "NET_QUANTITY": (150.0, "ml"),
            "MRP": (299.0, "INR"),
            "MANUFACTURER": "Botanica Labs Co., Ltd.",
            "CONSUMER_CARE": "1800-222-3333",
            "EXPIRY_DATE": "2027-11",
            "COUNTRY_OF_ORIGIN": "France",
        },
    ),
    (
        "GARMENTS",
        [
            {"text": "Cotton Crew Neck T-Shirt", "confidence": 0.97, "bbox": [40, 20, 360, 56]},
            {"text": "Net Quantity: 2 Pcs", "confidence": 0.98, "bbox": [40, 80, 240, 102]},
            {"text": "MRP Rs. 799 (Incl. of all taxes)", "confidence": 0.98, "bbox": [40, 110, 340, 132]},
            {"text": "Packed by: LoomCraft Apparels LLP, Tiruppur", "confidence": 0.97, "bbox": [40, 140, 440, 162]},
            {"text": "Country of Origin: India", "confidence": 0.98, "bbox": [40, 170, 260, 192]},
        ],
        {
            "PRODUCT_NAME": "Cotton Crew Neck T-Shirt",
            "NET_QUANTITY": (2.0, "pcs"),
            "MRP": (799.0, "INR"),
            "COUNTRY_OF_ORIGIN": "India",
        },
    ),
    (
        "HOUSEHOLD",
        [
            {"text": "Lemon Dishwash Gel", "confidence": 0.97, "bbox": [40, 20, 300, 56]},
            {"text": "Net Quantity: 2 x 500 ml", "confidence": 0.98, "bbox": [40, 80, 280, 102]},
            {"text": "MRP ₹ 215.00", "confidence": 0.98, "bbox": [40, 110, 210, 132]},
            {"text": "Date of Manufacture: 05/2026", "confidence": 0.98, "bbox": [40, 140, 320, 162]},
            {"text": "Use Before: 05/2028", "confidence": 0.98, "bbox": [40, 170, 240, 192]},
            {"text": "Manufactured by: CleanHome Industries Pvt. Ltd.", "confidence": 0.97, "bbox": [40, 200, 460, 222]},
        ],
        {
            "PRODUCT_NAME": "Lemon Dishwash Gel",
            "NET_QUANTITY": (1000.0, "ml"),
            "MRP": (215.0, "INR"),
            "MANUFACTURING_DATE": "2026-05",
            "EXPIRY_DATE": "2028-05",
            "MANUFACTURER": "CleanHome Industries Pvt. Ltd.",
        },
    ),
]


def test_held_out_six_category_benchmark_accuracy():
    """Verify >=95% exact field extraction accuracy across 6 unseen category fixtures."""
    extractor = DeclarationExtractor()
    total_checks = 0
    exact_matches = 0

    for category, blocks, expected in _HELD_OUT_PACKAGES:
        decls = _by_field(extractor.extract(blocks, image_id=f"img-{category.lower()}"))
        for field, target in expected.items():
            total_checks += 1
            d = decls[field]
            assert d.extraction_status == "FOUND", f"{category}.{field} expected FOUND, got {d.extraction_status}"
            if isinstance(target, tuple):
                val_ok = d.normalized_value == target[0] and d.normalized_unit == target[1]
            else:
                val_ok = d.normalized_value == target
            if val_ok:
                exact_matches += 1
            else:
                raise AssertionError(f"{category}.{field}: expected {target!r}, got ({d.normalized_value!r}, {d.normalized_unit!r})")

    accuracy = exact_matches / total_checks
    assert accuracy >= 0.95


def test_adversarial_document_invariants_traceability_and_abstention():
    """Verify vertical detection, noise isolation, genuine conflicts, traceability, and classifier abstention."""
    extractor = DeclarationExtractor()

    # 1. Reversible noise filtering preserves all_blocks while hiding clipped slivers
    noisy_blocks = [
        {"text": "Country of Origin. Made in China", "confidence": 0.98, "bbox": [10, 100, 320, 125], "source_image_id": "img-1"},
        {"text": "China", "confidence": 0.70, "bbox": [240, 100, 315, 124], "source_image_id": "img-1"},
        {"text": "9", "confidence": 0.60, "bbox": [400, 10, 418, 60], "source_image_id": "img-1"},
    ]
    sdoc = build_structured_document(noisy_blocks)
    assert len(sdoc.all_blocks) == 3
    assert sdoc.all_blocks[1].is_clipped_duplicate
    assert sdoc.all_blocks[2].is_vertical and sdoc.all_blocks[2].is_noise

    # 2. Genuine conflict when two explicit origin declarations genuinely disagree
    conflict_decls = _by_field(
        extractor.extract([
            {"text": "Country of Origin: China", "confidence": 0.97, "bbox": [10, 10, 260, 35], "source_image_id": "img-a"},
            {"text": "Made in India", "confidence": 0.96, "bbox": [10, 50, 220, 75], "source_image_id": "img-b"},
        ])
    )
    assert conflict_decls["COUNTRY_OF_ORIGIN"].extraction_status == "CONFLICTING"
    assert conflict_decls["COUNTRY_OF_ORIGIN"].selection_reason is not None
    assert len(conflict_decls["COUNTRY_OF_ORIGIN"].rejected_candidates or []) >= 1

    # 3. Abstention on pure codes/identifiers/slivers (no fabricated PRODUCT_NAME)
    junk_blocks = [
        {"text": "BO-19-000-06-AAACX1645B-22", "confidence": 0.98, "bbox": [20, 20, 320, 40]},
        {"text": "S63", "confidence": 0.80, "bbox": [20, 50, 60, 70]},
        {"text": "60 Microns", "confidence": 0.95, "bbox": [20, 80, 120, 100]},
        {"text": "M2413E1", "confidence": 0.96, "bbox": [20, 110, 140, 130]},
    ]
    junk_decls = extractor.extract(junk_blocks)
    junk_map = _by_field(junk_decls)
    assert junk_map["PRODUCT_NAME"].extraction_status == "MISSING"
    assert junk_map["MRP"].extraction_status == "MISSING"
    assert junk_map["NET_QUANTITY"].extraction_status == "MISSING"

    product = ProductClassifier().classify(junk_decls, junk_blocks)
    assert product.product_name is None


def test_minimalist_cosmetics_regression_and_structured_care():
    """Verify prominent title selection, caption-separated MRP vs Unit Sale Price, dot-matrix NEEDS_REVIEW, and structured care."""
    front_blocks = [
        {"text": "SKIN SCIENCE", "confidence": 1.0, "bbox": [17, 97, 41, 232], "source_image_id": "min-front"},
        {"text": "Minimalist", "confidence": 1.0, "bbox": [246, 54, 332, 499], "source_image_id": "min-front"},
        {"text": "Salicylic Acid", "confidence": 1.0, "bbox": [149, 719, 326, 750], "source_image_id": "min-front"},
        {"text": "02%", "confidence": 1.0, "bbox": [264, 757, 326, 786], "source_image_id": "min-front"},
        {"text": "FACE SERUM", "confidence": 1.0, "bbox": [229, 806, 326, 825], "source_image_id": "min-front"},
        {"text": "with oligopeptide-10", "confidence": 1.0, "bbox": [191, 823, 326, 846], "source_image_id": "min-front"},
        {"text": "+ egcg + horehound extract", "confidence": 1.0, "bbox": [144, 843, 326, 862], "source_image_id": "min-front"},
        {"text": "reduces oil, acne, blackheads", "confidence": 0.994, "bbox": [125, 872, 327, 892], "source_image_id": "min-front"},
        {"text": "for acne prone skin", "confidence": 0.992, "bbox": [195, 890, 326, 909], "source_image_id": "min-front"},
        {"text": "30 ml / 1.01 fl. oz.", "confidence": 0.979, "bbox": [207, 926, 326, 943], "source_image_id": "min-front"},
    ]
    back_blocks = [
        {"text": "Ingredients", "confidence": 1.0, "bbox": [55, 82, 131, 99], "source_image_id": "min-back"},
        {"text": "Water/Aqua, Methylpropanediol, Butylene", "confidence": 0.997, "bbox": [54, 98, 304, 116], "source_image_id": "min-back"},
        {"text": "Glycol, Ethoxydiglycol, Dimethyl", "confidence": 0.999, "bbox": [57, 118, 245, 132], "source_image_id": "min-back"},
        {"text": "Manufactured & Marketed By", "confidence": 1.0, "bbox": [52, 327, 244, 346], "source_image_id": "min-back"},
        {"text": "Uprising Science Pvt. Ltd., F-2109, RIICO Ind", "confidence": 0.992, "bbox": [55, 347, 328, 361], "source_image_id": "min-back"},
        {"text": "Area, Ramchandrapura, Jaipur - 302022,", "confidence": 0.982, "bbox": [55, 364, 306, 378], "source_image_id": "min-back"},
        {"text": "Rajasthan, India", "confidence": 0.999, "bbox": [55, 381, 154, 395], "source_image_id": "min-back"},
        {"text": "ML No.: RAJ./COS-2825", "confidence": 0.98, "bbox": [54, 397, 204, 411], "source_image_id": "min-back"},
        {"text": "Country of Origin: India", "confidence": 1.0, "bbox": [53, 412, 200, 430], "source_image_id": "min-back"},
        {"text": "For Consumer Complaints / Queries", "confidence": 0.984, "bbox": [53, 455, 284, 473], "source_image_id": "min-back"},
        {"text": "Address: Same as Manufacturing Address", "confidence": 0.992, "bbox": [52, 472, 316, 490], "source_image_id": "min-back"},
        {"text": "Mobile: +91 97723 46555", "confidence": 0.965, "bbox": [54, 491, 223, 505], "source_image_id": "min-back"},
        {"text": "Email ID: help@beminimalist.co", "confidence": 0.985, "bbox": [53, 507, 249, 523], "source_image_id": "min-back"},
        {"text": "Product Information", "confidence": 0.975, "bbox": [52, 556, 184, 574], "source_image_id": "min-back"},
        {"text": "Net content:", "confidence": 0.978, "bbox": [52, 608, 138, 625], "source_image_id": "min-back"},
        {"text": "30 ml /1.01 fl. oz.", "confidence": 0.943, "bbox": [148, 601, 282, 627], "source_image_id": "min-back"},
        {"text": "MRP()", "confidence": 0.961, "bbox": [50, 729, 103, 747], "source_image_id": "min-back"},
        {"text": "fncl of", "confidence": 0.707, "bbox": [51, 741, 79, 755], "source_image_id": "min-back"},
        {"text": "al tases", "confidence": 0.563, "bbox": [53, 754, 79, 761], "source_image_id": "min-back"},
        {"text": "于549.00", "confidence": 0.769, "bbox": [137, 748, 295, 765], "source_image_id": "min-back"},
        {"text": "Unit Sale", "confidence": 0.985, "bbox": [50, 759, 115, 776], "source_image_id": "min-back"},
        {"text": "Price", "confidence": 0.998, "bbox": [50, 776, 117, 793], "source_image_id": "min-back"},
        {"text": "1", "confidence": 0.85, "bbox": [165, 774, 177, 783], "source_image_id": "min-back"},
        {"text": "30", "confidence": 0.794, "bbox": [216, 772, 267, 787], "source_image_id": "min-back"},
        {"text": "Batch No.:", "confidence": 1.0, "bbox": [50, 794, 126, 811], "source_image_id": "min-back"},
        {"text": "Mfg. Date :", "confidence": 0.962, "bbox": [51, 812, 126, 829], "source_image_id": "min-back"},
        {"text": "Exp. Date :", "confidence": 0.98, "bbox": [50, 829, 127, 846], "source_image_id": "min-back"},
    ]

    extractor = DeclarationExtractor()

    # Back-only must NOT turn Ingredients heading/list into PRODUCT_NAME
    back_only = _by_field(extractor.extract(back_blocks))
    assert back_only["PRODUCT_NAME"].extraction_status == "MISSING"

    # Combined Front + Back
    decls = _by_field(extractor.extract(front_blocks + back_blocks))

    assert decls["PRODUCT_NAME"].extraction_status == "FOUND"
    assert decls["PRODUCT_NAME"].normalized_value == "Salicylic Acid 02% FACE SERUM"
    assert decls["PRODUCT_NAME"].bounding_box == [149.0, 719.0, 326.0, 825.0]

    assert decls["MRP"].extraction_status == "FOUND"
    assert decls["MRP"].normalized_value == 549.0
    assert decls["MRP"].normalized_unit == "INR"
    assert decls["MRP"].bounding_box == [137.0, 748.0, 295.0, 765.0]

    assert decls["MANUFACTURER"].extraction_status == "FOUND"
    assert decls["MANUFACTURER"].normalized_value == "Uprising Science Pvt. Ltd."
    # Trailing address ", F-2109, RIICO Ind" must be excluded from company bbox
    assert decls["MANUFACTURER"].bounding_box[2] < 260.0

    assert decls["NET_QUANTITY"].extraction_status == "FOUND"
    assert decls["NET_QUANTITY"].normalized_value == 30.0
    assert decls["NET_QUANTITY"].normalized_unit == "ml"

    assert decls["COUNTRY_OF_ORIGIN"].extraction_status == "FOUND"
    assert decls["COUNTRY_OF_ORIGIN"].normalized_value == "India"
    assert decls["COUNTRY_OF_ORIGIN"].value_bounding_box is not None
    assert decls["COUNTRY_OF_ORIGIN"].value_bounding_box[0] > 100.0

    # Explicit printed date labels without reliable dot-matrix digits -> NEEDS_REVIEW (never fabricated)
    assert decls["MANUFACTURING_DATE"].extraction_status in {"MISSING", "UNCERTAIN"}
    assert decls["MANUFACTURING_DATE"].normalized_value is None
    assert decls["MANUFACTURING_DATE"].review_status == "NEEDS_REVIEW"
    assert decls["EXPIRY_DATE"].extraction_status in {"MISSING", "UNCERTAIN"}
    assert decls["EXPIRY_DATE"].normalized_value is None
    assert decls["EXPIRY_DATE"].review_status == "NEEDS_REVIEW"

    # Consumer care must NOT leak "/ Queries" and must expose structured contacts + resolved address
    care = decls["CONSUMER_CARE"]
    assert care.extraction_status == "FOUND"
    assert not str(care.normalized_value).startswith("/")
    assert care.structured_value is not None
    assert "+91 97723 46555" in care.structured_value["phones"]
    assert "help@beminimalist.co" in care.structured_value["emails"]
    assert care.structured_value["address_reference"] == "Same as Manufacturing Address"
    assert "F-2109" in (care.structured_value["contact_address"] or "")
    assert "Jaipur" in (care.structured_value["contact_address"] or "")


def test_dot_matrix_low_confidence_date_gating_and_unit_sale_price_separation():
    """Verify low-confidence misread dot-matrix dates return NEEDS_REVIEW and Unit Sale Price never overrides MRP."""
    extractor = DeclarationExtractor()

    # 1. Low-confidence misread dot-matrix date ('09/07' at conf=0.717, no multi-variant agreement) -> NEEDS_REVIEW
    dm_unreliable = _by_field(
        extractor.extract([
            {"text": "Exp. Date :", "confidence": 0.98, "bbox": [50, 829, 127, 846]},
            {
                "text": "09/07",
                "confidence": 0.717,
                "bbox": [140, 828, 220, 846],
                "is_dot_matrix_recovery": True,
                "variant_agreement": 1,
            },
        ])
    )
    assert dm_unreliable["EXPIRY_DATE"].extraction_status == "UNCERTAIN"
    assert dm_unreliable["EXPIRY_DATE"].review_status == "NEEDS_REVIEW"
    assert dm_unreliable["EXPIRY_DATE"].normalized_value is None

    # 2. High-confidence multi-variant consensus dot-matrix date -> FOUND
    dm_reliable = _by_field(
        extractor.extract([
            {"text": "Mfg. Date :", "confidence": 0.97, "bbox": [50, 810, 127, 828]},
            {
                "text": "10/25",
                "confidence": 0.86,
                "bbox": [140, 810, 220, 828],
                "is_dot_matrix_recovery": True,
                "variant_agreement": 2,
            },
        ])
    )
    assert dm_reliable["MANUFACTURING_DATE"].extraction_status == "FOUND"
    assert dm_reliable["MANUFACTURING_DATE"].normalized_value == "2025-10"

    # 3. Separate MRP + Unit Sale Price rows with misread currency symbol
    prices = _by_field(
        extractor.extract([
            {"text": "MRP(₹) :", "confidence": 0.98, "bbox": [40, 700, 110, 720]},
            {"text": "T549.00", "confidence": 0.94, "bbox": [130, 700, 260, 720]},
            {"text": "Unit Sale Price :", "confidence": 0.98, "bbox": [40, 726, 150, 746]},
            {"text": "₹18.30", "confidence": 0.95, "bbox": [160, 726, 250, 746]},
        ])
    )
    assert prices["MRP"].extraction_status == "FOUND"
    assert prices["MRP"].normalized_value == 549.0
    assert prices["MRP"].normalized_unit == "INR"


def test_compact_tax_fragment_is_not_a_product_name():
    blocks = [
        {"text": "B NO.6KM0039 MFD JAN.26 EXP.DEC.27 M.R.P.", "confidence": .96, "bbox": [10, 10, 650, 50]},
        {"text": "RS.117.95 FOR 15 CAPS.(INCL. OF", "confidence": .95, "bbox": [10, 55, 490, 90]},
        {"text": "OR 15 CAPS.(INCL.OF ALL TAXES)", "confidence": .95, "bbox": [230, 52, 630, 95]},
    ]
    fields = _by_field(DeclarationExtractor().extract(blocks))
    assert fields["PRODUCT_NAME"].extraction_status != "FOUND"
    assert fields["MRP"].normalized_value == 117.95
    assert fields["NET_QUANTITY"].normalized_value == 15
