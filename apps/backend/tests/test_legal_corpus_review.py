"""Backend integration against a disposable restore of the accepted corpus."""

from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
from uuid import UUID, uuid4

from PIL import Image
import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import settings
from conftest import issue_fixture_session
from app.models import Officer, User, legal_corpus as corpus
from app.models.remediation import RemediationAssessment
from app.models.violation import Violation
from app.models.workflow import LegalRuleset
from app.services import legal_corpus_import as importer
from app.services.legal_source_store import LegalSourceStore
from test_remediation_review import OBSERVED, assert_error, make_fact


PREFIX = "/api/v1/inspections"
RELEASES = PREFIX + "/remediation/releases"
RELEASE = "900b1047-c3e9-5292-bc96-d59589f7eaa1"
DIGEST = importer.ACCEPTED
PIN = {"release_id": RELEASE, "sha256": DIGEST}


@pytest.fixture
async def corpus_store(db, monkeypatch):
    path = os.getenv("PASS3_CORPUS_STORE")
    if not path or not settings.REMEDIATION_REVIEW_ENABLED:
        pytest.skip("Requires the explicit disposable Pass 3 corpus restore")
    assert settings.POSTGRES_SERVER == "127.0.0.1" and settings.POSTGRES_PORT >= 49152
    identity = (await db.execute(text("""
        SELECT current_database(), inet_server_port(), shobj_description(oid, 'pg_database')
        FROM pg_database WHERE datname = current_database()
    """))).one()
    assert tuple(identity) == (settings.POSTGRES_DB, settings.POSTGRES_PORT, "ComplianceSahayak disposable Pass 3")
    assert settings.POSTGRES_DB.startswith("corpus_pass3_")
    monkeypatch.setenv("COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE", path)
    return Path(path)


def login(client, token):
    client.cookies.set("officer_session", token)


async def image(client, dossier, role, color):
    stream = BytesIO()
    Image.new("RGB", (160, 160), color).save(stream, "PNG")
    content = stream.getvalue()
    reply = await client.post(dossier + "/images", data={"image_type": role},
                              files={"image": ("synthetic.png", content, "image/png")})
    assert_error(reply, 201)
    return reply.json()["id"], sha256(content).hexdigest()


async def dossier_input(client, token):
    login(client, token)
    created = await client.post(PREFIX, json={"latitude": 19, "longitude": 72})
    assert_error(created, 201)
    dossier = f'{PREFIX}/{created.json()["id"]}'
    document = await image(client, dossier, "EVIDENCE", "blue")
    label = await image(client, dossier, "LABEL", "white")
    review = dossier + "/remediation"
    ctx = (await client.get(review)).json()

    def observed(key, role, kind, value, source):
        return {**make_fact(key, role, kind, value), "source_id": source[0], "source_sha256": source[1]}

    body = {
        "binding": {**ctx["binding"], "event_basis": "pcr_retail_event", "event_date": OBSERVED, "jurisdiction": "IN-MH"},
        "facts": [
            observed("pcr_retail_event", "DOCUMENT", "date", OBSERVED, document),
            observed("chapter_ii_applies", "DOCUMENT", "boolean", True, document),
            observed("imported", "DOCUMENT", "boolean", True, document),
            observed("printed_origin_manufacture_or_assembly", "PACKAGE", "boolean", True, label),
        ],
        "dossier_generation": ctx["dossier_generation"],
        "corpus_release": PIN,
    }
    return dossier, review, body, label


@pytest.mark.asyncio
async def test_research_reads_and_source_integrity(client, setup_test_users, corpus_store, tmp_path, monkeypatch):
    login(client, setup_test_users["user_token"])
    assert_error(await client.get(RELEASES), 403)
    login(client, setup_test_users["officer_token"])
    reply = await client.get(RELEASES, params={"limit": 1})
    assert_error(reply, 200)
    assert reply.json()["items"][0]["availability"] == "VERIFIED"
    assert reply.json()["items"][0]["sha256"] == DIGEST
    base = RELEASES + "/" + RELEASE
    data = (await client.get(base)).json()
    assert data["counts"]["provisions"] == 181  # Keep the package summary contract.
    assert data["record_counts"] == reply.json()["items"][0]["record_counts"] == importer.EXPECTED
    assert data["qualified_legal_approval"] == "PENDING" and data["qualified_legal_approvals"] == 0
    assert data["executable_predicates"] == 0 and data["activation_supported"] is False
    assert_error(await client.get(RELEASES + "/" + str(uuid4())), 404, "CORPUS_RELEASE_NOT_FOUND")
    provision = (await client.get(base + "/records/provision/PROV-0142")).json()
    assert provision["release_id"] == RELEASE and provision["original"]["exact_extracted_legal_wording"]
    assert any(edge["relation"] == "DIRECT_CITATION" for edge in provision["relationships"])
    for kind, count in (("source", 41), ("page", 196), ("provision", 181), ("obligation", 23), ("amendment", 19),
                        ("exemption", 11), ("evidence", 23), ("hindi", 36), ("question", 6), ("quarantine", 79),
                        ("overlay", 79)):
        page = (await client.get(base + "/records/" + kind, params={"limit": 1})).json()
        assert (page["total"], page["next_offset"], len(page["items"])) == (count, 1, 1)
        assert page["items"][0]["release_id"] == RELEASE
    question = (await client.get(base + "/records/question/UQ-001")).json()
    assert question["normalized"]["status"] == "OPEN"
    assert "repository_path" not in json.dumps(question)
    assert {item["role"] for item in question["artifacts"]} == {"SUPPLEMENTAL_SOURCE"}
    assert (await client.get(base + "/records/overlay/rule26g-link:OBL-017")).json()["normalized"]["applied"] is False
    pdf = await client.get(base + "/sources/SRC-027/pdf")
    assert_error(pdf, 200)
    assert pdf.headers["content-type"] == "application/pdf"
    checksum = sha256(pdf.content).hexdigest()
    source = (await client.get(base + "/records/source/SRC-027")).json()
    assert source["artifacts"] == [{"role": "PDF", "sha256": checksum}]
    copied = shutil.copytree(corpus_store, tmp_path / "corruption")
    monkeypatch.setenv("COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE", str(copied))
    (copied / checksum).write_bytes(b"corrupt synthetic copy")
    assert_error(await client.get(base + "/sources/SRC-027/pdf"), 409, "CORPUS_INTEGRITY_FAILURE")
    (copied / checksum).unlink()
    assert_error(await client.get(base + "/records/provision/PROV-0142"), 409, "CORPUS_INTEGRITY_FAILURE")


async def append_synthetic_release(db, artifact_root, *, validation_status=None, incomplete=False, altered=False):
    downloads = importer.ROOT / "local/legal-sources"
    package = downloads / "ComplianceSahayak_Legal_Rulebook_Package"
    manifest, outputs, originals, supplemental = importer.verify_inputs(
        downloads / "ComplianceSahayak_Legal_Rulebook_Import_Staging_Pass1_1",
        package, downloads / (package.name + "_CLEAN.zip"), importer.ROOT)
    outputs["README.md"] += uuid4().bytes
    manifest["output_sha256"]["README.md"] = importer.digest(outputs["README.md"])
    del manifest["release_sha256"]
    manifest["release_sha256"] = importer.digest(importer.canonical(manifest))
    outputs["release_manifest.json"] = importer.canonical(manifest)
    release, objects, tables, _ = importer.materialize(manifest, outputs, originals, supplemental)
    if validation_status:
        release["validation"]["status"] = validation_status
    if altered:
        release["manifest"]["format"] = importer.FORMAT
        release["manifest"]["synthetic_alteration"] = True
    for checksum, content in objects.items():
        LegalSourceStore(artifact_root).put(checksum, content)
    await db.execute(pg_insert(corpus.artifact).on_conflict_do_nothing(),
                     [{"sha256": key, "byte_count": len(data)} for key, data in objects.items()])
    for table, rows in tables.items():
        if not incomplete or table is not corpus.record_artifact:
            await db.execute(insert(table), [{**row, "release_id": release["id"]} for row in rows])
    await db.execute(insert(corpus.release), {**release, "imported_by": "synthetic-pass3"})
    return {"release_id": str(release["id"]), "sha256": release["sha256"]}


@pytest.mark.asyncio
async def test_pin_selection_rejects_invalid_releases_and_retains_history(client, db, setup_test_users, corpus_store, tmp_path, monkeypatch):
    officer = setup_test_users["officer_token"]
    dossier, review, body, _ = await dossier_input(client, officer)
    active_version = await db.scalar(select(LegalRuleset.version))
    endpoint = review + "/assessments"
    assert_error(await client.post(endpoint, json={**body, "dossier_generation": None}), 422, "DOSSIER_GENERATION_REQUIRED")
    assert_error(await client.post(endpoint, json={**body, "corpus_release": {**PIN, "sha256": "0" * 64}}),
                 409, "CORPUS_RELEASE_DIGEST_MISMATCH")
    assert_error(await client.post(endpoint, json={**body, "corpus_release": {**PIN, "release_id": str(uuid4())}}),
                 404, "CORPUS_RELEASE_NOT_FOUND")
    created = await client.post(endpoint, json=body)
    assert_error(created, 201)
    assessment_id = created.json()["id"]
    snapshot_path = endpoint + "/" + assessment_id
    snapshot = (await client.get(snapshot_path)).json()
    assert snapshot["outcome"] == "INCONCLUSIVE" and not snapshot["stale"] and not snapshot["decision_grade"]
    assert snapshot["corpus_release"]["sha256"] == DIGEST and snapshot["corpus_release"]["release_id"] == RELEASE
    assert snapshot["binding"]["dossier_generation"] == body["dossier_generation"]
    assert len(snapshot["corpus_release"]["open_question_ids"]) == 6
    assert len(snapshot["corpus_release"]["quarantine_ids"]) == 79
    findings = {item["id"]: item for item in snapshot["findings"]}
    assert findings["retail-origin"]["technical_state"] == "EVIDENCE_SUPPORTS_REQUIREMENT"
    assert findings["retail-origin"]["research_mapping"]["status"] == "SUPPORTED"
    assert findings["online-loose-commodities"]["research_mapping"]["status"] == "QUARANTINED"
    assert findings["electronics-name"]["research_mapping"]["status"] == "UNRESOLVED"
    assert findings["ecommerce-filter-initial"]["research_mapping"]["status"] == "DISPUTED"
    assert findings["ecommerce-filter-initial"]["research_mapping"]["open_question_ids"] == ["UQ-002"]
    assert str((await db.get(RemediationAssessment, UUID(assessment_id))).corpus_release_id) == RELEASE

    work = shutil.copytree(corpus_store, tmp_path / "future-artifacts")
    monkeypatch.setenv("COMPLIANCESAHAYAK_LEGAL_SOURCE_STORE", str(work))
    for attributes, error in (({"validation_status": "PENDING"}, "CORPUS_RELEASE_UNAVAILABLE"),
                              ({"altered": True}, "CORPUS_INTEGRITY_FAILURE"),
                              ({"incomplete": True}, "CORPUS_RELEASE_INCOMPLETE")):
        pin = await append_synthetic_release(db, work, **attributes)
        assert_error(await client.post(endpoint, json={**body, "corpus_release": pin}), 409, error)
    future = await append_synthetic_release(db, work)
    assert_error(await client.get(RELEASES + "/" + future["release_id"]), 200)
    assert (await client.get(snapshot_path)).json() == snapshot
    assert_error(await client.post(endpoint, json={**body, "corpus_release": future}), 201)
    assert (await client.get(snapshot_path)).json() == snapshot

    workflow = (await client.get(dossier + "/workflow")).json()
    assert workflow["current_assessment_id"] is None and workflow["current_decision_id"] is None
    assert_error(await client.post(dossier + "/lock", json={"assessment_id": assessment_id}), 409)
    assert_error(await client.post(dossier + "/decisions", json={
        "revision": workflow["revision"], "assessment_id": assessment_id, "outcome": "INCONCLUSIVE"}), 409)
    assert await db.scalar(select(func.count()).select_from(Violation)) == 0
    assert await db.scalar(select(LegalRuleset.version)) == workflow["active_legal_version"] == active_version


@pytest.mark.asyncio
@pytest.mark.parametrize("mutation", ["upload", "archive", "declaration", "roundtrip_assignment"])
async def test_candidate_staleness_after_dossier_mutation(client, db, setup_test_users, corpus_store, mutation):
    token = setup_test_users["officer_token"]
    dossier, review, body, label = await dossier_input(client, token)
    created = await client.post(review + "/assessments", json=body)
    assert_error(created, 201)
    href = review + "/assessments/" + created.json()["id"]
    expected = "evidence_revision"
    if mutation == "upload":
        await image(client, dossier, "LABEL", "red")
    elif mutation == "archive":
        assert_error(await client.post(dossier + f"/images/{label[0]}/archive", json={"reason": "Synthetic removal"}), 204)
    elif mutation == "declaration":
        expected = "declaration_revision"
        assert_error(await client.patch(dossier + "/declarations", json={
            "revision": body["binding"]["declaration_revision"], "field": "PRODUCT_NAME", "value": "Synthetic"}), 204)
    else:
        expected = "dossier_generation"
        admin = User(name="Synthetic admin", email="pass3-admin@example.com", password_hash="unused", role="ADMIN")
        other = User(name="Synthetic officer", email="pass3-other@example.com", password_hash="unused", role="OFFICER")
        db.add_all([admin, other])
        await db.flush()
        profile = Officer(user_id=other.id)
        db.add(profile)
        await db.commit()
        admin_token = await issue_fixture_session(db, admin.email)
        login(client, admin_token)
        assert_error(await client.post(dossier + "/reassign", json={
            "officer_id": str(profile.id), "reason": "Synthetic reassignment"}), 204)
        login(client, token)
        assert_error(await client.get(href), 404)
        assert_error(await client.post(review + "/assessments", json=body), 404)
        login(client, await issue_fixture_session(db, other.email))
        assert (await client.get(href)).json()["stale"]
        login(client, admin_token)
        assert_error(await client.post(dossier + "/reassign", json={
            "officer_id": str(setup_test_users["officer_profile"].id), "reason": "Synthetic return"}), 204)
        login(client, token)
        assert_error(await client.post(review + "/assessments", json=body), 409, "DOSSIER_GENERATION_STALE")
    after = (await client.get(href)).json()
    assert after["stale"] and expected in after["stale_reasons"]
    assert after["corpus_release"]["sha256"] == DIGEST
