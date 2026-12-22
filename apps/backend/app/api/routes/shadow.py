"""Opt-in, dossier-scoped Phase 9 research endpoints. Read-only transactions."""
from datetime import date, datetime
from pathlib import Path
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from starlette.concurrency import run_in_threadpool

from app.api.dependencies import get_db, require_officer
from app.api.routes.remediation import read_assessment
from app.api.routes.shadow_transport import ShadowRoute
from app.core.config import settings
from app.models import legal_corpus as corpus
from app.services import legal_corpus_review as research, workflow
from app.services.inspection_service import get_inspection
from app.services.rule_registry import Contract, Digest, Identifier
from app.services.shadow_engine import ResearchCatalogue, snapshot_observations
from app.services.shadow_evidence import inspect_dossier_evidence

router = APIRouter(route_class=ShadowRoute)
Actor = Depends(require_officer)
Database = Depends(get_db)


class ShadowRequest(Contract):
    research_release_id: Identifier
    research_release_sha256: Digest
    event_date: date
    snapshot_id: UUID | None = None


def load_catalogue():
    if not settings.SHADOW_MAPPING_PATH or not settings.SHADOW_MAPPING_SHA256:
        raise HTTPException(503, "SHADOW_MAPPING_UNAVAILABLE")
    try:
        return ResearchCatalogue(Path(settings.SHADOW_MAPPING_PATH).read_bytes(), settings.SHADOW_MAPPING_SHA256)
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise HTTPException(503, "SHADOW_MAPPING_UNAVAILABLE") from error


def record(catalogue, candidate_id):
    try:
        return catalogue.record(candidate_id)
    except KeyError as error:
        raise HTTPException(404, "Shadow candidate not found") from error


def corpus_citation_verifier(projections):
    """Use the already byte-verified parent projections and their sealed source IDs."""
    rows = {(row["kind"], row["record_id"]): row for row in projections[corpus.record]}

    def verify(cite):
        row = rows.get(("source", cite.source_id))
        if row is None or row["original"]["sha256"] != cite.sha256 or max(cite.pages) > row["original"]["page_count"]:
            return False
        if cite.provision_id is None:
            return True
        provision = rows.get(("provision", cite.provision_id))
        if provision is None:
            return False
        citation = provision["normalized"]
        return citation["source_id"] == cite.source_id and set(cite.pages) <= set(citation["pdf_page_indices"])
    return verify


@router.get("/{identifier}/shadow/registry/{candidate_id}")
async def read_candidate(identifier: str, candidate_id: str, actor=Actor, db=Database):
    await get_inspection(db, actor, identifier)
    catalogue = await run_in_threadpool(load_catalogue)
    return {**record(catalogue, candidate_id),
            "research_release": {"id": catalogue.release[0], "sha256": catalogue.release[1]},
            "mapping_sha256": catalogue.digest, "proposed_amendment_operations": catalogue.amendment_operations()}


@router.post("/{identifier}/shadow/evaluations/{candidate_id}")
async def evaluate_candidate(identifier: str, candidate_id: str, body: ShadowRequest, actor=Actor, db=Database):
    dossier = await get_inspection(db, actor, identifier)
    catalogue = await run_in_threadpool(load_catalogue)
    record(catalogue, candidate_id)
    if (body.research_release_id, body.research_release_sha256) != catalogue.release:
        raise HTTPException(409, "SHADOW_RELEASE_PIN_MISMATCH")
    now = datetime.now(ZoneInfo("Asia/Kolkata"))
    if body.event_date > now.date():
        raise HTTPException(422, "SHADOW_EVENT_IN_FUTURE")
    observed_generation = dossier.dossier_generation
    observed_evidence_revision = dossier.evidence_revision
    revision = await workflow.current_revision(db, dossier)
    observed_revision_id = revision.id if revision else None
    snapshot = await read_assessment(identifier, body.snapshot_id, download=False, actor=actor, db=db) if body.snapshot_id else None
    if snapshot and snapshot["binding"]["event_date"] != body.event_date.isoformat():
        raise HTTPException(409, "SHADOW_SNAPSHOT_EVENT_MISMATCH")
    parent_issue = None
    try:
        _, projections = await research.verified_release(db, *catalogue.parent)
        verifier = corpus_citation_verifier(projections)
    except HTTPException as error:
        if error.status_code not in (404, 409):
            raise
        parent_issue = error.detail
        verifier = None
    result = catalogue.inspect(candidate_id, verifier if verifier is not None else lambda _: False)
    diagnostics = None
    if not result["unverified_citations"]:
        diagnostics = await run_in_threadpool(
            inspect_dossier_evidence, dossier, revision, candidate_id,
            max_bytes=settings.MAX_IMAGE_SIZE_MB * 1024 * 1024,
        )
    # Revalidate assignment and generation after the corpus and snapshot reads.
    current = await get_inspection(db, actor, identifier, for_update=True)
    current_revision = await workflow.current_revision(db, current)
    if (current.dossier_generation != observed_generation or current.evidence_revision != observed_evidence_revision
            or (current_revision.id if current_revision else None) != observed_revision_id):
        raise HTTPException(409, "SHADOW_DOSSIER_CHANGED")
    evidence = (snapshot_observations(candidate_id, snapshot) if not result["unverified_citations"]
                else {"state": "SOURCE_UNVERIFIED"})
    return {
        **result, "parent_release": {"id": catalogue.parent[0], "sha256": catalogue.parent[1]},
        "parent_integrity_issue": parent_issue, "dossier_id": dossier.id, "actor_id": actor.id,
        "created_at": now, "event_date": body.event_date, "snapshot_id": body.snapshot_id,
        "snapshot_sha256": snapshot["content_sha256"] if snapshot else None,
        "evidence_binding": (snapshot["binding"] if snapshot else None),
        "evidence_diagnostics": evidence, "dossier_evidence": diagnostics, "persisted": False,
        "evidence_event_binding": ("EXISTING_REMEDIATION_ASSERTION" if snapshot and not snapshot["stale"]
                                   else "REQUESTED_EVENT_ONLY"),
    }
