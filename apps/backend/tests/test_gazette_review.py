from datetime import date

import pytest

from app.services.gazette_review import CATALOGUE, CATALOGUE_SHA256, V3_VERSION, VERSION, review
from app.services.workflow import effective_fields, revision_data


@pytest.mark.parametrize("provision", CATALOGUE, ids=[item["id"] for item in CATALOGUE])
def test_source_citations_and_commencement(provision):
    data = revision_data(None)
    data.update(imported="YES", ocr={
        "product": {"product_category": "ELECTRONICS"},
        "package_context": {"package_context": "RETAIL"},
    })
    effective = date.fromisoformat(provision["effective"])
    result = review(data, effective, effective_fields(data))
    finding = next(f for f in result["findings"] if f["provision_id"] == provision["id"])
    assert finding["requirement"] == provision["requirement"]
    assert finding["pdf_page"] > 0 and len(finding["source_sha256"]) == 64
    assert finding["finding"] == "OFFICER_MUST_VERIFY"  # no reading of the photos
    assert result["status"] == "INCONCLUSIVE"
    assert result["catalogue_sha256"] == CATALOGUE_SHA256
    assert CATALOGUE_SHA256[:12] in VERSION
    assert provision["id"] not in {f["provision_id"] for f in review(data, date.fromordinal(effective.toordinal()-1),
                                                                    effective_fields(data))["findings"]}


def test_replacement_and_domestic_scope():
    data = revision_data(None)
    data["imported"] = "YES"
    before = review(data, date(2027, 6, 30), effective_fields(data))
    after = review(data, date(2027, 7, 1), effective_fields(data))
    ids = lambda r: {finding["provision_id"] for finding in r["findings"]}
    assert "ecommerce-filter-initial" in ids(before)
    assert "ecommerce-filter-initial" not in ids(after)
    assert "ecommerce-filter-substituted" in ids(after)
    data["imported"] = "NO"
    assert "import-stage" not in ids(review(data, date(2027, 7, 1), effective_fields(data)))


def test_reading_provenance_and_missing_date_never_assert_a_violation():
    data = revision_data(None)
    raw = {"field_name": "PRODUCT_NAME", "raw_value": "Earphones", "source_image_id": "front",
           "bbox": [2, 3, 4, 5], "confidence": 0.42, "extraction_status": "UNCERTAIN"}
    data["ocr"] = {"declarations": [raw]}
    result = review(data, None, effective_fields(data), version=V3_VERSION)
    finding = next(f for f in result["findings"] if f["provision_id"] == "electronics-name")
    assert finding["observed"]["PRODUCT_NAME"]["ocr"] == raw
    assert finding["applicability"] == "UNRESOLVED"
    assert finding["finding"] == "UNCERTAIN_EVIDENCE"
    assert all(f["applicability"] == "UNRESOLVED" for f in result["findings"])


def test_nine_fields_and_previous_version_replay():
    from app.services.gazette_review import PREVIOUS_VERSION
    from app.services.workflow import FIELDS

    data = revision_data(None)
    data["imported"] = "YES"
    examined = date(2026, 11, 29)
    fields = effective_fields(data)
    current = review(data, examined, fields)
    assert set(FIELDS) == {name for finding in current["findings"] for name in finding["observed"]}
    previous = review(data, examined, fields, version=PREVIOUS_VERSION)
    assert len(previous["findings"]) < len(current["findings"])
    assert previous["catalogue_sha256"] != current["catalogue_sha256"]


def test_amended_date_and_import_requirements_do_not_become_unverified_violations():
    data = revision_data(None)
    data.update(imported="NO", ocr={"package_context": {"package_context": "RETAIL"}})
    fields = effective_fields(data)

    def find(at):
        return {item["provision_id"]: item for item in review(data, at, fields, version=V3_VERSION)["findings"]}

    before = find(date(2023, 12, 31))
    after = find(date(2024, 1, 1))
    assert "original-retail-date" in before and "original-retail-date" not in after
    assert "retail-manufacture-amendment" in after
    assert "retail-importer" not in after and "retail-origin" not in after
    assert after["grouped-package-unit-price"]["applicability"] == "UNRESOLVED"
    assert after["retail-perishable-date"]["finding"] == "INSUFFICIENT_EVIDENCE"


def test_each_rule_reports_detected_not_detected_or_officer_verify():
    def declaration(field, value, **extra):
        return {"field_name": field, "raw_value": value, "extraction_status": "FOUND", **extra}

    data = revision_data(None)
    data.update(imported="NO", ocr={"package_context": {"package_context": "RETAIL"}, "declarations": [
        declaration("MRP", "MRP 50.00"), declaration("PRODUCT_NAME", "Lamp", extraction_status="UNCERTAIN")]})

    def statuses(values):
        result = review(values, date(2026, 12, 1), effective_fields(values))
        assert result["status"] == "INCONCLUSIVE"
        assert not any(f["finding"] in {"PASS", "FAIL"} or f["requirement_outcome"] in {"PASS", "FAIL"}
                       for f in result["findings"])
        return {f["provision_id"]: f for f in result["findings"]}

    found = statuses(data)
    assert found["retail-price"]["finding"] == "DETECTED"
    assert found["retail-product-name"]["finding"] == "OFFICER_MUST_VERIFY"  # uncertain
    assert found["retail-quantity"]["finding"] == "NOT_DETECTED_IN_PHOTOS"
    assert "not a finding of a violation" in found["retail-quantity"]["description"]
    assert found["retail-perishable-date"]["finding"] == "OFFICER_MUST_VERIFY"  # conditional rule
    # A category the photos cannot confirm is never reported as detected or missing.
    assert found["electronics-name"]["finding"] == "OFFICER_MUST_VERIFY"
    ordered = [f["group"] for f in found.values()]
    assert ordered == sorted(ordered) and all(f["title"] for f in found.values())

    data["ocr"]["failed_photos"] = [{"number": 2, "reason": "OCR_FAILURE"}]
    data["overrides"] = {"CONSUMER_CARE": "1800 000 0000"}
    found = statuses(data)
    assert found["retail-quantity"]["finding"] == "OFFICER_MUST_VERIFY"  # a photo was not read
    assert found["retail-contact"]["finding"] == "OFFICER_MUST_VERIFY"  # typed by an officer
    assert found["retail-price"]["finding"] == "DETECTED"

    data["ocr"] = {}  # stale reading
    assert {f["finding"] for f in statuses(data).values()} == {"OFFICER_MUST_VERIFY"}


def test_a_vision_suggestion_is_shown_but_never_used():
    data = revision_data(None)
    data.update(imported="NO", ocr={"package_context": {"package_context": "RETAIL"}, "declarations": [
        {"field_name": "MRP", "raw_value": None, "extraction_status": "MISSING", "suggested_value": "3549.00"}]})
    fields = effective_fields(data)
    assert fields["MRP"]["value"] is None and fields["MRP"]["source"] is None
    assert fields["MRP"]["suggestion"] == "3549.00"
    found = {f["provision_id"]: f for f in review(data, date(2026, 12, 1), fields)["findings"]}
    assert found["retail-price"]["finding"] == "NOT_DETECTED_IN_PHOTOS"
    data["overrides"] = {"MRP": "549.00"}
    assert "suggestion" not in effective_fields(data)["MRP"]
