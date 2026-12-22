"""Phase 5 extraction reliability & generalization tests across W2–W6 & W1.C (invented brands only)."""

import sys
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parents[1]
if str(AI_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_ROOT))

from services.extraction.extractor import DeclarationExtractor  # noqa: E402


def _as_map(blocks):
    return {d.field_name: d for d in DeclarationExtractor().extract(blocks)}


def test_w2_product_name_brand_title_address_veto_and_generic_demotion():
    # Lowercase single-word hero brand above multi-word category title + COMMODITY generic demotion
    blocks_brand = [
        {"text": "lumixo", "confidence": 0.96, "bbox": [120, 120, 420, 195], "source_image_id": "front"},
        {"text": "Power Bank 4i 10000mAh", "confidence": 0.99, "bbox": [120, 205, 860, 285], "source_image_id": "front"},
        {"text": "COMMODITY: PORTABLE CHARGER", "confidence": 0.98, "bbox": [100, 100, 620, 130], "source_image_id": "back"},
        {"text": "VADAMANGALAM, 8", "confidence": 0.99, "bbox": [100, 320, 520, 360], "source_image_id": "back"},
    ]
    decls = _as_map(blocks_brand)
    pn = decls["PRODUCT_NAME"]
    assert pn.extraction_status == "FOUND"
    assert pn.normalized_value == "Lumixo Power Bank 4i"
    assert pn.source_image_id == "front"
    assert pn.bounding_box is not None

    # Compact promo badge lines & clipped token deduplication ("VELTRIX VELTRIX'S CREAM" -> no doubled brand)
    blocks_dup = [
        {"text": "UPTO48HRSLONGWEAR", "confidence": 0.99, "bbox": [80, 40, 520, 90]},
        {"text": "VELTRIX", "confidence": 0.99, "bbox": [80, 110, 300, 150]},
        {"text": "VELTRIX'S BODY CREAM", "confidence": 0.98, "bbox": [80, 155, 580, 220]},
    ]
    decls_dup = _as_map(blocks_dup)
    assert decls_dup["PRODUCT_NAME"].extraction_status == "FOUND"
    assert "UPTO" not in decls_dup["PRODUCT_NAME"].normalized_value.upper()
    assert decls_dup["PRODUCT_NAME"].normalized_value.upper().count("VELTRIX") == 1


def test_w3_consumer_care_strict_tld_url_path_option_a_and_multi_image_merge():
    # Option A contract + email space-before-TLD repair + URL path + spurious phone rejection
    blocks_a = [
        {
            "text": "Customer Care: 1800-444-9900 Email: care@aurela com Visit: shop.aurela.com/support",
            "confidence": 0.98,
            "bbox": [40, 100, 680, 140],
            "source_image_id": "back",
        },
        # Invalid TLD and unlabeled 10-digit non-contact number must both be rejected
        {"text": "bad@kovix.invalidtld", "confidence": 0.98, "bbox": [40, 160, 320, 190], "source_image_id": "back"},
        {"text": "4987176138", "confidence": 0.99, "bbox": [40, 200, 260, 230], "source_image_id": "back"},
    ]
    decls_a = _as_map(blocks_a)
    cc_a = decls_a["CONSUMER_CARE"]
    assert cc_a.extraction_status == "FOUND"
    assert cc_a.normalized_value == "1800-444-9900, care@aurela.com"
    assert "shop.aurela.com/support" in (cc_a.raw_value or "").lower()
    assert cc_a.structured_value is not None
    assert cc_a.structured_value["emails"] == ["care@aurela.com"]
    assert "shop.aurela.com/support" in cc_a.structured_value["urls"]
    assert "bad@kovix.invalidtld" not in cc_a.structured_value["emails"]
    assert _as_map([
        {"text": "bad@kovix.invalidtld", "confidence": 0.98, "bbox": [40, 160, 320, 190]},
        {"text": "4987176138", "confidence": 0.99, "bbox": [40, 200, 260, 230]},
    ])["CONSUMER_CARE"].extraction_status == "MISSING"

    # Multi-image complementary merge (phone in panel_a + email in panel_b) & postal-only valid address
    blocks_merge = [
        {"text": "Helpline: 1800 555 0199", "confidence": 0.97, "bbox": [40, 60, 420, 90], "source_image_id": "panel_a"},
        {"text": "Consumer Care Email: help@solara.co.in", "confidence": 0.97, "bbox": [40, 60, 480, 90], "source_image_id": "panel_b"},
    ]
    cc_m = _as_map(blocks_merge)["CONSUMER_CARE"]
    assert cc_m.extraction_status == "FOUND"
    assert cc_m.normalized_value == "1800 555 0199, help@solara.co.in"

    blocks_addr = [
        {
            "text": "Consumer Care Cell: Zentro Towers, Plot 22, Sector 18, Gurugram 122015",
            "confidence": 0.96,
            "bbox": [40, 60, 620, 95],
        }
    ]
    cc_addr = _as_map(blocks_addr)["CONSUMER_CARE"]
    assert cc_addr.extraction_status == "FOUND"
    assert "Gurugram" in cc_addr.normalized_value


def test_w4_mrp_strikethrough_watermark_usp_backtrack_and_noise_reject():
    # Struck-through old MRP + parenthetical tax + spaced thousands + USP ratio guard
    d_strike = _as_map([
        {"text": "MRP毛340天170.00*", "confidence": 0.95, "bbox": [40, 80, 380, 120]},
    ])
    assert d_strike["MRP"].extraction_status == "FOUND"
    assert d_strike["MRP"].normalized_value == 170.0

    d_spaced = _as_map([
        {"text": "MRP₹(incl. of all taxes) 2 499", "confidence": 0.97, "bbox": [40, 80, 440, 120]},
    ])
    assert d_spaced["MRP"].normalized_value == 2499.0

    d_pack = _as_map([
        {"text": "MRP R≤.325/Pack", "confidence": 0.96, "bbox": [40, 80, 320, 120]},
    ])
    assert d_pack["MRP"].normalized_value == 325.0

    # Combined MRP + USP header paired with 399.00 above & 3.99 below, plus bare date exclusion
    d_usp = _as_map([
        {"text": "MRP: USP per g", "confidence": 0.96, "bbox": [100, 100, 360, 136]},
        {"text": "Batch No.: | Mfg. Date:", "confidence": 0.95, "bbox": [100, 140, 260, 170]},
        {"text": "399.00", "confidence": 0.99, "bbox": [280, 185, 390, 220]},
        {"text": "3.99", "confidence": 0.98, "bbox": [290, 225, 370, 255]},
        {"text": "14.07.26", "confidence": 0.99, "bbox": [290, 265, 390, 295]},
        {"text": "1.55/9)", "confidence": 0.95, "bbox": [120, 265, 220, 295]},
    ])
    assert d_usp["MRP"].extraction_status == "FOUND"
    assert d_usp["MRP"].normalized_value == 399.0

    # Glued watermark prefix decimal recovery near MRP label & smear rejections
    d_wm = _as_map([
        {"text": "MRP:", "confidence": 0.98, "bbox": [40, 100, 120, 130]},
        {"text": "XYZ12B299.00", "confidence": 0.94, "bbox": [135, 100, 340, 130]},
        {"text": "MRP.2", "confidence": 0.92, "bbox": [40, 220, 140, 250]},
    ])
    assert d_wm["MRP"].extraction_status == "FOUND"
    assert d_wm["MRP"].normalized_value == 299.0


def test_w5_net_quantity_horizontal_ingredients_lb_stuck_and_promo_usp():
    # Horizontal same-row ingredient propagation must suppress "2.91g" while keeping labeled NETWT
    d_ing = _as_map([
        {"text": "Active Ingredients:", "confidence": 0.98, "bbox": [40, 100, 260, 130]},
        {"text": "Solara Extract", "confidence": 0.98, "bbox": [40, 140, 220, 170]},
        {"text": "2.91g", "confidence": 0.99, "bbox": [310, 140, 390, 170]},
        {"text": "PerServe", "confidence": 0.98, "bbox": [40, 220, 160, 250]},
        {"text": "Protein 14 g", "confidence": 0.98, "bbox": [180, 220, 320, 250]},
        {"text": "NETWT: 250g", "confidence": 0.99, "bbox": [40, 320, 220, 355]},
    ])
    assert d_ing["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_ing["NET_QUANTITY"].normalized_value == 250.0
    assert d_ing["NET_QUANTITY"].normalized_unit == "g"

    # Imperial lb->g, German Stuck->pcs, MINIMUM WEIGHT rejected
    d_lb = _as_map([
        {"text": "MINIMUM WEIGHT", "confidence": 0.98, "bbox": [40, 50, 220, 80]},
        {"text": "Net Wt. 1 lb", "confidence": 0.98, "bbox": [40, 120, 220, 155]},
    ])
    assert d_lb["NET_QUANTITY"].normalized_value == 453.59
    assert d_lb["NET_QUANTITY"].normalized_unit == "g"

    d_stuck = _as_map([
        {"text": "12 Stück", "confidence": 0.98, "bbox": [40, 100, 180, 135]},
    ])
    assert d_stuck["NET_QUANTITY"].normalized_value == 12.0
    assert d_stuck["NET_QUANTITY"].normalized_unit == "pcs"

    # Unit price "per 1N" & parenthetical "(2N ... + 2N ... FREE)" excluded when CONTENTS: 4N exists
    d_oral = _as_map([
        {"text": "CONTENTS: 4N BRUSHES", "confidence": 0.99, "bbox": [40, 100, 360, 135]},
        {"text": "(2N BRUSHES + 2N BRUSHES FREE)", "confidence": 0.99, "bbox": [40, 145, 460, 180]},
        {"text": "85.00* per 1N brush.", "confidence": 0.99, "bbox": [40, 190, 360, 225]},
    ])
    assert d_oral["NET_QUANTITY"].extraction_status == "FOUND"
    assert d_oral["NET_QUANTITY"].normalized_value == 4.0
    assert d_oral["NET_QUANTITY"].normalized_unit == "nos"


def test_w6_entities_origin_coded_units_copyright_and_foreign_marketer_promotion():
    # "Nutritional" in valid company name + ASEAN Sdn Bhd two-column split + foreign marketer promotion to IMPORTER
    d_hersh = _as_map([
        {"text": "Manufactured By: Kovix Malaysia Sdn", "confidence": 0.99, "bbox": [40, 100, 340, 130]},
        {"text": "Private Limited, Solara House, Sector 5,", "confidence": 0.99, "bbox": [355, 98, 660, 128]},
        {"text": "Bhd. No. 1, Jalan Kargo, Senai Airport", "confidence": 0.96, "bbox": [40, 132, 340, 160]},
        {"text": "Marketed by: Kovix India", "confidence": 0.99, "bbox": [430, 72, 620, 96]},
        {"text": "Mumbai - 400076. Origin: Product of Malaysia", "confidence": 0.98, "bbox": [355, 135, 680, 165]},
    ])
    assert d_hersh["MANUFACTURER"].extraction_status == "FOUND"
    assert d_hersh["MANUFACTURER"].normalized_value == "Kovix Malaysia Sdn Bhd."
    assert d_hersh["IMPORTER"].extraction_status == "UNCERTAIN"
    assert d_hersh["IMPORTER"].review_status == "NEEDS_REVIEW"
    assert d_hersh["IMPORTER"].raw_value == "Kovix India Private Limited"
    assert d_hersh["COUNTRY_OF_ORIGIN"].normalized_value == "Malaysia"

    # Company containing "Nutritional" must pass entity validation
    d_nutr = _as_map([
        {"text": "MFD BY: SOLARA NUTRITIONAL PRODUCTS PVT. LTD. LIC. NO. 10023999000031", "confidence": 0.99, "bbox": [40, 100, 720, 135]},
    ])
    assert d_nutr["MANUFACTURER"].extraction_status == "FOUND"
    assert d_nutr["MANUFACTURER"].normalized_value == "Solara Nutritional Products Pvt. Ltd."

    # Domestic India "Distributed by" must NOT become IMPORTER
    d_dom = _as_map([
        {"text": "Distributed by: Zentro Consumer Pvt. Ltd., Pune 411001, India", "confidence": 0.98, "bbox": [40, 100, 620, 135]},
    ])
    assert d_dom["IMPORTER"].extraction_status == "MISSING"

    # Coded unit match with MFD.A04/2025 + first character pointer + UAE origin
    d_coded = _as_map([
        {"text": "Manufactured by: A. Veltrix Enterprises Pyt Ltd., Survey #12,", "confidence": 0.96, "bbox": [40, 100, 640, 135]},
        {"text": "Mfg Address of the Mfg site, read the first character before the MFD.", "confidence": 0.99, "bbox": [40, 150, 680, 185]},
        {"text": "MFD.A04/2025", "confidence": 0.99, "bbox": [120, 210, 320, 245]},
        {"text": "Product of the UAE ulyle", "confidence": 0.97, "bbox": [40, 260, 340, 295]},
    ])
    assert d_coded["MANUFACTURER"].extraction_status == "FOUND"
    assert "Veltrix Enterprises Pvt. Ltd." in d_coded["MANUFACTURER"].normalized_value
    assert d_coded["MANUFACTURING_DATE"].normalized_value == "2025-04"
    assert d_coded["COUNTRY_OF_ORIGIN"].normalized_value == "UAE"

    # Copyright + postal address fallback allowed when no trademark prose
    d_copy = _as_map([
        {"text": "© Aurela Consumer BV, Nijverheidslaan 7, Road 12, 3202 City", "confidence": 0.98, "bbox": [40, 100, 640, 135]},
    ])
    assert d_copy["MANUFACTURER"].extraction_status == "FOUND"
    assert "Aurela Consumer BV" in d_copy["MANUFACTURER"].normalized_value


def test_w1c_dates_dual_header_compact_m_u_wrapped_relative_and_provenance():
    # Dual header PKD./ Use by: + two sibling dates -> earliest=MFG, latest=EXP; wrapped relative Best Before 2 years
    d_dual = _as_map([
        {"text": "PKD./ Use by:", "confidence": 0.99, "bbox": [100, 400, 220, 434]},
        {"text": "06.03.25", "confidence": 0.99, "bbox": [240, 390, 390, 420]},
        {"text": "14.07.26", "confidence": 0.99, "bbox": [440, 372, 590, 410]},
    ])
    assert d_dual["MANUFACTURING_DATE"].normalized_value == "2025-03-06"
    assert d_dual["EXPIRY_DATE"].normalized_value == "2026-07-14"

    # Wrapped 2-line relative expiry beside shorter Best Before + stacked Imitation line below + M/U coding + MFC/EXP DDMMYY
    w, h = 1200, 3600
    d_rel = _as_map([
        {"text": "PKD. on", "confidence": 0.98, "bbox": [559, 3183, 645, 3223]},
        {"text": "12/2023", "confidence": 0.99, "bbox": [826, 3149, 1056, 3229]},
        {"text": "Best Before", "confidence": 0.99, "bbox": [556, 3256, 675, 3299]},
        {"text": "2 years from the date of manufacture", "confidence": 0.99, "bbox": [771, 3223, 1101, 3304]},
        {"text": "Imitation of label graphics is a serious offence", "confidence": 0.99, "bbox": [561, 3309, 980, 3348]},
    ])
    assert d_rel["EXPIRY_DATE"].extraction_status == "FOUND"
    assert d_rel["EXPIRY_DATE"].normalized_value == "2 years"
    x1, y1, x2, y2 = d_rel["EXPIRY_DATE"].bounding_box
    assert 0.0 <= x1 < x2 <= float(w) and 0.0 <= y1 < y2 <= float(h)

    d_compact = _as_map([
        {"text": "MFC.070224", "confidence": 0.98, "bbox": [40, 100, 220, 130]},
        {"text": "EXP.060227", "confidence": 0.98, "bbox": [40, 140, 220, 170]},
    ])
    assert d_compact["MANUFACTURING_DATE"].normalized_value == "2024-02-07"
    assert d_compact["EXPIRY_DATE"].normalized_value == "2027-02-06"

    d_mu = _as_map([
        {"text": "M 06/24 U 11/26", "confidence": 0.96, "bbox": [40, 100, 260, 135]},
    ])
    assert d_mu["MANUFACTURING_DATE"].normalized_value == "2024-06"
    assert d_mu["EXPIRY_DATE"].normalized_value == "2026-11"
