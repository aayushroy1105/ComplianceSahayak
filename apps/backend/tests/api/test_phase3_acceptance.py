"""Run the lifecycle with PostgreSQL and opt into a real OCR stack with PHASE3_LIVE_AI_URL."""
from io import BytesIO
import os
from pathlib import Path
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

from PIL import Image
import pytest
from sqlalchemy import select

from app.api.routes.inspections import ai_client_instance
from app.clients.ai_client import AIServiceClient
from conftest import issue_fixture_session
from app.models import Officer, User
from app.models.audit_log import AuditLog
from app.models.inspection import Inspection
from app.models.inspection_image import InspectionImage
from app.models.manufacturer import Manufacturer
from app.models.workflow import Assessment, DeclarationRevision, OfficerDecision
from app.services import workflow


ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.asyncio
async def test_officer_dossier_acceptance(client, db, monkeypatch):
    accounts = {}
    for key, role in (("admin", "ADMIN"), ("A", "OFFICER"), ("B", "OFFICER"), ("other", "OFFICER")):
        user = User(name=f"Acceptance {key}", email=f"{uuid4()}@example.test", role=role, password_hash="unused")
        db.add(user)
        await db.flush()
        profile = Officer(user_id=user.id)
        db.add(profile)
        await db.flush()
        accounts[key] = user, profile
    manufacturer = Manufacturer(name="Acceptance manufacturer", normalized_name=f"acceptance-{uuid4()}")
    db.add(manufacturer)
    await db.commit()

    async def login(key):
        client.cookies.set("officer_session", await issue_fixture_session(db, accounts[key][0].email))

    base = "/api/v1/inspections"
    await login("admin")
    created = await client.post(base, json={"latitude": 20, "longitude": 73, "manufacturer_id": str(manufacturer.id)})
    assert created.status_code == 201
    identifier = created.json()["id"]
    path = f"{base}/{identifier}"
    manufacturer_history = f"/api/v1/manufacturers/{manufacturer.id}/history"

    async def verify_projections(assessment_state, decision, historical):
        for endpoint, key in ((base, "id"), (base + "/locations", "inspection_id"), (manufacturer_history, "id")):
            response = await client.get(endpoint)
            row = next(item for item in response.json()["items"] if item[key] == identifier)
            assert (row["assessment_state"], row["current_officer_decision"], row["historical_officer_decisions"]) == (
                assessment_state, decision, historical)
        analytics = (await client.get("/api/v1/analytics/repeat-offenders")).json()
        summary = next(item for item in analytics["offenders"] if item["manufacturer_id"] == str(manufacturer.id))
        assert summary["inspections_with_current_decision"] == int(decision is not None)
        assert summary["inspections_with_historical_decisions"] == int(historical > 0)

    assert (await client.post(path + "/reassign", json={
        "officer_id": str(accounts["A"][1].id), "reason": "Initial field assignment",
    })).status_code == 204
    await login("other")
    assert (await client.get(path)).status_code == 404
    assert all(i["inspection_id"] != identifier for i in (await client.get(base + "/locations")).json()["items"])
    assert (await client.get(manufacturer_history)).json()["items"] == []

    await login("A")
    live_url = os.getenv("PHASE3_LIVE_AI_URL")
    photo = Path(os.getenv("PHASE3_PHOTO", str(ROOT / "tests/fixtures/sample_package.jpg")))
    assert photo.is_file()
    original_bytes = photo.read_bytes()
    files = {"image": ("package.jpg", original_bytes, "image/jpeg")}
    uploaded = await client.post(path + "/images", files=files, data={"image_type": "BACK"})
    assert uploaded.status_code == 201, uploaded.text
    first_id = uploaded.json()["id"]
    for officer, denied in (("admin", 403), ("B", 404), ("other", 404)):
        await login(officer)
        for endpoint, body in (("/assess", {"revision": 0}), ("/reassess", {"revision": 0}),
                               ("/decisions", {"revision": 0, "assessment_id": str(uuid4()), "outcome": "INCONCLUSIVE"}),
                               ("/lock", {}), ("/extract", {}), ("/analyze", {}),
                               ("/report", {}), ("/notice", {"remarks": "Denied"}),
                               (f"/images/{first_id}/archive", {"reason": "Denied"})):
            assert (await client.post(path + endpoint, json=body)).status_code == denied
        assert (await client.post(path + "/images", files=files)).status_code == denied
        assert (await client.post(path + f"/images/{first_id}/replace", files=files,
                                  data={"reason": "Denied"})).status_code == denied
        assert (await client.patch(path + "/declarations", json={"revision": 0, "imported": "YES"})).status_code == denied
        assert (await client.patch(path + "/review-status", json={"status": "LOCKED"})).status_code == denied
        assert (await client.get(path + f"/images/{first_id}/file")).status_code == (200 if officer == "admin" else 404)
    await login("A")
    assert uploaded.json()["added_revision"] == 1
    assert uploaded.json()["uploaded_by"] == str(accounts["A"][0].id)
    assert (await client.post(path + "/images", files=files)).status_code == 409
    assert (await client.get(path + f"/images/{first_id}/file")).content == original_bytes

    if live_url:
        extract = AIServiceClient(base_url=live_url, mock_mode=False, max_retries=0, read_timeout=180).analyze
    else:
        fixture = ai_client_instance._generate_mock_response("acceptance")
        fixture.declarations[0].source_image_id = first_id
        fixture.declarations[0].bounding_box = [10, 10, 100, 40]
        fixture.raw_ocr_blocks = [{"text": "MRP Rs. 125", "source_image_id": first_id,
                                   "bbox": [10, 10, 100, 40], "confidence": 0.96}]
        extract = AsyncMock(return_value=fixture)
    monkeypatch.setattr(ai_client_instance, "analyze", extract)
    response = await client.post(path + "/extract")
    assert response.status_code == 200, response.text
    evidence = response.json()
    assert any(d["source_image_id"] == first_id and d["bounding_box"] and d["confidence"] > 0
               for d in evidence["declarations"])

    async def state():
        reply = await client.get(path + "/workflow")
        assert reply.status_code == 200, reply.text
        return reply.json()

    extraction_revision = (await state())["revision"]
    failed = ai_client_instance._generate_mock_response("timeout").model_copy(update={
        "declarations": [], "evidence": [], "extraction_outcome": "FAILED", "review_reason": "OCR_UNCERTAIN",
    })
    monkeypatch.setattr(ai_client_instance, "analyze", AsyncMock(return_value=failed))
    assert (await client.post(path + "/extract")).status_code == 502
    assert (await client.get(path)).json()["declarations"] == evidence["declarations"]
    monkeypatch.setattr(ai_client_instance, "analyze", extract)

    async def edit(**values):
        current = await state()
        result = await client.patch(path + "/declarations", json={
            "revision": current["revision"], "evidence_revision": current["evidence_revision"], **values,
        })
        assert result.status_code == 204, result.text

    await edit(imported="YES")
    values = {
        "PRODUCT_NAME": "Officer verified snack", "MANUFACTURER": "Declared manufacturer",
        "IMPORTER": "Declared importer", "NET_QUANTITY": "440 g", "MRP": "INR 125",
        "MANUFACTURING_DATE": "2026-06", "EXPIRY_DATE": "2026-11", "COUNTRY_OF_ORIGIN": "India",
        "CONSUMER_CARE": "0120-2400286",
    }
    for field, value in values.items():
        applicability = {"applicability": "APPLICABLE"} if field.endswith("_DATE") else {}
        await edit(field=field, value=value, **applicability)
    await edit(imported="NO")
    assert (await state())["fields"]["IMPORTER"]["applicability"] == "NOT_APPLICABLE"
    await edit(imported="UNKNOWN")
    assert (await state())["fields"]["COUNTRY_OF_ORIGIN"]["applicability"] == "UNRESOLVED"
    await edit(imported="YES")
    assert (await client.post(path + "/extract")).status_code == 200
    corrected = await state()
    assert all(corrected["fields"][field]["value"] == value for field, value in values.items())

    async def decide_and_lock(action, must_decide=True):
        before = await state()
        response = await client.post(path + action, json={
            "revision": before["revision"], "evidence_revision": before["evidence_revision"],
        })
        assert response.status_code == 204, response.text
        current = await state()
        assessment = next(a for a in current["assessments"] if a["state"] == "CURRENT")
        assert assessment["revision"] == current["revision"]
        assert assessment["evidence_revision"] == current["evidence_revision"]
        assert assessment["result"]["legal_version"] and assessment["result"]["status"] == "INCONCLUSIVE"
        assert all(f["source"] for f in assessment["result"]["findings"] if f.get("reference"))
        assert (await client.post(path + "/lock")).status_code == 409
        body = {"revision": current["revision"], "evidence_revision": current["evidence_revision"],
                "assessment_id": current["current_assessment_id"], "outcome": "COMPLIANT"}
        if must_decide:
            assert (await client.post(path + "/decisions", json=body)).status_code == 422
            assert (await client.post(path + "/decisions", json={**body, "reason": "OTHER"})).status_code == 422
        assert (await client.post(path + "/decisions", json={**body, "reason": "OTHER",
                                                            "explanation": "Reviewed the package evidence"})).status_code == 204
        current = await state()
        assert (await client.post(path + "/lock", json={"acknowledge_inconclusive": True})).status_code == 409
        payload = {"assessment_id": current["current_assessment_id"], "decision_id": current["current_decision_id"],
                   "acknowledge_inconclusive": True}
        assert (await client.post(path + "/lock", json=payload)).status_code == 204
        return current

    first_lock = await decide_and_lock("/assess")
    await verify_projections("CURRENT", "COMPLIANT", 0)
    source_path = f"{path}/images/{first_id}"
    for endpoint, body in (("/extract", {}), ("/report", {}), ("/notice", {"remarks": "fixture"}),
                           (f"/images/{first_id}/archive", {"reason": "fixture"})):
        assert (await client.post(path + endpoint, json=body)).status_code == 409
    assert (await client.post(source_path + "/replace", files=files, data={"reason": "fixture"})).status_code == 409
    assert (await client.post(path + "/images", files=files)).status_code == 409
    assert (await client.patch(path + "/declarations", json={"revision": first_lock["revision"], "field": "MRP",
                                                             "value": "10"})).status_code == 409
    assert (await client.patch(path + "/review-status", json={"status": "REVIEWED"})).status_code == 409
    for endpoint, body in (("/assess", {"revision": first_lock["revision"]}),
                           ("/reassess", {"revision": first_lock["revision"]}),
                           ("/decisions", {"revision": first_lock["revision"],
                                           "assessment_id": first_lock["current_assessment_id"],
                                           "outcome": "INCONCLUSIVE"})):
        assert (await client.post(path + endpoint, json=body)).status_code == 409

    await login("other")
    unlock = await client.post(base + "/unlock", json={"identifier": identifier, "reason": "Evidence correction"})
    assert unlock.status_code == 204 and not unlock.content
    assert (await client.get(source_path + "/file")).status_code == 404
    assert (await client.get(path + "/report/download")).status_code == 404
    await login("A")
    assert (await state())["locked"]
    assert (await client.post(base + "/unlock", json={"identifier": identifier, "reason": "Evidence correction"})).status_code == 204
    assert not (await state())["locked"]
    changed = BytesIO()
    with Image.open(BytesIO(original_bytes)) as image:
        image.convert("RGB").resize((640, 640)).save(changed, format="JPEG")
    replacement_files = {"image": ("corrected.jpg", changed.getvalue(), "image/jpeg")}
    assert (await client.post(source_path + "/replace", files=replacement_files, data={"reason": " "})).status_code == 422
    assert (await client.post(source_path + "/replace", files=files, data={"reason": "Duplicate"})).status_code == 409
    assert (await state())["evidence_revision"] == 1
    assert (await client.get(source_path + "/file")).content == original_bytes
    replaced = await client.post(source_path + "/replace", files=replacement_files,
                                 data={"reason": "Replace incorrect angle"})
    assert replaced.status_code == 201, replaced.text
    second_id = replaced.json()["id"]
    stale = await state()
    assert stale["evidence_revision"] == 2 and stale["assessment_state"] == "STALE"
    assert stale["current_assessment_id"] is stale["current_decision_id"] is None
    await verify_projections("STALE", None, 1)
    assert (await client.post(path + "/lock")).status_code == 409
    assert (await client.get(source_path + "/file")).content == original_bytes
    assert (await client.post(path + f"/images/{second_id}/archive", json={"reason": "Duplicate subject"})).status_code == 204
    assert (await client.post(path + f"/images/{second_id}/archive", json={"reason": "Repeat"})).status_code == 409
    detail = (await client.get(path)).json()
    assert not detail["images"] and len(detail["archived_images"]) == 2
    assert (await client.post(path + "/extract")).status_code == 400

    await login("admin")
    assert (await client.post(path + "/reassign", json={
        "officer_id": str(accounts["B"][1].id), "reason": "Shift handover",
    })).status_code == 204
    await login("A")
    assert (await client.get(path + f"/revisions/{extraction_revision}")).status_code == 404
    assert (await client.get(source_path + "/file")).status_code == 404
    await login("B")
    archive = (await client.get(path + f"/revisions/{extraction_revision}")).json()["snapshot"]
    assert any(block["source_image_id"] == first_id for block in archive["ocr"]["raw_ocr_blocks"])
    assert (await client.get(source_path + "/file")).content == original_bytes
    assert (await client.post(path + "/images", files=files)).status_code == 201
    final = await decide_and_lock("/reassess", must_decide=False)
    await verify_projections("CURRENT", "COMPLIANT", 1)
    report = await client.get(path + "/report/download")
    assert "Officer decision: COMPLIANT" in report.text and "System assessment: INCONCLUSIVE" in report.text
    assert "Historical officer decision: COMPLIANT" in report.text

    dossier = await db.get(Inspection, UUID(identifier))
    assert dossier.officer_id == accounts["B"][1].id and dossier.review_status == "LOCKED"
    images = (await db.scalars(select(InspectionImage).where(InspectionImage.inspection_id == dossier.id))).all()
    assert [i.archived_revision for i in sorted(images, key=lambda i: i.added_revision)] == [2, 3, None]
    latest_decision = await db.get(OfficerDecision, UUID(final["current_decision_id"]))
    latest_assessment = await db.get(Assessment, latest_decision.assessment_id)
    latest_revision = await db.get(DeclarationRevision, latest_assessment.revision_id)
    assert latest_decision.officer_id == accounts["B"][1].id
    assert latest_revision.number == final["revision"] and latest_assessment.evidence_revision == 4
    assert len(latest_assessment.result["image_ids"]) == 1
    assert latest_assessment.result["ocr_evidence_revision"] == 1
    assert latest_assessment.result["ocr_used"] is False
    assert latest_revision.data["ocr"]["raw_ocr_blocks"]  # Original provenance remains in the revision.
    audit = (await db.scalars(select(AuditLog).where(AuditLog.inspection_id == dossier.id)
                              .order_by(AuditLog.mutation_order))).all()
    assert [event.action for event in audit][-2:] == ["INCONCLUSIVE_ACKNOWLEDGED", "LOCKED"]
    assert audit[-1].metadata_col["decision_id"] == str(latest_decision.id)
    assert any(event.action == "IMAGE_REPLACED" and event.metadata_col["previous_image_id"] == first_id for event in audit)
    limited = (await client.get(path + "/workflow", params={"audit_limit": 2})).json()
    assert [event["order"] for event in limited["audit"]] == [event.mutation_order for event in audit[-2:]]
    previous = (await client.get(path + "/workflow/audit", params={"before": limited["audit_before"], "limit": 2})).json()
    assert [event["order"] for event in previous["items"]] == [event.mutation_order for event in audit[-4:-2]]
    await login("A")
    assert (await client.get(path + "/workflow/audit", params={"before": limited["audit_before"]})).status_code == 404


@pytest.mark.asyncio
async def test_conclusive_lock_and_admin_unlock_denial(client, db, setup_test_users, monkeypatch):
    original = workflow.evaluate
    monkeypatch.setattr(workflow, "evaluate", lambda *args: {**original(*args), "status": "COMPLIANT"})
    base = "/api/v1/inspections"
    client.cookies.set("officer_session", setup_test_users["officer_token"])
    path = base + "/" + (await client.post(base, json={})).json()["id"]
    assert (await client.post(path + "/assess", json={"revision": 0})).status_code == 204
    state = (await client.get(path + "/workflow")).json()
    assert (await client.post(path + "/decisions", json={
        "revision": state["revision"], "assessment_id": state["current_assessment_id"], "outcome": "COMPLIANT",
    })).status_code == 204
    current = (await client.get(path + "/workflow")).json()
    assessment = await db.get(Assessment, UUID(current["current_assessment_id"]))
    original_result = assessment.result
    assessment.result = {**original_result, "image_ids": [str(uuid4())]}
    await db.commit()
    assert (await client.post(path + "/lock")).status_code == 409
    assert (await client.patch(path + "/review-status", json={"status": "LOCKED"})).status_code == 409
    invalid = (await client.get(path + "/workflow")).json()
    assert not invalid["locked"] and invalid["audit"] == current["audit"]
    assessment.result = original_result
    await db.commit()
    assert (await client.post(path + "/lock")).status_code == 204
    admin = User(email=f"{uuid4()}@example.test", name="Admin", role="ADMIN", password_hash="unused")
    db.add(admin)
    await db.commit()
    client.cookies.set("officer_session", await issue_fixture_session(db, admin.email))
    request = {"identifier": path.split("/")[-1], "reason": "Verify assigned-officer policy"}
    assert (await client.post(base + "/unlock", json=request)).status_code == 403
    db.add(Officer(user_id=admin.id))
    await db.commit()
    await db.refresh(admin, ["officer_profile"])
    unlocked = await client.post(base + "/unlock", json=request)
    assert unlocked.status_code == 403
    client.cookies.set("officer_session", setup_test_users["officer_token"])
    assert (await client.get(path + "/workflow")).json()["locked"]


@pytest.mark.asyncio
async def test_retired_declaration_is_available_only_in_original_history(client, db, setup_test_users):
    client.cookies.set("officer_session", setup_test_users["officer_token"])
    base = "/api/v1/inspections"
    created = await client.post(base, json={})
    identifier = UUID(created.json()["id"])
    path = f"{base}/{identifier}"
    db.add(DeclarationRevision(inspection_id=identifier, number=1, data={
        "imported": "UNKNOWN", "applicability": {"PACKER": "APPLICABLE"},
        "overrides": {"PACKER": "Previous officer entry"}, "ocr": {},
    }))
    await db.commit()
    assert "PACKER" not in (await client.get(path + "/workflow")).json()["fields"]
    assert (await client.patch(path + "/declarations", json={
        "revision": 1, "field": "PRODUCT_NAME", "value": "Current label",
    })).status_code == 204
    old = (await client.get(path + "/revisions/1")).json()
    assert old["fields"]["PACKER"]["value"] == "Previous officer entry"
    new = (await client.get(path + "/revisions/2")).json()
    assert "PACKER" not in new["fields"] and "PACKER" not in new["snapshot"]["overrides"]
