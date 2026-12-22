"""Phase 3 W3 regression & generalization tests for CONSUMER_CARE (invented brands only)."""

from services.extraction.extractor import DeclarationExtractor


def test_w3_glued_email_prefix_and_valid_tld_preference():
    extractor = DeclarationExtractor()
    # Glued E-mail prefix without colon + fullwidth colon elsewhere
    b1 = [
        {"text": "Consumer Care：", "confidence": 0.97, "bbox": [40, 40, 180, 64], "source_image_id": "img-a"},
        {"text": "E-mailzentrocare@example.com", "confidence": 0.96, "bbox": [185, 40, 440, 64], "source_image_id": "img-a"},
        {"text": "Support: mail@example.co", "confidence": 0.95, "bbox": [40, 80, 260, 104], "source_image_id": "img-b"},
        {"text": "Consumer Care: zentrocare@example.com", "confidence": 0.95, "bbox": [40, 110, 340, 134], "source_image_id": "img-b"},
    ]
    decls = {d.field_name: d for d in extractor.extract(b1)}
    cc = decls["CONSUMER_CARE"]
    assert cc.extraction_status == "FOUND"
    assert "zentrocare@example.com" in (cc.structured_value["emails"] or [])
    assert not any(em.startswith("E-mail") for em in cc.structured_value["emails"])

    # Legitimate username containing 'mail' must never be damaged
    b_legit = [
        {"text": "Customer Care: info@mailservice.com", "confidence": 0.98, "bbox": [20, 20, 340, 44]},
    ]
    decls_l = {d.field_name: d for d in extractor.extract(b_legit)}
    assert decls_l["CONSUMER_CARE"].structured_value["emails"] == ["info@mailservice.com"]


def test_w3_intl_vanity_and_spaceless_tollfree_and_no_batch_false_phone():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Customer Care Tel: +1 8444 ZENTRO", "confidence": 0.96, "bbox": [40, 40, 380, 66], "source_image_id": "img-v"},
        {"text": "Batch:200097907, Regn. N0. BO-14-000-03-AAACZ1004N-24.", "confidence": 0.97, "bbox": [40, 72, 460, 96], "source_image_id": "img-v"},
        {"text": "RDA 46.8% kcal 120", "confidence": 0.98, "bbox": [40, 102, 240, 126], "source_image_id": "img-v"},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    cc = decls["CONSUMER_CARE"]
    assert cc.extraction_status == "FOUND"
    assert any("8444 ZENTRO" in p for p in cc.structured_value["phones"])
    assert "200097907" not in (cc.normalized_value or "")
    assert "REGN" not in (cc.normalized_value or "").upper()
    assert "46.8%" not in (cc.normalized_value or "")

    # Continuous spaceless 10-digit toll-free standalone number
    spaceless = [
        {"text": "0800003434", "confidence": 0.97, "bbox": [40, 100, 240, 128]},
    ]
    decls_s = {d.field_name: d for d in extractor.extract(spaceless)}
    assert decls_s["CONSUMER_CARE"].extraction_status == "FOUND"
    assert decls_s["CONSUMER_CARE"].structured_value["phones"] == ["0800003434"]


def test_w3_strips_regn_cosmrec_and_dangling_subheaders():
    extractor = DeclarationExtractor()
    blocks = [
        {"text": "Consumer Care:", "confidence": 0.98, "bbox": [40, 40, 170, 64]},
        {"text": "Details: Execulive.", "confidence": 0.95, "bbox": [40, 68, 220, 92]},
        {"text": "Aurela Consumer Goods Ltd., P.O. Box 12345, Mumbai 400099", "confidence": 0.97, "bbox": [40, 96, 460, 120]},
        {"text": "Call:, 1800-11-2233", "confidence": 0.98, "bbox": [40, 124, 240, 148]},
        {"text": "HUL REGN. N0. BO-14-000-03-AAACH1004N-24.", "confidence": 0.98, "bbox": [40, 154, 440, 178]},
    ]
    decls = {d.field_name: d for d in extractor.extract(blocks)}
    cc = decls["CONSUMER_CARE"]
    assert cc.extraction_status == "FOUND"
    assert "REGN" not in str(cc.normalized_value).upper()
    assert "Execulive" not in str(cc.structured_value.get("contact_address") or "")
    assert "Details:" not in str(cc.structured_value.get("contact_address") or "")
    assert "1800-11-2233" in cc.structured_value["phones"]
