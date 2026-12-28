from datetime import date

import pytest

from app.services.gazette_review import CATALOGUE, CATALOGUE_SHA256, V3_VERSION, V4_VERSION, VERSION, review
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
        result = review(values, date(2026, 12, 1), effective_fields(values), version=V4_VERSION)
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
    assert found["retail-price-currency"]["finding"] == "NOT_DETECTED_IN_PHOTOS"
    data["overrides"] = {"MRP": "549.00"}
    assert "suggestion" not in effective_fields(data)["MRP"]


def found(data, when, version=VERSION):
    result = review(data, when, effective_fields(data), version=version)
    assert result["status"] == "INCONCLUSIVE"
    assert not any(f["requirement_outcome"] in {"PASS", "FAIL"} or f["finding"] in {"PASS", "FAIL"}
                   for f in result["findings"])
    return {f["provision_id"]: f for f in result["findings"]}


def retail(*declarations, imported="NO", category="UNKNOWN", context="RETAIL"):
    data = revision_data(None)
    data.update(imported=imported, ocr={"product": {"product_category": category},
                                        "package_context": {"package_context": context},
                                        "declarations": list(declarations)})
    return data


def read(field, value, **extra):
    return {"field_name": field, "raw_value": value, "extraction_status": "FOUND", **extra}


BOUNDARIES = [(p["supersedes"], p["id"], date.fromisoformat(p["effective"])) for p in CATALOGUE if p["supersedes"]]


@pytest.mark.parametrize("old, new, day", BOUNDARIES, ids=[b[1] for b in BOUNDARIES])
def test_each_replacement_changes_over_on_its_day(old, new, day):
    data = retail(imported="YES", category="ELECTRONICS")
    before, after = found(data, date.fromordinal(day.toordinal() - 1)), found(data, day)
    assert old in before and new not in before
    assert new in after and old not in after


def test_an_omitted_rule_stops_applying_on_its_day():
    data = retail(category="COSMETIC")
    assert "cosmetic-dot-required" not in found(data, date(2014, 6, 30))
    assert "cosmetic-dot-required" in found(data, date(2014, 7, 1))
    before, after = found(data, date(2026, 9, 20)), found(data, date(2026, 9, 21))
    assert "cosmetic-dot-required" in before and "cosmetic-mark" not in before
    assert "cosmetic-dot-required" not in after and "cosmetic-mark" in after


@pytest.mark.parametrize("identifier, day", [
    ("tobacco-no-exemption", date(2016, 1, 1)), ("pan-masala-no-exemption", date(2026, 2, 1)),
    ("exempt-thread", date(2014, 12, 4)), ("gm-marking", date(2013, 1, 1))])
def test_exemptions_and_later_duties_start_on_their_day(identifier, day):
    assert identifier not in found(retail(), date.fromordinal(day.toordinal() - 1))
    assert found(retail(), day)[identifier]["finding"] == "OFFICER_MUST_VERIFY"


def test_checklist_items_are_always_for_the_officer():
    data = retail(read("MRP", "50.00"), read("PRODUCT_NAME", "Lamp"))
    checklist = [f for f in found(data, date(2026, 12, 29)).values() if f["kind"] == "checklist"]
    assert len(checklist) > 20 and {f["finding"] for f in checklist} == {"OFFICER_MUST_VERIFY"}
    assert found(data, date(2026, 12, 29))["letter-height-2018"]["applicability"] == "REVIEW_REQUIRED"
    unknown = found(retail(context="UNKNOWN"), date(2026, 12, 29))
    assert unknown["letter-height-2018"]["applicability"] == "UNRESOLVED"
    assert unknown["registration"]["applicability"] == "UNRESOLVED"


@pytest.mark.parametrize("identifier, field, value, extra, status, words", [
    ("format-price-wording", "MRP", "50.00", {"source_text": "MRP 50.00 (incl. of all taxes)"}, "OBSERVATION",
     "inclusion of taxes was read"),
    ("format-price-wording", "MRP", "50.00", {"source_text": "MRP 50.00"}, "OFFICER_MUST_VERIFY", "not read"),
    ("format-si-units", "NET_QUANTITY", "30 ml / 1.01 fl. oz", {}, "OBSERVATION", "outside the SI system was read"),
    ("format-si-units", "NET_QUANTITY", "200 gm", {}, "OBSERVATION", "No unit outside"),
    ("format-si-units", "NET_QUANTITY", "454g (16oz)", {}, "OBSERVATION", "outside the SI system was read"),
    ("format-price-wording", "MRP", "50.00", {"source_text": "MRP 50.00 exclusive of all taxes"},
     "OFFICER_MUST_VERIFY", "not read"),
    ("format-quantity-words", "NET_QUANTITY", "approx. 200 g", {}, "OBSERVATION", "approx"),
    ("format-quantity-words", "NET_QUANTITY", "56.5 g", {"source_text": "Serving 18 g (approx. 4) 56.5 g"},
     "OBSERVATION", "same printed line"),
    ("format-price-wording", "MRP", "50.00", {"source_text": "MRP 50.00 includes free brush"},
     "OFFICER_MUST_VERIFY", "not read"),
    ("format-contact-channels", "CONSUMER_CARE", "1800 000 0000, care@example.in", {}, "OBSERVATION", "both read"),
    ("format-contact-channels", "CONSUMER_CARE", "care@example.in", {}, "OFFICER_MUST_VERIFY", "not both read"),
    ("format-address-pin", "MANUFACTURER", "Sunvale Foods, Pune 411001", {}, "OBSERVATION", "PIN code was read"),
    ("format-address-pin", "MANUFACTURER", "Sunvale Foods, Pune", {}, "OFFICER_MUST_VERIFY", "not read")])
def test_format_checks_only_observe(identifier, field, value, extra, status, words):
    finding = found(retail(read(field, value, **extra)), date(2026, 12, 29))[identifier]
    assert finding["finding"] == status and words in finding["description"]
    assert "not a finding about compliance" in finding["description"]
    # An uncertain reading is never looked at.
    unsure = found(retail(read(field, value, review_status="NEEDS_REVIEW", **extra)), date(2026, 12, 29))[identifier]
    assert unsure["finding"] == "OFFICER_MUST_VERIFY" and "No certain reading" in unsure["description"]


def test_general_value_checks_come_first_and_every_entry_has_a_type():
    assert {p["kind"] for p in CATALOGUE} == {"value", "format", "checklist"}
    assert all((p["kind"] == "checklist") == (p["field"] is None) for p in CATALOGUE)
    groups = [f["group"] for f in found(retail(), date(2026, 12, 29)).values()]
    assert groups == sorted(groups) and groups[0] == 0


@pytest.mark.parametrize("imported", ["NO", "YES", "UNKNOWN"])
def test_online_listing_duties_do_not_depend_on_import_status(imported):
    entries = found(retail(imported=imported, context="ECOMMERCE"), date(2026, 12, 29))
    assert entries["ecommerce-declarations"]["applicability"] == "REVIEW_REQUIRED"
    assert "exempt-loose-ecommerce" in entries
    assert ("imported-label" in entries) == (imported != "NO")


def test_summaries_are_marked_and_not_called_quotations():
    for entry in CATALOGUE:
        assert bool(entry.get("summary")) == (entry["verification"] == "summary_of_gazette_text"), entry["id"]
    entries = found(retail(), date(2026, 12, 29))
    assert entries["letter-height-2018"]["requirement_summary"] is True
    assert "requirement_summary" not in entries["language"]


def test_the_garment_conditions_stay_whole_after_the_size_item_changed():
    after = found(retail(), date(2023, 10, 6))["garment-scope-2023"]["requirement"]
    for words in ("such commodities being a garment", "consumer care email id", "size of the product in metric",
                  "maximum retail price"):
        assert words in after


def test_provisions_dropped_in_2018_apply_to_earlier_inspections():
    before, after = found(retail(), date(2017, 12, 31)), found(retail(), date(2018, 1, 1))
    assert "exempt-farm-produce" in before and "exempt-farm-produce" not in after
    assert "scope-chapter-ii-2011" in before and "scope-chapter-ii" in after
