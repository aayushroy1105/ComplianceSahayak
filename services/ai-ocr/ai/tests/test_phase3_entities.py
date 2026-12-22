"""Phase 3 W6 regression & generalization tests for MANUFACTURER & IMPORTER (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w6_separates_marketer_from_manufacturer_and_cleans_url_iso_address_noise():
    extractor = DeclarationExtractor()
    # Marketed By alone must NOT win MANUFACTURER when explicit Mfg/Man. By exists
    b1 = [
        {"text": "Marketed By: Kovix Consumer Ltd.", "confidence": 0.99, "bbox": [40, 40, 360, 66]},
        {"text": "Mfg. By: Aurela Naturals Pvt. Ltd., V.P.O. Bhatoli, Tehsil Baddi, Dist. Solan", "confidence": 0.96, "bbox": [40, 80, 560, 108]},
    ]
    d1 = {d.field_name: d for d in extractor.extract(b1)}
    assert d1["MANUFACTURER"].extraction_status == "FOUND"
    assert d1["MANUFACTURER"].normalized_value == "Aurela Naturals Pvt. Ltd."

    # Marketer-only declaration without Mfg. By abstains from MANUFACTURER
    b_mkt_only = [
        {"text": "Mktd. By: Solara Wellness Pvt. Ltd., Mumbai 400099", "confidence": 0.99, "bbox": [40, 40, 420, 66]},
    ]
    d_mkt = {d.field_name: d for d in extractor.extract(b_mkt_only)}
    assert d_mkt["MANUFACTURER"].extraction_status == "MISSING"

    # Preserves Manufacturing LLC, strips leading URL and ISO parentheticals
    b_clean = [
        {"text": "Made in Country X by Veltrix Home Products Manufacturing LLC, Plot 12, Industrial Park", "confidence": 0.97, "bbox": [40, 40, 580, 66]},
    ]
    d_clean = {d.field_name: d for d in extractor.extract(b_clean)}
    assert d_clean["MANUFACTURER"].normalized_value == "Veltrix Home Products Manufacturing LLC"

    b_iso = [
        {"text": "www.zentro.example Zentro Labs (India) Pvt. Ltd. (An ISO 9001:2015 Certified Co.)", "confidence": 0.98, "bbox": [40, 40, 580, 66]},
        {"text": "Plot 9, Sector 18, SE-343 81 Almhult", "confidence": 0.97, "bbox": [40, 70, 360, 96]},
    ]
    d_iso = {d.field_name: d for d in extractor.extract(b_iso)}
    assert d_iso["MANUFACTURER"].normalized_value == "Zentro Labs (India) Pvt. Ltd."


def test_w6_multi_unit_coded_manufacturer_fallback_and_bilingual_importer():
    extractor = DeclarationExtractor()
    # Coded multi-unit pointer where coding stamp is unreadable -> first unit with NEEDS_REVIEW
    b_coded = [
        {"text": "FOR MFG. UNIT ADDRESS, READ CHARACTER(S) IN CODING AREA, AND", "confidence": 0.98, "bbox": [40, 40, 520, 64]},
        {"text": "REFER HERE: K) Kovix Industries Ltd., No. 4, Industrial Estate", "confidence": 0.97, "bbox": [40, 70, 500, 94]},
        {"text": "P) Solara Foods Pvt. Ltd., Survey No. 22", "confidence": 0.97, "bbox": [40, 100, 420, 124]},
        {"text": "Marketed By: Veltrix Ltd., Delhi", "confidence": 0.98, "bbox": [40, 140, 340, 164]},
    ]
    d_coded = {d.field_name: d for d in extractor.extract(b_coded)}
    assert d_coded["MANUFACTURER"].extraction_status == "FOUND"
    assert d_coded["MANUFACTURER"].normalized_value == "Kovix Industries Ltd."
    assert d_coded["MANUFACTURER"].review_status == "NEEDS_REVIEW"

    # Bilingual French/English importer stripping stray '/par' and leading '.' on Man. By
    b_imp = [
        {"text": "Man. By: . Aurela Crafts", "confidence": 0.96, "bbox": [40, 40, 300, 64]},
        {"text": "Imported by /par Zentro CANADA, Montréal H4T 1K5", "confidence": 0.98, "bbox": [40, 80, 440, 104]},
    ]
    d_imp = {d.field_name: d for d in extractor.extract(b_imp)}
    assert d_imp["MANUFACTURER"].normalized_value == "Aurela Crafts"
    assert d_imp["IMPORTER"].extraction_status == "FOUND"
    assert d_imp["IMPORTER"].normalized_value == "Zentro CANADA"
