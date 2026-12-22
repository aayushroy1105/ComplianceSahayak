"""Opt-in candidate evidence and assessment endpoints."""

from collections import defaultdict
from datetime import datetime
from hashlib import file_digest, sha256
import json
from pathlib import Path
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import Field, StringConstraints
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import get_db, require_officer
from app.core.config import settings
from app.models import legal_corpus as corpus
from app.models.remediation import RemediationAssessment
from app.repositories.audit_repository import create_audit_log
from app.services import remediation_review as candidate
from app.services import legal_corpus_review as research, workflow
from app.services.inspection_service import get_inspection, writable_inspection


router = APIRouter()
Actor = Depends(require_officer)
Database = Depends(get_db)
ROOT = "/{identifier}/remediation"
RELEASES = "/remediation/releases"
PACKAGE_TYPES = {"FRONT", "BACK", "SIDE", "LABEL", "MRP", "BARCODE", "QR", "OTHER"}
ROLE_TYPES = {"PACKAGE": PACKAGE_TYPES, "MEASUREMENT": PACKAGE_TYPES | {"EVIDENCE"}, "QR": {"QR"},
              "DOCUMENT": {"EVIDENCE"}, "LISTING": {"EVIDENCE"}}


class ReleaseSelection(candidate.StrictModel):
    release_id: UUID
    sha256: Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class CandidateSubmission(candidate.Submission):
    corpus_release: ReleaseSelection | None = None
    dossier_generation: Annotated[int, Field(strict=True, ge=0)] | None = None


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def image_hash(image):
    path = Path(image.storage_path)
    if not path.is_absolute():
        path = Path(settings.ABSOLUTE_UPLOAD_DIR) / path.name
    try:
        with path.open("rb") as file:
            return file_digest(file, "sha256").hexdigest()
    except OSError:
        return None


def image_info(image):
    return {"id": str(image.id), "sha256": image.checksum, "type": image.image_type,
            "uploader": str(image.uploaded_by) if image.uploaded_by else None,
            "uploaded_at": image.uploaded_at.isoformat(),
            "added_revision": image.added_revision}


async def binding_for(db, dossier):
    revision = await workflow.current_revision(db, dossier)
    return {"dossier_id": str(dossier.id), "product_id": str(dossier.product_id or dossier.id),
            "package_id": str(dossier.id), "layer": "ROOT", "officer_id": str(dossier.officer_id),
            "evidence_revision": dossier.evidence_revision, "declaration_revision": revision.number if revision else 0,
            "rulebook_version": candidate.VERSION, "image_ids": workflow.image_manifest(dossier),
            "dossier_generation": dossier.dossier_generation}


def stable_source_scope(binding):
    return {key: binding[key] for key in ("dossier_id", "product_id", "package_id", "layer", "jurisdiction",
                                         "event_basis", "event_date", "listing")}


def expected_facts(item):
    return {key: {**spec, "source_types": sorted(ROLE_TYPES[spec["role"]])}
            for key, spec in candidate.schema(item).items()}


@router.get("/remediation/rulebooks/{version}")
async def read_rulebook(version: str, actor=Actor):
    if version != candidate.VERSION:
        raise HTTPException(404, "Candidate rulebook version unavailable")
    return {"version": candidate.VERSION, "source_ledger_sha256": candidate.RULEBOOK["ledger_sha256"],
            "source_supplement_sha256": candidate.RULEBOOK["source_supplement_sha256"],
            "rules": [{"id": key, "citation": item["citation"], "requirement": item["requirement"],
                       "event_basis": (item["bounded_rule"] or item["rule"] or {}).get("date_basis"),
                       "facts": expected_facts(item)} for key, item in candidate.ITEMS.items()]}


@router.get(RELEASES)
async def list_releases(limit: Annotated[int, Query(ge=1, le=20)] = 5,
                        offset: Annotated[int, Query(ge=0, le=10000)] = 0,
                        actor=Actor, db=Database):
    identifiers = (await db.scalars(select(corpus.release.c.id)
                                    .order_by(corpus.release.c.sha256)
                                    .offset(offset).limit(limit + 1))).all()
    items = []
    for identifier in identifiers[:limit]:
        try:
            row, projections = await research.verified_release(db, identifier)
            items.append({**research.summary(row, projections), "availability": "VERIFIED"})
        except HTTPException as error:
            items.append({"release_id": str(identifier), "availability": "UNAVAILABLE", "error": error.detail})
    return {"items": items, "next_offset": offset + limit if len(identifiers) > limit else None}


@router.get(RELEASES + "/{release_id}")
async def read_release(release_id: UUID, actor=Actor, db=Database):
    row, projections = await research.verified_release(db, release_id)
    return research.summary(row, projections)


@router.get(RELEASES + "/{release_id}/records/{kind}")
async def list_release_records(release_id: UUID, kind: str,
                               limit: Annotated[int, Query(ge=1, le=50)] = 20,
                               offset: Annotated[int, Query(ge=0, le=10000)] = 0,
                               actor=Actor, db=Database):
    if kind not in corpus.KINDS:
        research.reject("CORPUS_RECORD_KIND_NOT_FOUND", 404)
    _, projections = await research.verified_release(db, release_id)
    rows = sorted((row for row in projections[corpus.record] if row["kind"] == kind), key=lambda row: row["record_id"])
    return {"release_id": str(release_id), "items": [
        research.record_view(release_id, row, projections) for row in rows[offset:offset + limit]],
        "total": len(rows), "next_offset": offset + limit if len(rows) > offset + limit else None}


@router.get(RELEASES + "/{release_id}/records/{kind}/{record_id}")
async def read_release_record(release_id: UUID, kind: str, record_id: str, actor=Actor, db=Database):
    _, projections = await research.verified_release(db, release_id)
    row = next((row for row in projections[corpus.record] if (row["kind"], row["record_id"]) == (kind, record_id)), None)
    if row is None:
        research.reject("CORPUS_RECORD_NOT_FOUND", 404)
    return research.record_view(release_id, row, projections)


@router.get(RELEASES + "/{release_id}/sources/{source_id}/pdf")
async def read_source_pdf(release_id: UUID, source_id: str, actor=Actor, db=Database):
    _, projections = await research.verified_release(db, release_id)
    source = next((row for row in projections[corpus.record]
                   if (row["kind"], row["record_id"]) == ("source", source_id)), None)
    if source is None:
        research.reject("CORPUS_SOURCE_NOT_FOUND", 404)
    digest = source["original"]["sha256"]
    try:
        content = await run_in_threadpool(research.store().read, digest)
    except (OSError, ValueError):
        research.reject()
    return Response(content, media_type="application/pdf", headers={"Content-Digest": f"sha-256=:{research.digest_base64(digest)}:"})


@router.get(ROOT)
async def read_context(identifier: str, actor=Actor, db=Database):
    dossier = await get_inspection(db, actor, identifier)
    rows = await db.scalars(select(RemediationAssessment).where(RemediationAssessment.inspection_id == dossier.id)
                            .order_by(RemediationAssessment.created_at.desc(), RemediationAssessment.id.desc()).limit(25))
    current = await binding_for(db, dossier)
    return {"binding": {key: value for key, value in current.items()
                        if key not in {"image_ids", "officer_id", "dossier_generation"}},
            "dossier_generation": current["dossier_generation"],
            "locked": dossier.review_status == "LOCKED",
            "sources": [image_info(image) for image in dossier.active_images if image.checksum],
            "assessments": [{"id": row.id, "created_at": row.created_at,
                             "jurisdiction": row.snapshot["binding"]["jurisdiction"],
                             "event_date": row.snapshot["binding"]["event_date"],
                             "corpus_release": ({"release_id": row.corpus_release_id,
                                                 "sha256": row.snapshot.get("corpus_release", {}).get("sha256")}
                                                if row.corpus_release_id else None)} for row in rows]}


def fail(state, status=422):
    raise HTTPException(status, detail=state)


@router.post(ROOT + "/assessments", status_code=201)
async def assess(identifier: str, body: CandidateSubmission, actor=Actor, db=Database):
    dossier = await writable_inspection(db, actor, identifier)
    current = await binding_for(db, dossier)
    supplied = body.binding.model_dump(mode="json")
    for key in ("dossier_id", "product_id", "package_id", "layer"):
        if supplied[key] != current[key]:
            fail("EVIDENCE_WRONG_SUBJECT")
    for key in ("declaration_revision", "evidence_revision", "rulebook_version"):
        if supplied[key] != current[key]:
            fail("EVIDENCE_STALE", 409)
    selection = body.corpus_release
    if selection is not None and body.dossier_generation is None:
        fail("DOSSIER_GENERATION_REQUIRED")
    if body.dossier_generation is not None and body.dossier_generation != current["dossier_generation"]:
        fail("DOSSIER_GENERATION_STALE", 409)
    verified = await research.verified_release(db, selection.release_id, selection.sha256) if selection else None

    expected = {key: spec for item in candidate.ITEMS.values() for key, spec in candidate.schema(item).items()
                if (item["bounded_rule"] or item["rule"])["date_basis"] == body.binding.event_basis}
    active = {image.id: image for image in dossier.active_images}
    facts = defaultdict(list)
    sources = {}
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date()
    if body.binding.event_date > today:
        fail("EVIDENCE_FUTURE_EVENT")

    for fact in body.facts:
        spec = expected.get(fact.key)
        if not spec or fact.role != spec["role"] or fact.value.kind != spec["kind"]:
            fail("EVIDENCE_WRONG_ROLE_OR_TYPE")
        image = active.get(fact.source_id)
        if not image:
            if any(candidate_image.id == fact.source_id for candidate_image in dossier.images):
                fail("EVIDENCE_STALE", 409)
            fail("EVIDENCE_WRONG_SUBJECT")
        if image.image_type not in ROLE_TYPES[fact.role]:
            fail("EVIDENCE_WRONG_SOURCE_TYPE")
        if fact.qr_source_id is not None:
            linked = active.get(fact.qr_source_id)
            if linked is None:
                fail("EVIDENCE_WRONG_SUBJECT")
            if linked.image_type != "QR":
                fail("EVIDENCE_WRONG_SOURCE_TYPE")
            if linked.id not in sources:
                if not linked.checksum or await run_in_threadpool(image_hash, linked) != linked.checksum:
                    fail("EVIDENCE_HASH_MISMATCH")
                sources[linked.id] = image_info(linked)
        if image.checksum != fact.source_sha256:
            fail("EVIDENCE_HASH_MISMATCH")
        if fact.captured_on > today or fact.captured_on > image.uploaded_at.astimezone(ZoneInfo("Asia/Kolkata")).date():
            fail("EVIDENCE_CAPTURE_DATE_INVALID")
        if fact.role == "LISTING" and (not body.binding.listing or fact.captured_on != body.binding.event_date):
            fail("EVIDENCE_WRONG_EVENT")
        if fact.key == body.binding.event_basis and fact.value.value != body.binding.event_date:
            fail("EVIDENCE_WRONG_EVENT")
        facts[fact.key].append(fact)
        if image.id not in sources:
            if await run_in_threadpool(image_hash, image) != image.checksum:
                fail("EVIDENCE_HASH_MISMATCH")
            sources[image.id] = image_info(image)

    # The first assessment binds each source to one product, jurisdiction and legal event.
    # Binding survives declaration edits and historical assessment retrieval.
    prior = await db.scalars(select(RemediationAssessment).where(RemediationAssessment.inspection_id == dossier.id))
    source_ids = {str(key) for key in sources}
    supersedes = []
    for row in prior:
        previous = row.snapshot
        same_scope = stable_source_scope(previous["binding"]) == stable_source_scope(supplied)
        if same_scope and row.corpus_release_id == (selection.release_id if selection else None):
            supersedes.append(str(row.id))
        if source_ids.intersection(source["id"] for source in previous["sources"]):
            if not same_scope:
                fail("EVIDENCE_WRONG_EVENT_OR_JURISDICTION")

    snapshot = {"binding": {**current, **supplied}, "sources": list(sources.values()),
                "evidence": [candidate.evidence_record(fact) for fact in body.facts],
                "outcome": "INCONCLUSIVE", "decision_grade": False,
                "source_ledger_sha256": candidate.RULEBOOK["ledger_sha256"],
                "source_supplement_sha256": candidate.RULEBOOK["source_supplement_sha256"],
                "supersedes": supersedes,
                "reason": "Coverage and qualified legal review are incomplete.",
                "findings": [candidate.finding(item, body.binding, facts) for item in candidate.ITEMS.values()]}
    if verified:
        snapshot["corpus_release"] = research.provenance(*verified, snapshot["findings"])
    assessment = RemediationAssessment(inspection_id=dossier.id, actor_id=actor.id, snapshot=snapshot,
                                       corpus_release_id=selection.release_id if selection else None,
                                       content_sha256=sha256(canonical(snapshot)).hexdigest())
    db.add(assessment)
    await db.flush()
    await create_audit_log(db, actor.id, "REMEDIATION_CANDIDATE_ASSESSED", dossier.id,
                           {"assessment_id": str(assessment.id), "content_sha256": assessment.content_sha256,
                            "rulebook_version": candidate.VERSION,
                            **({"corpus_release": selection.model_dump(mode="json")} if selection else {})})
    await db.commit()
    return {"id": assessment.id, "outcome": snapshot["outcome"]}


@router.get(ROOT + "/assessments/{assessment_id}")
async def read_assessment(identifier: str, assessment_id: UUID, download: bool = Query(False),
                          actor=Actor, db=Database):
    dossier = await get_inspection(db, actor, identifier)
    assessment = await db.scalar(select(RemediationAssessment).where(
        RemediationAssessment.inspection_id == dossier.id, RemediationAssessment.id == assessment_id))
    if not assessment:
        raise HTTPException(404, "Candidate assessment not found")
    snapshot = assessment.snapshot
    if sha256(canonical(snapshot)).hexdigest() != assessment.content_sha256:
        fail("ASSESSMENT_INTEGRITY_FAILURE", 409)
    pin = snapshot.get("corpus_release")
    if assessment.corpus_release_id is not None or pin is not None:
        if not pin or pin["release_id"] != str(assessment.corpus_release_id):
            fail("ASSESSMENT_INTEGRITY_FAILURE", 409)
        await research.verified_release(db, assessment.corpus_release_id, pin["sha256"])
    current = await binding_for(db, dossier)
    stale_reasons = [key for key, value in current.items() if snapshot["binding"].get(key) != value]
    if not stale_reasons:
        successor = await db.scalar(select(RemediationAssessment.id).where(
            RemediationAssessment.inspection_id == dossier.id,
            RemediationAssessment.snapshot["supersedes"].contains([str(assessment.id)])).limit(1))
        if successor is not None:
            stale_reasons.append("superseded")
    if not stale_reasons:
        active = {str(image.id): image for image in dossier.active_images}
        for source in snapshot["sources"]:
            if await run_in_threadpool(image_hash, active[source["id"]]) != source["sha256"]:
                stale_reasons.append("image_integrity")
                break
    result = {"id": str(assessment.id), "actor_id": str(assessment.actor_id), "at": assessment.created_at.isoformat(),
              "content_sha256": assessment.content_sha256, "stale": bool(stale_reasons),
              "stale_reasons": stale_reasons, **snapshot}
    if download:
        return Response(canonical(result), media_type="application/json",
                        headers={"Content-Disposition": f'attachment; filename="review-{assessment.id}.json"'})
    return result
