from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import subprocess
import sys
from unittest.mock import AsyncMock
from uuid import uuid4

from PIL import Image
from pydantic import ValidationError
import pytest

from app.api.routes.inspections import ai_client_instance
from app.core.config import settings
from app.services import remediation_review as candidate


ROOT = Path(__file__).resolve().parents[3]
EXAMPLES = {
    "electronics-party": ("printed_responsible_party_name", False),
    "electronics-name": ("printed_generic_name", False, {"printed_scan_instruction": False}),
    "electronics-contact": ("printed_complaints_email", False),
    "electronics-size-qr": ("printed_dimensions_match_measurement", False, {"printed_scan_instruction": False}),
    "garment-scope": ("printed_tax_inclusive_inr_mrp", False),
    "warranty-spares": ("not_sold_to_end_customer", False),
    "electronics-manufacture-date": ("printed_legible_manufacture_month_year", False, {"spare_or_accessory": False}),
    "grouped-package-unit-price": ("defined_combination_package", False,
                                   {"defined_group_package": False, "defined_multi_piece_package": False}),
    "retail-product-name": ("printed_generic_name", False, {"electronic_product": False}),
    "retail-origin": ("printed_origin_manufacture_or_assembly", False),
    "outer-inner-declarations": ("inner_units_not_sold_separately", False),
    "pan-masala-small-pack": ("pan_masala", False),
    "cosmetic-import-registration": ("printed_registration_prefix", "Registration", {"printed_registration_prefix": "RC"}),
    "export-domestic-sale": ("domestic_chapter_ii_declarations_complete", False),
    "cosmetic-place-of-manufacture": ("full_address_cannot_fit", False, {"net_content": "0.06"}),
    "food-nonretail-label": ("outer_food_names_all", False,
                             {"unlabelable_food_transport_unit": False, "accessible_inner_reg10_1_all_foods": False}),
    "food-nonretail-alternative-docs": ("label_net_quantity", False,
                                       {"unlabelable_food_transport_unit": False, "document_traceable_net_quantity": False}),
    "food-sweetener-warning": ("printed_sweetener_warning_matches", "Keep away from children",
                               {"printed_sweetener_warning_matches": candidate.WARNING}),
    "dpco-price-list-evidence": ("document_references_price_order", False),
    "dpco-records": ("document_sales_record_start", "2025-04-01", {"document_sales_record_start": "2019-04-01"}),
    "dpco-launch-form": ("document_form_ia_filed_date", "2026-09-01", {
        "document_dpco_launch_date": "2026-07-31", "document_form_ia_filed_date": "2026-08-31",
    }),
    "registry-2026": ("document_registry_certificate_not_cancelled", False),
    "online-loose-commodities": ("printed_complaints_phone", False),
    "edible-oil-dual-unit-text": ("printed_net_weight", False),
}
IDENTIFIER = str(uuid4())
OBSERVED = "2026-10-30"


def binding(date_basis, event=OBSERVED):
    return dict(dossier_id=IDENTIFIER, product_id=IDENTIFIER, package_id=IDENTIFIER, layer="ROOT",
                jurisdiction="IN-MH", event_basis=date_basis, event_date=event, declaration_revision=0,
                evidence_revision=1, rulebook_version=candidate.VERSION,
                listing={"listing_id": "listing", "seller_id": "seller", "observed_at": f"{event}T14:00:00+05:30"}
                if date_basis == "listing_event" else None)


def make_fact(key, role, kind, value, *, verified=True, quantity=None):
    return dict(key=key, value={"kind": kind, "value": value, **(quantity or {})}, source_id=IDENTIFIER,
                source_sha256="a" * 64, captured_on=OBSERVED, role=role, verified=verified, note="Synthetic example",
                **({"qr_source_id": IDENTIFIER} if key == "printed_scan_instruction" and value is True else {}),
                **({"region": [0, 0, 0.5, 0.5], "qr_payload": "Synthetic scan"} if role == "QR" else {}))


@pytest.mark.parametrize("identifier", EXAMPLES)
def test_bounded_rule(identifier):
    item = candidate.ITEMS[identifier]
    rule = item["bounded_rule"]
    event = max(OBSERVED, item["effective_from"])
    keys = candidate.schema(item)
    check, adverse, *overrides = EXAMPLES[identifier]
    values = {key: True if spec["kind"] == "boolean" else event if spec["kind"] == "date" else "Synthetic"
              for key, spec in keys.items()}
    values.update(overrides[0] if overrides else {})
    if check not in values or (check != "pan_masala" and values[check] is False):
        raise AssertionError(f"Test did not enable the positive branch for {identifier}")

    def result(inputs, event=event):
        facts = defaultdict(list)
        for key, value in inputs:
            spec = keys[key]
            quantity = {"unit": "L", "surface": "contents"} if spec["kind"] == "quantity" else None
            facts[key].append(candidate.Fact.model_validate(
                make_fact(key, spec["role"], spec["kind"], value, quantity=quantity)))
        return candidate.finding(item, candidate.Binding.model_validate(binding(rule["date_basis"], event)), facts)["state"]

    supported = result(values.items())
    assert supported in {"EVIDENCE_SUPPORTS_REQUIREMENT", "CONFIRMED_EXEMPTION", "DOCUMENTARY_CHECK_SUPPORTED",
                         "EXEMPTION_UNAVAILABLE"}, (identifier, supported)
    expected = "CONFIRMED_NOT_APPLICABLE" if check == "pan_masala" else {
        "EVIDENCE_SUPPORTS_REQUIREMENT": "EVIDENCE_SUPPORTS_NONCONFORMITY",
        "CONFIRMED_EXEMPTION": "EXEMPTION_UNAVAILABLE",
        "DOCUMENTARY_CHECK_SUPPORTED": "DOCUMENTARY_CHECK_NOT_SUPPORTED",
    }[supported]
    assert result({**values, check: adverse}.items()) == expected
    assert result([(rule["date_basis"], event)]) == "SCOPE_UNKNOWN"
    assert result([(rule["date_basis"], event), (rule["date_basis"], "2025-01-01")]) == "EVIDENCE_CONFLICTING"
    prior = (date.fromisoformat(item["effective_from"]) - timedelta(days=1)).isoformat()
    assert result([(rule["date_basis"], prior)], prior) == "DATE_OUTSIDE_OPERATIVE_INTERVAL"


def test_source_build_and_counts():
    script = ROOT / "scripts/verification/build_remediation_rulebook.py"
    subprocess.run([sys.executable, str(script), "--check"], check=True)
    assert set(EXAMPLES) == {key for key, rule in candidate.ITEMS.items() if rule["audit_code"] == "E"}
    assert len(candidate.ITEMS) == 77


def test_normalized_mass_and_invalid_dates():
    def quantity(value, unit):
        return candidate.Fact.model_validate(make_fact("net_content", "MEASUREMENT", "quantity", value,
                                                        quantity={"unit": unit, "surface": "contents"})).value

    assert candidate.json_value(quantity("0.01", "kg")) == candidate.json_value(quantity("10", "g"))
    assert candidate.json_value(quantity("10", "ml")) != candidate.json_value(quantity("10", "g"))
    with pytest.raises(ValidationError):
        quantity("0", "g")
    with pytest.raises(ValidationError):
        candidate.Binding.model_validate(binding("pcr_retail_event", "2026-02-29"))
    with pytest.raises(ValidationError):
        candidate.Fact.model_validate(make_fact("imported", "DOCUMENT", "boolean", "false"))


def test_printed_instruction_must_reference_the_decoded_qr():
    item = candidate.ITEMS["electronics-name"]
    facts = {
        "pcr_retail_event": OBSERVED, "chapter_ii_applies": True, "electronic_product": True,
        "printed_generic_name": False, "printed_scan_instruction": True, "qr_generic_name": True,
        "multiple_products": False,
    }
    subject = candidate.Binding.model_validate(binding("pcr_retail_event"))
    schema = candidate.schema(item)
    entries = {key: make_fact(key, schema[key]["role"], schema[key]["kind"], value)
               for key, value in facts.items()}

    def state():
        parsed = {key: [candidate.Fact.model_validate(fact)] for key, fact in entries.items()}
        return candidate.finding(item, subject, parsed)["state"]

    assert state() == "EVIDENCE_SUPPORTS_REQUIREMENT"
    entries["printed_scan_instruction"]["qr_source_id"] = str(uuid4())
    assert state() == "EVIDENCE_INVALID"
    entries["qr_generic_name"]["verified"] = False
    assert state() == "EVIDENCE_UNVERIFIED"


def assert_error(response, code, detail=None):
    assert response.status_code == code, response.text
    if detail:
        assert response.json()["detail"] == detail


@pytest.mark.asyncio
async def test_postgres_candidate_evidence_lifecycle(client, setup_test_users, monkeypatch):
    if not settings.REMEDIATION_REVIEW_ENABLED:
        pytest.skip("Candidate routes require REMEDIATION_REVIEW_ENABLED=true")
    token = setup_test_users["officer_token"]
    client.cookies.set("officer_session", token)
    base = "/api/v1/inspections"
    created = await client.post(base, json={"latitude": 19, "longitude": 72})
    assert_error(created, 201)
    path = f'{base}/{created.json()["id"]}'
    review = path + "/remediation"

    async def upload(endpoint, image_type, color):
        stream = BytesIO()
        Image.new("RGB", (160, 160), color).save(stream, "PNG")
        content = stream.getvalue()
        response = await client.post(endpoint + "/images", files={"image": ("label.png", content, "image/png")},
                                     data={"image_type": image_type})
        assert_error(response, 201)
        return response.json()["id"], sha256(content).hexdigest()

    label, label_hash = await upload(path, "LABEL", "white")
    document, document_hash = await upload(path, "EVIDENCE", "blue")
    unrelated = await client.post(base, json={"latitude": 19, "longitude": 72})
    foreign, foreign_hash = await upload(f'{base}/{unrelated.json()["id"]}', "LABEL", "red")

    extraction = ai_client_instance._generate_mock_response("synthetic candidate")
    extraction.declarations[0].source_image_id = label
    extraction.declarations[0].bounding_box = [10, 10, 100, 40]
    monkeypatch.setattr(ai_client_instance, "analyze", AsyncMock(return_value=extraction))
    assert_error(await client.post(path + "/extract"), 200)
    state = (await client.get(path + "/workflow")).json()
    assert_error(await client.patch(path + "/declarations", json={
        "revision": state["revision"], "field": "PRODUCT_NAME", "value": "Synthetic unit"}), 204)

    def fact(key, role, kind, value, source, digest):
        return {**make_fact(key, role, kind, value), "source_id": source, "source_sha256": digest}

    current = (await client.get(review)).json()["binding"]
    supplied = {key: value for key, value in current.items() if key not in {"image_ids", "officer_id"}}
    supplied.update(event_basis="pcr_retail_event", event_date=OBSERVED, jurisdiction="IN-MH")
    facts = [fact("pcr_retail_event", "DOCUMENT", "date", OBSERVED, document, document_hash),
             fact("chapter_ii_applies", "DOCUMENT", "boolean", True, document, document_hash),
             fact("imported", "DOCUMENT", "boolean", True, document, document_hash),
             fact("printed_origin_manufacture_or_assembly", "PACKAGE", "boolean", True, label, label_hash)]

    async def assess(items, **changes):
        return await client.post(review + "/assessments", json={"binding": {**supplied, **changes}, "facts": items})

    assert_error(await assess(facts, product_id=str(uuid4())), 422, "EVIDENCE_WRONG_SUBJECT")
    assert_error(await assess([*facts[:-1], {**facts[-1], "source_id": foreign, "source_sha256": foreign_hash}]),
                 422, "EVIDENCE_WRONG_SUBJECT")
    assert_error(await assess([*facts[:-1], {**facts[-1], "role": "DOCUMENT"}]), 422, "EVIDENCE_WRONG_ROLE_OR_TYPE")
    assert_error(await assess([*facts[:-1], {**facts[-1], "source_sha256": "f" * 64}]), 422, "EVIDENCE_HASH_MISMATCH")
    assert_error(await assess(facts, event_date="2026-10-29"), 422, "EVIDENCE_WRONG_EVENT")
    assert_error(await assess(facts, rulebook_version="older"), 409, "EVIDENCE_STALE")

    created = await assess(facts)
    assert_error(created, 201)
    snapshot_path = review + "/assessments/" + created.json()["id"]
    snapshot = (await client.get(snapshot_path)).json()
    assert snapshot["outcome"] == "INCONCLUSIVE" and not snapshot["stale"]
    rules = {rule["id"]: rule for rule in snapshot["findings"]}
    assert len(rules) == 77
    assert rules["retail-origin"]["state"] == "EVIDENCE_SUPPORTS_REQUIREMENT"
    assert rules["retail-origin"]["citation"]["source_sha256"]
    assert snapshot["sources"][0]["uploader"]
    assert (await client.get(snapshot_path, params={"download": "true"})).json() == snapshot
    assert_error(await assess(facts, jurisdiction="IN-DL"), 422, "EVIDENCE_WRONG_EVENT_OR_JURISDICTION")

    client.cookies.set("officer_session", setup_test_users["user_token"])
    assert_error(await client.get(snapshot_path), 403)
    assert_error(await assess(facts), 403)
    client.cookies.set("officer_session", token)
    revised = await assess([*facts, {**facts[-1], "value": {"kind": "boolean", "value": False}}])
    assert_error(revised, 201)
    assert (await client.get(snapshot_path)).json()["stale"]
    revised_path = review + "/assessments/" + revised.json()["id"]
    contradiction = (await client.get(revised_path)).json()
    assert next(item["state"] for item in contradiction["findings"] if item["id"] == "retail-origin") == "EVIDENCE_CONFLICTING"

    assert_error(await client.post(path + f"/images/{label}/archive", json={"reason": "Improve package evidence"}), 204)
    assert (await client.get(revised_path)).json()["stale"]
    assert_error(await assess(facts), 409, "EVIDENCE_STALE")
    assert_error(await client.post(path + "/assess", json={"revision": current["declaration_revision"]}), 204)
    regular = (await client.get(path + "/workflow")).json()
    assert regular["current_decision_id"] is None
    assert regular["current_assessment_id"] != revised.json()["id"]
    assert_error(await client.post(path + "/decisions", json={
        "revision": regular["revision"], "assessment_id": revised.json()["id"], "outcome": "INCONCLUSIVE"}), 409)
    assert_error(await client.post(path + "/decisions", json={
        "revision": regular["revision"], "assessment_id": regular["current_assessment_id"],
        "outcome": "INCONCLUSIVE"}), 204)
    reviewed = (await client.get(path + "/workflow")).json()
    acknowledgment = {"assessment_id": regular["current_assessment_id"], "decision_id": reviewed["current_decision_id"],
                      "acknowledge_inconclusive": True}
    assert_error(await client.post(path + "/lock", json={**acknowledgment, "decision_id": str(uuid4())}), 409)
    assert_error(await client.post(path + "/lock", json=acknowledgment), 204)
    assert_error(await assess(facts), 409, "Dossier is locked")
    assert_error(await client.get(revised_path), 200)
