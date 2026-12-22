from datetime import datetime
from typing import Any, Literal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, Query, Response, Request
from pydantic import BaseModel, Field, ConfigDict
from sqlalchemy import select
from app.api.dependencies import get_db, require_admin, require_officer
from app.models.workflow import Assessment, DeclarationRevision, OfficerDecision
from app.repositories.audit_repository import create_audit_log
from app.services.inspection_service import get_inspection, writable_inspection
from app.services import workflow as flow
from app.services import gazette_review, provisional_review
from app.services.legal_ruleset import BUNDLED_VERSION, SUPPORTED_VERSIONS, active_ruleset
from app.schemas.inspection import LockRequest

router = APIRouter()
Actor = Depends(require_officer)
Database = Depends(get_db)


class RevisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=0)
    evidence_revision: int | None = Field(None, ge=0)


class FieldEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")
    value: str | None = Field(None, max_length=5000)
    applicability: Literal["APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED"] | None = None


class Edit(RevisionRequest):
    field: str | None = None
    value: str | None = Field(None, max_length=5000)
    imported: Literal["YES", "NO", "UNKNOWN"] | None = None
    applicability: Literal["APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED"] | None = None
    fields: dict[str, FieldEdit] | None = Field(None, min_length=1, max_length=9)


class Decision(RevisionRequest):
    expected_sequence: int | None = Field(None, ge=0)
    assessment_id: UUID
    outcome: Literal["COMPLIANT", "NON_COMPLIANT", "INCONCLUSIVE"]
    reason: str | None = None
    explanation: str | None = Field(None, max_length=5000)


class Unlock(BaseModel):
    identifier: str = Field(min_length=1, max_length=80)
    reason: str = Field(min_length=1, max_length=5000)


class HistoricalRevision(BaseModel):
    number: int
    actor: UUID | None
    created_at: datetime
    snapshot: dict[str, Any]
    fields: dict[str, Any]


class Reassignment(BaseModel):
    officer_id: UUID
    reason: str = Field(min_length=1, max_length=5000)


class AttemptHistoryItem(BaseModel):
    id: UUID
    status: str
    at: datetime
    evidence_revision: int
    details: dict[str, Any]


class DeclarationField(BaseModel):
    value: str | int | float | None
    applicability: Literal["APPLICABLE", "NOT_APPLICABLE", "UNRESOLVED"]
    source: Literal["OFFICER", "OCR"] | None
    uncertain: bool
    ocr: dict[str, Any] | None = None


class AssessmentResult(BaseModel):
    model_config = ConfigDict(extra="allow")
    status: Literal["COMPLIANT", "NON_COMPLIANT", "INCONCLUSIVE"]
    coverage: str | None = None
    findings: list[dict[str, Any]]
    legal_version: str | None = None
    inspection_date: str | None = None
    source: str | None = None
    legacy: bool = False


class AssessmentHistoryItem(BaseModel):
    id: UUID
    revision: int
    result: AssessmentResult
    evidence_revision: int | None
    state: str
    at: datetime


class DecisionHistoryItem(BaseModel):
    sequence: int
    current: bool
    id: UUID
    assessment_id: UUID
    officer_id: UUID
    outcome: Literal["COMPLIANT", "NON_COMPLIANT", "INCONCLUSIVE"]
    reason: str | None
    explanation: str | None
    at: datetime


class AuditHistoryItem(BaseModel):
    order: int
    actor: UUID | None
    event: str
    at: datetime
    details: dict[str, Any] | None


class RevisionHistoryItem(BaseModel):
    number: int
    at: datetime


class AuditPage(BaseModel):
    items: list[AuditHistoryItem]
    before: int | None


class InspectionWorkflow(BaseModel):
    active_legal_version: str
    officer_id: UUID | None
    lock_requirement: Literal["ASSESSMENT_MISSING", "ASSESSMENT_STALE", "DECISION_MISSING", "ACKNOWLEDGMENT_REQUIRED", "READY"]
    revisions: list[RevisionHistoryItem]
    evidence_revision: int
    assessment_state: str
    current_assessment_id: UUID | None
    current_decision_id: UUID | None
    attempts: list[AttemptHistoryItem]
    revision: int
    fields: dict[str, DeclarationField]
    catalogue: dict[str, str]
    imported: Literal["YES", "NO", "UNKNOWN"]
    reasons: dict[str, str]
    assessments: list[AssessmentHistoryItem]
    decisions: list[DecisionHistoryItem]
    locked: bool
    audit: list[AuditHistoryItem]
    audit_before: int | None


async def revision_for(db, dossier, expected):
    revision = await flow.current_revision(db, dossier)
    if (revision.number if revision else 0) != expected:
        raise HTTPException(409, "Declarations changed. Reload the dossier.")
    return revision


@router.get("/{identifier}/workflow", response_model=InspectionWorkflow)
async def read_workflow(identifier: str, audit_limit: int | None = Query(None, ge=1, le=100), actor=Actor, db=Database):
    return await flow.history(db, await get_inspection(db, actor, identifier), audit_limit=audit_limit,
                              include_field_provenance=True)


@router.get("/{identifier}/workflow/audit", response_model=AuditPage)
async def read_audit(identifier: str, before: int = Query(ge=1), limit: int = Query(50, ge=1, le=100),
                     actor=Actor, db=Database):
    inspection = await get_inspection(db, actor, identifier)
    return await flow.audit_page(db, inspection.id, limit=limit, before=before)


@router.patch("/{identifier}/declarations", status_code=204)
async def edit(identifier: str, body: Edit, actor=Actor, db=Database):
    row = await writable_inspection(db, actor, identifier)
    if body.evidence_revision is not None and row.evidence_revision != body.evidence_revision:
        raise HTTPException(409, "Evidence changed. Reload the dossier.")
    revision = await revision_for(db, row, body.revision)
    data = flow.revision_data(revision)
    before = flow.effective_fields(data)
    old_imported = data["imported"]
    if body.fields is not None:
        if body.field or body.value is not None or body.applicability:
            raise HTTPException(422, "Save individual or grouped declarations separately")
        if body.imported is not None:
            data["imported"] = body.imported
        for field, change in body.fields.items():
            if field not in flow.FIELDS or (change.value is None and change.applicability is None):
                raise HTTPException(422, "Select an active declaration and a correction")
            if change.applicability is not None:
                if field not in flow.CONDITIONAL:
                    raise HTTPException(422, "Applicability is derived for this field")
                data["applicability"][field] = change.applicability
            if change.value is not None:
                if flow.effective_fields(data)[field]["applicability"] == "NOT_APPLICABLE":
                    raise HTTPException(422, "Field is not applicable")
                data["overrides"][field] = change.value.strip()
        if data != flow.revision_data(revision):
            await flow.record_revision(db, row, actor, data, "DECLARATIONS_EDITED", {
                "previous": before, "new": flow.effective_fields(data),
                "previous_imported": old_imported, "imported": data["imported"],
                "fields": list(body.fields),
            })
            await db.commit()
        return Response(status_code=204)
    if body.imported is not None:
        if body.field or body.value is not None or body.applicability:
            raise HTTPException(422, "Save import applicability separately")
        data["imported"] = body.imported
    elif body.field in flow.FIELDS and (body.value is not None or body.applicability):
        if body.applicability:
            if body.field not in flow.CONDITIONAL:
                raise HTTPException(422, "Applicability is derived for this field")
            data["applicability"][body.field] = body.applicability
        if body.value is not None:
            if flow.effective_fields(data)[body.field]["applicability"] == "NOT_APPLICABLE":
                raise HTTPException(422, "Field is not applicable")
            data["overrides"][body.field] = body.value.strip()
    else:
        raise HTTPException(422, "Select a declaration or imported-product status")
    if data != flow.revision_data(revision):
        action = "DECLARATION_EDITED" if not body.field or before[body.field]["value"] else "DECLARATION_ENTERED"
        await flow.record_revision(db, row, actor, data, action,
            {"field": body.field or "imported", "previous": before[body.field] if body.field else old_imported,
             "new": flow.effective_fields(data)[body.field] if body.field else data["imported"]})
        await db.commit()
    return Response(status_code=204)


@router.post("/{identifier}/assess", status_code=204)
@router.post("/{identifier}/reassess", status_code=204)
async def assess(identifier: str, body: RevisionRequest, request: Request, actor=Actor, db=Database):
    version = await active_ruleset(db, serialize=True)
    if version not in SUPPORTED_VERSIONS:
        raise HTTPException(503, "This backend does not have the active legal ruleset")
    row = await writable_inspection(db, actor, identifier)
    if body.evidence_revision is not None and row.evidence_revision != body.evidence_revision:
        raise HTTPException(409, "Evidence changed. Reload the dossier.")
    revision = await revision_for(db, row, body.revision)
    last = await db.scalar(select(Assessment).join(DeclarationRevision).where(DeclarationRevision.inspection_id == row.id)
                           .order_by(DeclarationRevision.number.desc(), Assessment.evidence_revision.desc().nulls_last()))
    repeat = request.url.path.endswith("/reassess")
    if repeat != bool(last) or row.assessment_state == "CURRENT":
        raise HTTPException(409, "Assessment state has changed")
    if revision is None:
        revision = await flow.record_revision(db, row, actor, flow.revision_data(None), "DECLARATIONS_REVIEWED", {})
    ocr_revision = revision.data["ocr"].get("evidence_revision")
    current_ocr = ocr_revision == row.evidence_revision
    data = revision.data if current_ocr else {**revision.data, "ocr": {}}
    if version == provisional_review.VERSION:
        result = provisional_review.review(row.inspection_date)
    elif version == BUNDLED_VERSION:
        result = flow.evaluate(data, row.inspection_date)
    else:
        result = gazette_review.review(data, row.inspection_date, flow.effective_fields(data), version=version)
    result["legal_version"] = version
    result["image_ids"] = flow.image_manifest(row)
    result["ocr_evidence_revision"] = ocr_revision
    result["ocr_used"] = current_ocr and version != provisional_review.VERSION
    assessment = Assessment(revision_id=revision.id, evidence_revision=row.evidence_revision,
                            legal_version=version, actor_id=actor.id, result=result)
    db.add(assessment)
    await db.flush()
    row.compliance_status = result["status"]
    row.assessment_state = "CURRENT"
    await create_audit_log(db, actor.id, "REASSESSED" if repeat else "ASSESSED", row.id,
                           {"revision": revision.number, "assessment": str(assessment.id), "result": result["status"],
                            "legal_version": version})
    await db.commit()
    return Response(status_code=204)


@router.post("/{identifier}/decisions", status_code=204)
async def decide(identifier: str, body: Decision, actor=Actor, db=Database):
    version = await active_ruleset(db, serialize=True)
    row = await writable_inspection(db, actor, identifier)
    if body.evidence_revision is not None and row.evidence_revision != body.evidence_revision:
        raise HTTPException(409, "Evidence changed. Reload the dossier.")
    revision = await revision_for(db, row, body.revision)
    assessment = await db.get(Assessment, body.assessment_id)
    if row.assessment_state != "CURRENT" or not assessment or not flow.matches_assessment(assessment, revision, row, version):
        raise HTTPException(409, "Current assessment required")
    differs = body.outcome != assessment.result["status"]
    explanation = (body.explanation or "").strip() or None
    if differs and (body.reason not in flow.REASONS or (body.reason == "OTHER" and not explanation)):
        raise HTTPException(422, "Disagreement reason required, including an explanation for Other")
    previous = await db.scalar(select(OfficerDecision).where(OfficerDecision.inspection_id == row.id)
                               .order_by(OfficerDecision.sequence.desc()).limit(1))
    sequence = previous.sequence if previous else 0
    if body.expected_sequence is not None and body.expected_sequence != sequence:
        raise HTTPException(409, "Decision changed. Reload the dossier.")
    decision = OfficerDecision(inspection_id=row.id, sequence=sequence + 1, assessment_id=assessment.id,
                               officer_id=row.officer_id, outcome=body.outcome,
                              reason=body.reason if differs else None,
                              explanation=explanation if differs else None)
    db.add(decision)
    await db.flush()
    await create_audit_log(db, actor.id, "DECISION_OVERRIDE" if differs else "FINAL_DECISION", row.id,
                           {"decision": str(decision.id), "sequence": decision.sequence, "assessment": str(assessment.id), "revision": revision.number,
                            "outcome": decision.outcome, "reason": decision.reason, "explanation": decision.explanation,
                            "previous_decision": str(previous.id) if previous else None,
                            "previous_outcome": previous.outcome if previous else None})
    await db.commit()
    return Response(status_code=204)


@router.post("/{identifier}/lock", status_code=204)
async def lock(identifier: str, body: LockRequest | None = None, actor=Actor, db=Database):
    await flow.lock_dossier(db, identifier, actor, body)
    await db.commit()
    return Response(status_code=204)


@router.post("/unlock", status_code=204)
async def unlock(body: Unlock, actor=Actor, db=Database):
    await flow.unlock_dossier(db, body.identifier, actor, body.reason)
    await db.commit()
    return Response(status_code=204)


@router.post("/{identifier}/reassign", status_code=204)
async def reassign(identifier: str, body: Reassignment, actor=Depends(require_admin), db=Database):
    inspection = await get_inspection(db, actor, identifier)
    await flow.reassign(db, inspection, body.officer_id, actor, body.reason)
    await db.commit()
    return Response(status_code=204)


@router.get("/{identifier}/revisions/{number}", response_model=HistoricalRevision)
async def read_revision(identifier: str, number: int, actor=Actor, db=Database):
    inspection = await get_inspection(db, actor, identifier)
    revision = await db.scalar(select(DeclarationRevision).where(
        DeclarationRevision.inspection_id == inspection.id, DeclarationRevision.number == number))
    if revision is None:
        raise HTTPException(404, "Revision not found")
    data = flow.revision_data(revision)
    fields = flow.effective_fields(data)
    # This field is returned only for archived revisions that recorded it.
    retired = next((item for item in data["ocr"].get("declarations", []) if item.get("field_name") == "PACKER"), {})
    if "PACKER" in data["overrides"] or "PACKER" in data["applicability"] or retired:
        value = retired.get("raw_value") or retired.get("normalized_value")
        manual = "PACKER" in data["overrides"]
        fields["PACKER"] = {"value": data["overrides"].get("PACKER", value),
                            "applicability": data["applicability"].get("PACKER", "UNRESOLVED"),
                            "source": "OFFICER" if manual else "OCR" if value else None}
    return {"number": revision.number, "actor": revision.actor_id, "created_at": revision.created_at,
            "snapshot": revision.data, "fields": fields}
