from io import BytesIO
import uuid
import pytest
from PIL import Image
from fastapi import HTTPException
from unittest.mock import AsyncMock, patch
from conftest import issue_fixture_session
from app.models import Officer, User
from app.models.inspection import Inspection
from app.services.manufacturer_service import get_or_create_manufacturer
from app.services.workflow import evaluate, reassign, revision_data


@pytest.mark.asyncio
async def test_assigned_dossier_lifecycle(client, db, setup_test_users):
    owner = setup_test_users["officer"]
    other = User(name="Second officer", email=f"{uuid.uuid4()}@example.test", password_hash="unused", role="OFFICER")
    admin = User(name="Audit admin", email=f"{uuid.uuid4()}@example.test", password_hash="unused", role="ADMIN")
    db.add_all([other, admin])
    await db.flush()
    profile = Officer(user_id=other.id)
    db.add(profile)
    await db.commit()

    async def sign_in(account):
        client.cookies.set("officer_session", await issue_fixture_session(db, account.email))

    await sign_in(owner)
    base = "/api/v1/inspections"
    manufacturer = await get_or_create_manufacturer(db, "Workflow manufacturer")
    created = await client.post(base, json={"latitude": 1, "longitude": 2, "manufacturer_id": str(manufacturer.id)})
    assert created.status_code == 201, created.text
    ident = created.json()["id"]
    path = f"{base}/{ident}"

    async def view():
        response = await client.get(path + "/workflow")
        assert response.status_code == 200, response.text
        return response.json()
    async def edit(**values):
        state = await view()
        response = await client.patch(path+"/declarations",json={"revision":state["revision"], **values})
        assert response.status_code == 204, response.text
    assert (await client.post(path+"/lock")).status_code == 409
    assert (await client.patch(path+"/review-status",json={"status":"LOCKED"})).status_code == 409
    state = await view()
    assert len(state["catalogue"]) == 9 and state["fields"].keys() == state["catalogue"].keys()
    assert state["imported"] == "UNKNOWN" and state["fields"]["IMPORTER"]["applicability"] == "UNRESOLVED"
    await edit(field="PRODUCT_NAME", value="Soap")
    await edit(imported="YES")
    await edit(field="IMPORTER",value="Importer name")
    await edit(imported="NO")
    assert (await client.patch(path+"/declarations", json={"revision": (await view())["revision"],
                        "field": "PACKER", "value": "Retired declaration"})).status_code == 422
    state = await view()
    assert state["fields"]["COUNTRY_OF_ORIGIN"]["applicability"] == "NOT_APPLICABLE"
    assert state["fields"]["IMPORTER"]["value"] == "Importer name"
    revision = state["revision"]
    assert (await client.post(path+"/assess",json={"revision":revision})).status_code == 204
    assert (await view())["lock_requirement"] == "DECISION_MISSING"
    assert (await client.post(path+"/lock")).status_code == 409
    assessment = (await view())["assessments"][0]
    assert assessment["revision"] == revision and assessment["result"]["status"] == "INCONCLUSIVE"
    decision = {"revision":revision, "assessment_id":assessment["id"], "outcome":"COMPLIANT"}
    for extra in ({}, {"reason":"OTHER"}):
        assert (await client.post(path+"/decisions",json={**decision, **extra})).status_code == 422
    assert (await client.post(path+"/decisions",json={**decision,"reason":"OTHER","explanation":"Physical review"})).status_code == 204
    await edit(field="MRP", value="₹10")
    assert (await client.post(path+"/decisions",json=decision)).status_code == 409
    assert (await view())["lock_requirement"] == "ASSESSMENT_STALE"
    assert (await client.post(path+"/lock")).status_code == 409
    assert (await client.post(path+"/reassess",json={"revision":revision+1})).status_code == 204
    state = await view()
    assert len(state["assessments"]) == 2 and state["decisions"][0]["assessment_id"] == assessment["id"]
    photo = BytesIO()
    Image.new("RGB", (10, 10)).save(photo, format="JPEG")
    uploaded = await client.post(path + "/images", files={"image": ("label.jpg", photo.getvalue(), "image/jpeg")})
    assert uploaded.status_code == 201
    stale = await view()
    assert stale["assessment_state"] == "STALE"
    assert stale["current_assessment_id"] is stale["current_decision_id"] is None
    assert stale["evidence_revision"] == 1
    assert (await client.post(path + "/reassess", json={"revision": revision+1, "evidence_revision": 0})).status_code == 409
    assert (await client.post(path + "/reassess", json={"revision": revision+1, "evidence_revision": 1})).status_code == 204
    current = await view()
    assessment = next(a for a in current["assessments"] if a["id"] == current["current_assessment_id"])
    assert assessment["result"]["image_ids"] == [uploaded.json()["id"]]
    body = {"revision": revision+1, "evidence_revision": 1, "assessment_id": assessment["id"],
            "expected_sequence": 1, "outcome": "INCONCLUSIVE"}
    assert (await client.post(path + "/decisions", json=body)).status_code == 204
    assert (await client.post(path + "/decisions", json=body)).status_code == 409
    assert (await view())["decisions"][0]["sequence"] == 2
    assert (await view())["decisions"][0]["current"]
    assert (await view())["audit"][-1]["details"]["previous_outcome"] == "COMPLIANT"
    image_path = f"/images/{uploaded.json()['id']}/file"
    assert (await client.get(path + image_path)).status_code == 200
    assert (await client.post(path + "/report")).status_code == 201
    current = await view()
    assert current["lock_requirement"] == "ACKNOWLEDGMENT_REQUIRED"
    assert (await client.post(path+"/lock")).status_code == 409
    assert (await client.post(path+"/lock", json={"acknowledge_inconclusive":True})).status_code == 409
    lock = {"assessment_id":current["current_assessment_id"], "decision_id":current["current_decision_id"],
            "acknowledge_inconclusive":True}
    assert (await client.post(path+"/lock",json=lock)).status_code == 204
    assert [event["event"] for event in (await view())["audit"]][-2:] == ["INCONCLUSIVE_ACKNOWLEDGED", "LOCKED"]
    for method, suffix, payload in [('post','/notice',{'remarks':'denied'}),('post','/report',{}),
                                     ('post','/extract',{}),('patch','/declarations',{'revision':revision+1,'field':'MRP','value':'2'})]:
        assert (await client.request(method,path+suffix,json=payload)).status_code == 409
    assert (await client.patch(path + "/review-status", json={"status": "PENDING"})).status_code == 409
    assert (await client.post(path + "/images", files={"image": ("label.jpg", photo.getvalue(), "image/jpeg")})).status_code == 409
    assert (await client.get(path+"/report/download")).status_code == 200
    await sign_in(other)
    for suffix in ('','/workflow','/evidence','/violations','/notices','/report','/report/download',
                   '/report/download?version=1', '/revisions/1', image_path):
        assert (await client.get(path+suffix)).status_code == 404
    assert all(i['id']!=ident for i in (await client.get(base)).json()['items'])
    assert all(i['inspection_id']!=ident for i in (await client.get(base+'/locations')).json()['items'])
    manufacturer_history = await client.get(f"/api/v1/manufacturers/{manufacturer.id}/history")
    assert manufacturer_history.status_code == 200 and manufacturer_history.json()["items"] == []
    assert (await client.post(base+"/unlock",json={"identifier":ident,"reason":" "})).status_code == 422
    for identifier in (str(uuid.uuid4()), ident, ident):
        result = await client.post(base+"/unlock",json={"identifier":identifier,"reason":"Correction requested"})
        assert result.status_code == 204 and not result.content
    assert (await client.get(path)).status_code == 404
    for method, suffix, payload in [
        ("patch", "/declarations", {"revision": revision + 1, "field": "MRP", "value": "2"}),
        ("post", "/assess", {"revision": revision + 1}),
        ("post", "/reassess", {"revision": revision + 1}),
        ("post", "/decisions", decision),
        ("post", "/lock", {}),
    ]:
        assert (await client.request(method, path + suffix, json=payload)).status_code == 404
    transfer = {"officer_id": str(profile.id), "reason": "Territorial transfer"}
    assert (await client.post(path + "/reassign", json=transfer)).status_code == 403
    await sign_in(owner)
    assert (await client.post(path + "/reassign", json=transfer)).status_code == 403
    assert (await view())["locked"]
    assert (await client.post(base + "/unlock", json={"identifier": ident, "reason": "Correction requested"})).status_code == 204
    state = await view()
    assert not state["locked"] and [e["event"] for e in state["audit"]].count("UNLOCKED") == 1
    row = await db.get(Inspection, uuid.UUID(ident))
    assert row.officer_id == setup_test_users["officer_profile"].id
    with pytest.raises(HTTPException) as denied:
        await reassign(db, row, profile.id, owner, "Territorial transfer")
    assert denied.value.status_code == 403
    second_photo = BytesIO()
    Image.new("RGB", (11, 10)).save(second_photo, format="JPEG")
    assert (await client.post(path + "/images", files={"image": ("new.jpg", second_photo.getvalue(), "image/jpeg")})).status_code == 201
    assert (await view())["current_decision_id"] is None
    await sign_in(admin)
    assert (await client.post(path + "/reassign", json={**transfer, "reason": " "})).status_code == 422
    assert (await client.post(path + "/reassign", json={**transfer, "officer_id": str(uuid.uuid4())})).status_code == 422
    target_id = profile.id
    with pytest.raises(RuntimeError), patch("app.services.workflow.create_audit_log", AsyncMock(side_effect=RuntimeError("audit failed"))):
        async with db.begin_nested():
            await reassign(db, row, target_id, admin, "Rollback test")
    await db.refresh(row)
    assert row.officer_id == setup_test_users["officer_profile"].id
    assert (await client.post(path + "/reassign", json=transfer)).status_code == 204
    await sign_in(owner)
    assert (await client.get(path)).status_code == 404
    assert (await client.patch(path + "/declarations", json={
        "revision": revision + 1, "field": "MRP", "value": "50",
    })).status_code == 404
    await sign_in(other)
    state = await view()
    assert state["decisions"][0]["officer_id"] == str(setup_test_users["officer_profile"].id)
    assert any(e["event"]=="REASSIGNED" for e in state["audit"])
    historical = await client.get(path + "/revisions/1")
    assert historical.status_code == 200
    assert historical.json()["fields"]["PRODUCT_NAME"]["value"] == "Soap"
    assert historical.json()["actor"] == str(owner.id)
    await edit(field="NET_QUANTITY",value="200 g")


def test_legal_review_flags_follow_inspection_date():
    from datetime import date, datetime, timezone

    data = revision_data(None)
    data["imported"] = "YES"
    data["ocr"] = {"product": {"product_category": "COSMETIC"}}
    before = evaluate(data, date(2026, 5, 29))
    assert not any(f["field"] == "Import labelling stage" for f in before["findings"])
    may = evaluate(data, date(2026, 6, 1))
    assert any("418(E)" in (f.get("reference") or "") for f in may["findings"])
    assert not any("826(E)" in (f.get("reference") or "") for f in may["findings"])
    after = evaluate(data, datetime(2026, 9, 20, 20, tzinfo=timezone.utc))
    assert any("826(E)" in (f.get("reference") or "") for f in after["findings"])
    october = evaluate(data, date(2026, 10, 8))
    assert any("8 October 2026" in (f.get("reference") or "") for f in october["findings"])
    november = evaluate(data, date(2026, 11, 25))
    assert any("49/2026-Customs" in (f.get("reference") or "") for f in november["findings"])
    assert november["status"] == "INCONCLUSIVE"


def test_unknown_toothpaste_category_still_requests_marking_review():
    from datetime import date

    data = revision_data(None)
    data["ocr"]["product"] = {"product_name": "Mint toothpaste", "product_category": "UNKNOWN"}
    result = evaluate(data, date(2026, 9, 21))
    assert result["status"] == "INCONCLUSIVE"
    assert any(f["finding"] == "COSMETIC_MARKING_REVIEW" for f in result["findings"])
    assert next(f for f in result["findings"] if f["field"] == "EXPIRY_DATE")["kind"] == "EVIDENCE_REVIEW"
    assert next(f for f in result["findings"] if f["field"] == "MRP")["finding"] == "APPLICABILITY_UNRESOLVED"


@pytest.mark.asyncio
async def test_provisional_cutover_preserves_legacy_assessment(client, db, setup_test_users):
    from app.models.workflow import Assessment
    from app.services.legal_ruleset import BUNDLED_VERSION, activate_ruleset
    from app.services.provisional_review import SHA256, VERSION

    client.cookies.set("officer_session", setup_test_users["officer_token"])
    base = "/api/v1/inspections"
    created = await client.post(base, json={"latitude": 0, "longitude": 76})
    path = f"{base}/{created.json()['id']}"
    response = await client.post(path + "/assess", json={"revision": 0, "evidence_revision": 0})
    assert response.status_code == 204, response.text
    workflow = (await client.get(path + "/workflow")).json()
    old_id = uuid.UUID(workflow["current_assessment_id"])
    old = await db.get(Assessment, old_id)
    assert old.legal_version == BUNDLED_VERSION
    old_result = old.result

    assert await activate_ruleset(db, VERSION)
    await db.commit()
    workflow = (await client.get(path + "/workflow")).json()
    assert workflow["assessment_state"] == "STALE"
    response = await client.post(path + "/reassess", json={
        "revision": workflow["revision"], "evidence_revision": 0,
    })
    assert response.status_code == 204, response.text
    workflow = (await client.get(path + "/workflow")).json()
    draft = await db.get(Assessment, uuid.UUID(workflow["current_assessment_id"]))
    assert draft.legal_version == VERSION
    assert draft.result["status"] == "INCONCLUSIVE"
    assert draft.result["catalogue_sha256"] == SHA256
    assert all(f["provision_id"].startswith("P6-DUTY-") for f in draft.result["findings"])
    await db.refresh(old)
    assert old.result == old_result


@pytest.mark.asyncio
async def test_completed_dossier_grouped_corrections_and_read_projections(client, db, setup_test_users):
    from app.services.workflow import FIELDS, record_revision

    actor = setup_test_users["officer"]
    client.cookies.set("officer_session", setup_test_users["officer_token"])
    base = "/api/v1/inspections"
    created = await client.post(base, json={"latitude": 0, "longitude": 76})
    identifier = created.json()["id"]
    path = f"{base}/{identifier}"
    row = await db.get(Inspection, uuid.UUID(identifier))
    row.processing_status = "COMPLETED"
    row.product_name_ai = "xiaomi Type-C Earphones 1"
    row.product_category_ai = "HOUSEHOLD"
    row.signals = ["keyword:floor", "keyword:model", "decl:PRODUCT_NAME"]
    original_ocr = {
        "evidence_revision": 0,
        "declarations": [{"field_name": "MANUFACTURER", "raw_value": "Printed manufacturer",
                          "source_image_id": str(uuid.uuid4()), "bounding_box": [1, 2, 30, 40]}],
        "raw_ocr_blocks": [{"text": "Printed manufacturer"}],
    }
    await record_revision(db, row, actor, {**revision_data(None), "ocr": original_ocr}, "OCR_TEST_FIXTURE", {})
    await db.commit()

    async def workflow():
        response = await client.get(path + "/workflow")
        assert response.status_code == 200, response.text
        return response.json()

    listed = (await client.get(base)).json()["items"]
    projected = next(item for item in listed if item["id"] == identifier)
    assert projected["manufacturer_name"] == "Printed manufacturer"
    assert projected["manufacturer_source"] == "OCR"
    assert projected["product_category_ai"] == "ELECTRONICS"
    assert (await client.get(path)).json()["product_category_ai"] == "ELECTRONICS"

    assert (await client.post(path + "/assess", json={"revision": 1, "evidence_revision": 0})).status_code == 204
    assessment = (await workflow())["current_assessment_id"]
    assert (await client.post(path + "/decisions", json={
        "revision": 1, "assessment_id": assessment, "outcome": "COMPLIANT",
        "reason": "OTHER", "explanation": "Independent review",
    })).status_code == 204

    changes = {field: {"value": f"Officer value for {field}"} for field in FIELDS}
    payload = {"revision": 1, "evidence_revision": 0, "imported": "YES", "fields": changes}
    rejected = await client.patch(path + "/declarations", json={**payload, "fields": {
        "MANUFACTURER": changes["MANUFACTURER"], "PACKER": {"value": "retired"},
    }})
    assert rejected.status_code == 422
    assert (await workflow())["revision"] == 1
    assert (await client.patch(path + "/declarations", json=payload)).status_code == 204
    state = await workflow()
    assert state["revision"] == 2 and state["assessment_state"] == "STALE"
    assert not state["current_decision_id"] and len(state["assessments"]) == 1
    assert all(state["fields"][field]["value"] == change["value"] for field, change in changes.items())
    archived = (await client.get(path + "/revisions/1")).json()
    updated = (await client.get(path + "/revisions/2")).json()
    assert archived["snapshot"]["ocr"] == updated["snapshot"]["ocr"] == original_ocr
    assert updated["actor"] == str(actor.id)
    event = state["audit"][-1]
    assert event["details"]["previous"]["MANUFACTURER"]["value"] == "Printed manufacturer"
    assert event["details"]["new"]["MANUFACTURER"]["value"] == changes["MANUFACTURER"]["value"]

    locations = (await client.get(base + "/locations")).json()["items"]
    marker = next(item for item in locations if item["inspection_id"] == identifier)
    assert marker["latitude"] == 0
    assert marker["manufacturer"] == changes["MANUFACTURER"]["value"]
    assert marker["manufacturer_source"] == "OFFICER"
    counts = await client.get(base + "/summary")
    assert counts.status_code == 200, counts.text
    assert counts.json()["states"]["STALE"] == 1
    assert counts.json()["decisions"] == {}
    assert counts.json()["dossiers_with_history"] == 1
    report = (await client.get(path + "/report/download")).text
    assert "System assessment: Stale" in report and "Historical officer decision: COMPLIANT" in report
