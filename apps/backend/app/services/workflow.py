from copy import deepcopy
import re
from datetime import date, datetime
from uuid import UUID
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import select
from app.models.audit_log import AuditLog
from app.models.inspection import Inspection
from app.models.officer import Officer
from app.models.workflow import DeclarationRevision, Assessment, OfficerDecision, ExtractionAttempt
from app.repositories.audit_repository import create_audit_log
from app.services.assessment_coverage import evidence_review_coverage
from app.services.legal_ruleset import active_ruleset

FIELDS = {"MANUFACTURER": "Manufacturer", "IMPORTER": "Importer", "PRODUCT_NAME": "Product name",
          "NET_QUANTITY": "Net quantity", "MRP": "Maximum retail price", "MANUFACTURING_DATE": "Manufacturing date",
          "EXPIRY_DATE": "Expiry date", "COUNTRY_OF_ORIGIN": "Country of origin", "CONSUMER_CARE": "Consumer care details"}
CONDITIONAL = {"MANUFACTURING_DATE", "EXPIRY_DATE"}
REASONS = {"EXTRACTION": "Incorrect OCR or extraction", "EVIDENCE": "Insufficient or contradictory evidence",
           "CLASSIFICATION": "Incorrect product classification", "APPLICABILITY": "Incorrect legal applicability",
           "EXEMPTION": "Applicable exception or exemption", "OTHER": "Other"}
SOURCE = "https://consumeraffairs.gov.in/pages/legal-metrology-act"
THIRD_AMENDMENT = "https://consumeraffairs.gov.in/public/upload/files/PCR_3rd_29May2026_1780376045.pdf"
FOURTH_AMENDMENT = "https://egazette.gov.in/WriteReadData/2026/276373.pdf"
IMPORT_ADVISORY = "https://consumeraffairs.gov.in/public/upload/admin/cmsfiles/whatsnews/LM_Advisory_2026-10-09_11-13-54.pdf"
CUSTOMS_CIRCULAR = "https://taxinformation.cbic.gov.in/view-pdf/1003361/ENG/Circulars"
FIELD_REFERENCES = {
    "MANUFACTURER": "Rule 6(1)(a)",
    "IMPORTER": "Rule 6(1)(a)",
    "COUNTRY_OF_ORIGIN": "Rule 6(1)(aa)",
    "PRODUCT_NAME": "Rule 6(1)(b)",
    "NET_QUANTITY": "Rule 6(1)(c)",
    "MANUFACTURING_DATE": "Rule 6(1)(d)",
    "MRP": "Rule 6(1)(e)",
    "CONSUMER_CARE": "Rule 6(2)",
}


async def current_revision(db, inspection):
    return await db.scalar(select(DeclarationRevision).where(DeclarationRevision.inspection_id == inspection.id)
                           .order_by(DeclarationRevision.number.desc()).limit(1))


def revision_data(revision):
    if revision is None:
        return {"imported": "UNKNOWN", "applicability": {}, "overrides": {}, "ocr": {}}
    return deepcopy({key: revision.data[key] for key in ("imported", "applicability", "overrides", "ocr")})


def remove_retired_fields(data):
    for key in ("overrides", "applicability"):
        data[key].pop("PACKER", None)
    ocr = data["ocr"]
    if ocr.get("declarations"):
        ocr["declarations"] = [row for row in ocr["declarations"] if row.get("field_name") != "PACKER"]
    if ocr.get("evidence"):
        ocr["evidence"] = [row for row in ocr["evidence"] if row.get("declaration_reference") != "PACKER"]


def effective_fields(data):
    extracted = {d["field_name"]: d for d in data["ocr"].get("declarations", [])}
    fields = {}
    for key in FIELDS:
        raw = extracted.get(key, {})
        value = raw.get("raw_value") or raw.get("normalized_value")
        if value and raw.get("address"):
            value = f"{str(value).rstrip(' ,')}, {raw['address']}"
        applicability = "UNRESOLVED"
        if key in ("IMPORTER", "COUNTRY_OF_ORIGIN"):
            applicability = {"YES": "APPLICABLE", "NO": "NOT_APPLICABLE", "UNKNOWN": "UNRESOLVED"}[data["imported"]]
        if key in CONDITIONAL:
            applicability = data["applicability"].get(key, "UNRESOLVED")
        manual = key in data["overrides"]
        fields[key] = {"value": data["overrides"].get(key, value), "applicability": applicability,
                       "source": "OFFICER" if manual else "OCR" if value else None,
                       "uncertain": not manual and (raw.get("extraction_status") in ("UNCERTAIN", "CONFLICTING")
                                                     or raw.get("review_status") == "NEEDS_REVIEW")}
        # Read by the optional vision model only. Shown to the officer; no rule or value uses it.
        if raw.get("suggested_value") and not manual:
            fields[key]["suggestion"] = raw["suggested_value"]
    return fields


async def record_revision(db, inspection, actor, data, event, details):
    previous = await current_revision(db, inspection)
    number = previous.number + 1 if previous else 1
    remove_retired_fields(data)
    row = DeclarationRevision(inspection_id=inspection.id, actor_id=actor.id, number=number, data=data)
    db.add(row)
    invalidate_assessment(inspection)
    await create_audit_log(db, actor.id, event, inspection.id, {**details, "revision": number})
    return row


def invalidate_assessment(inspection):
    if inspection.assessment_state != "PENDING":
        inspection.assessment_state = "STALE"
    inspection.compliance_status = None


def evaluate(data, inspection_date):
    if isinstance(inspection_date, datetime):
        if inspection_date.tzinfo is not None:
            inspection_date = inspection_date.astimezone(ZoneInfo("Asia/Kolkata"))
        inspection_date = inspection_date.date()
    fields = effective_fields(data)
    findings = []
    for field, info in fields.items():
        if info["applicability"] == "NOT_APPLICABLE":
            continue
        evidence_state = ("UNCERTAIN_EVIDENCE" if info["uncertain"] else
                          "VALUE_RECORDED" if info["value"] else "MISSING_EVIDENCE")
        finding = "APPLICABILITY_UNRESOLVED" if info["applicability"] == "UNRESOLVED" else evidence_state
        reference = FIELD_REFERENCES.get(field)
        findings.append({"field": field, "finding": finding, "evidence_state": evidence_state,
                         "kind": "RULE_REVIEW" if reference else "EVIDENCE_REVIEW",
                         "reference": reference, "source": SOURCE if reference else None,
                         **({"description": "Verify date requirements under applicable product rules."}
                            if field == "EXPIRY_DATE" else {})})

    if inspection_date and inspection_date >= date(2026, 9, 21):
        ocr_product = data["ocr"].get("product") or {}
        printed_name = fields["PRODUCT_NAME"]["value"] or ocr_product.get("product_name") or ""
        toiletries = re.search(r"\b(?:tooth[ -]?paste|shampoo|toiletr(?:y|ies)|soap)\b", str(printed_name), re.IGNORECASE)
        if ocr_product.get("product_category") == "COSMETIC" or toiletries:
            findings.append({"field": "Principal display panel", "finding": "COSMETIC_MARKING_REVIEW",
                             "reference": "Rule 6(4A)(d), G.S.R. 826(E)", "source": FOURTH_AMENDMENT})
    if data["imported"] == "YES" and inspection_date and inspection_date >= date(2026, 6, 1):
        reference, source = "Rule 4, Explanation 2, G.S.R. 418(E)", THIRD_AMENDMENT
        if inspection_date >= date(2026, 11, 25):
            reference, source = "CBIC Circular 49/2026-Customs, paragraphs 3–5", CUSTOMS_CIRCULAR
        elif inspection_date >= date(2026, 10, 8):
            reference, source = "DoCA advisory of 8 October 2026, paragraphs 3–4", IMPORT_ADVISORY
        findings.append({"field": "Import labelling stage", "finding": "CLEARANCE_AND_LABELLING_STAGE_REVIEW",
                         "reference": reference, "source": source})
    assessment_coverage = evidence_review_coverage(findings)
    return {"status": assessment_coverage["status"], "assessment_coverage": assessment_coverage, "findings": findings, "coverage": "Partial declaration and evidence checks. Product-specific rules and exemptions require legal review.",
            "inspection_date": inspection_date.isoformat() if inspection_date else None,
            "source": SOURCE}


def image_manifest(inspection):
    return sorted(str(image.id) for image in inspection.active_images)


def matches_assessment(assessment, revision, inspection, version):
    return (
        revision is not None and assessment.revision_id == revision.id
        and assessment.evidence_revision == inspection.evidence_revision
        and not assessment.result.get("legacy")
        and assessment.legal_version == version == assessment.result.get("legal_version")
        and assessment.result.get("image_ids") == image_manifest(inspection)
    )


def lock_requirement(assessment, decision, has_history):
    if assessment is None:
        return "ASSESSMENT_STALE" if has_history else "ASSESSMENT_MISSING"
    if decision is None:
        return "DECISION_MISSING"
    if assessment.result["status"] == "INCONCLUSIVE":
        return "ACKNOWLEDGMENT_REQUIRED"
    return "READY"


async def current_assessment_decision(db, inspection, version):
    """The assessment that matches today's evidence and ruleset, and the officer's latest decision on it."""
    revision = await current_revision(db, inspection)
    assessment = None
    if revision is not None and inspection.assessment_state == "CURRENT":
        candidate = await db.scalar(select(Assessment).where(
            Assessment.revision_id == revision.id, Assessment.evidence_revision == inspection.evidence_revision,
            Assessment.legal_version == version))
        if candidate is not None and matches_assessment(candidate, revision, inspection, version):
            assessment = candidate
    decision = None
    if assessment is not None:
        decision = await db.scalar(select(OfficerDecision).where(
            OfficerDecision.assessment_id == assessment.id,
            OfficerDecision.inspection_id == inspection.id,
            OfficerDecision.officer_id == inspection.officer_id,
        ).order_by(OfficerDecision.sequence.desc()).limit(1))
    return revision, assessment, decision


async def validate_lock(db, inspection, actor, request, version):
    revision, assessment, decision = await current_assessment_decision(db, inspection, version)
    prior = assessment is not None or await db.scalar(select(Assessment.id).join(DeclarationRevision).where(
        DeclarationRevision.inspection_id == inspection.id).limit(1)) is not None
    requirement = lock_requirement(assessment, decision, prior)
    errors = {
        "ASSESSMENT_MISSING": "Run a system assessment before locking",
        "ASSESSMENT_STALE": "Reassess current declarations and evidence before locking",
        "DECISION_MISSING": "The assigned officer must record a current final decision before locking",
    }
    if requirement in errors:
        raise HTTPException(409, errors[requirement])
    if request and ((request.assessment_id and request.assessment_id != assessment.id)
                    or (request.decision_id and request.decision_id != decision.id)):
        raise HTTPException(409, "Assessment or decision changed. Reload the dossier.")
    if requirement == "ACKNOWLEDGMENT_REQUIRED":
        if actor.role != "OFFICER" or not actor.officer_profile or actor.officer_profile.id != inspection.officer_id:
            raise HTTPException(403, "The assigned officer must acknowledge the inconclusive assessment")
        if not request or not request.acknowledge_inconclusive or request.assessment_id != assessment.id or request.decision_id != decision.id:
            raise HTTPException(409, "Acknowledge the current inconclusive assessment before locking")
        await create_audit_log(db, actor.id, "INCONCLUSIVE_ACKNOWLEDGED", inspection.id,
                               {"assessment_id": str(assessment.id), "decision_id": str(decision.id),
                                "legal_version": version, "coverage": assessment.result.get("coverage")})
    return {"assessment_id": str(assessment.id), "decision_id": str(decision.id),
            "declaration_revision": revision.number, "evidence_revision": assessment.evidence_revision,
            "image_ids": assessment.result["image_ids"], "legal_version": assessment.result["legal_version"]}


async def audit_page(db, inspection_id, *, limit=None, before=None):
    query = select(AuditLog).where(AuditLog.inspection_id == inspection_id)
    if before is not None:
        query = query.where(AuditLog.mutation_order < before)
    if limit is not None:
        logs = (await db.scalars(query.order_by(AuditLog.mutation_order.desc()).limit(limit + 1))).all()
        cursor = logs[limit - 1].mutation_order if len(logs) > limit else None
        logs = reversed(logs[:limit])
    else:
        logs = (await db.scalars(query.order_by(AuditLog.mutation_order))).all()
        cursor = None
    return {"items": [{"actor": e.user_id, "event": e.action, "at": e.timestamp,
                        "details": e.metadata_col, "order": e.mutation_order} for e in logs], "before": cursor}


async def history(db, inspection, *, audit_limit=None, include_activity=True, include_field_provenance=False):
    version = await active_ruleset(db)
    current = await current_revision(db, inspection)
    revisions = (await db.execute(select(DeclarationRevision.number, DeclarationRevision.created_at)
                 .where(DeclarationRevision.inspection_id == inspection.id)
                 .order_by(DeclarationRevision.number.desc()))).all()
    rows = (await db.execute(select(Assessment, DeclarationRevision.number)
            .join(DeclarationRevision, Assessment.revision_id == DeclarationRevision.id)
            .where(DeclarationRevision.inspection_id == inspection.id)
            .order_by(DeclarationRevision.number.desc(), Assessment.evidence_revision.desc().nulls_last(),
                      Assessment.created_at.desc(), Assessment.id))).all()
    assessments = []
    current_assessment = None
    for assessment, number in rows:
        state = "LEGACY" if assessment.result.get("legacy") else "HISTORICAL"
        if inspection.assessment_state == "CURRENT" and matches_assessment(assessment, current, inspection, version):
            state = "CURRENT"
            current_assessment = assessment
        assessments.append({"id": assessment.id, "revision": number, "result": assessment.result,
                            "evidence_revision": assessment.evidence_revision, "state": state, "at": assessment.created_at})
    decisions = (await db.scalars(select(OfficerDecision).where(OfficerDecision.inspection_id == inspection.id)
                                  .order_by(OfficerDecision.sequence.desc()))).all()
    current_decision = next((d for d in decisions if current_assessment and d.assessment_id == current_assessment.id
                             and d.officer_id == inspection.officer_id), None)
    current_decision_id = current_decision.id if current_decision else None
    assessment_state = ("CURRENT" if current_assessment else "LEGACY" if inspection.assessment_state == "LEGACY"
                        else "STALE" if rows else "PENDING")
    attempts = []
    audit = {"items": [], "before": None}
    if include_activity:
        audit = await audit_page(db, inspection.id, limit=audit_limit)
        attempts = (await db.scalars(select(ExtractionAttempt).where(ExtractionAttempt.inspection_id == inspection.id)
                                      .order_by(ExtractionAttempt.created_at.desc(), ExtractionAttempt.id))).all()
    data = revision_data(current)
    fields = effective_fields(data)
    if include_field_provenance:
        for item in data["ocr"].get("declarations", []):
            if item["field_name"] in fields:
                fields[item["field_name"]]["ocr"] = item
    return {"revision": current.number if current else 0, "fields": fields, "catalogue": FIELDS,
            "active_legal_version": version, "officer_id": inspection.officer_id,
            "imported": data["imported"], "reasons": REASONS, "assessments": assessments,
            "assessment_state": assessment_state, "evidence_revision": inspection.evidence_revision,
            "current_assessment_id": current_assessment.id if current_assessment else None,
            "current_decision_id": current_decision_id,
            "lock_requirement": lock_requirement(current_assessment, current_decision, bool(rows)),
            "revisions": [{"number": number, "at": at} for number, at in revisions],
            "attempts": [{"id": a.id, "status": a.status, "at": a.created_at, "details": a.details,
                          "evidence_revision": a.evidence_revision} for a in attempts],
            "decisions": [{"id": d.id, "assessment_id": d.assessment_id, "officer_id": d.officer_id,
                           "outcome": d.outcome, "reason": d.reason, "explanation": d.explanation, "at": d.created_at,
                           "sequence": d.sequence, "current": d.id == current_decision_id} for d in decisions],
            "locked": inspection.review_status == "LOCKED",
            "audit": audit["items"], "audit_before": audit["before"]}


async def lock_by_identifier(db, identifier, *, locked_only=False, officer_id=None):
    try:
        expression = Inspection.id == UUID(str(identifier))
    except ValueError:
        expression = Inspection.inspection_code == identifier
    query = select(Inspection).where(expression)
    if officer_id is not None:
        query = query.where(Inspection.officer_id == officer_id)
    if locked_only:
        query = query.where(Inspection.review_status == "LOCKED")
    return await db.scalar(query.with_for_update().execution_options(populate_existing=True))


async def lock_dossier(db, identifier, actor, request):
    from app.services.inspection_service import writable_inspection

    version = await active_ruleset(db, serialize=True)
    inspection = await writable_inspection(db, actor, identifier)
    details = await validate_lock(db, inspection, actor, request, version)
    previous = inspection.review_status
    inspection.review_status = "LOCKED"
    inspection.dossier_generation += 1
    await create_audit_log(db, actor.id, "LOCKED", inspection.id,
                           {"previous": previous, "new": "LOCKED", **details})


async def unlock_dossier(db, identifier, actor, reason):
    # Unlock is an operational action reserved for the assigned officer.
    if actor.role != "OFFICER" or not actor.officer_profile:
        raise HTTPException(403, "Assigned officer required")
    if not reason.strip():
        raise HTTPException(422, "Reason required")
    row = await lock_by_identifier(db, identifier.strip(), locked_only=True, officer_id=actor.officer_profile.id)
    if row is None:
        return
    event = await db.scalar(select(AuditLog).where(AuditLog.inspection_id == row.id, AuditLog.action == "LOCKED")
                            .order_by(AuditLog.mutation_order.desc()).limit(1))
    previous = (event.metadata_col or {}).get("previous") if event else None
    row.review_status = previous if previous in {"PENDING", "NOT_REQUIRED", "REVIEWED", "REJECTED"} else "PENDING"
    row.dossier_generation += 1
    await create_audit_log(db, actor.id, "UNLOCKED", row.id,
                           {"previous": "LOCKED", "new": row.review_status, "reason": reason.strip()})


async def reassign(db, inspection, target_id, actor, reason):
    """Transfer an unlocked dossier under the ADMIN-only policy."""
    if actor.role != "ADMIN" or not actor.is_active:
        raise HTTPException(403, "Administrator required")
    row = await lock_by_identifier(db, inspection.id)
    if row is None:
        raise HTTPException(404, "Inspection not found")
    target = await db.get(Officer, target_id)
    from app.models.user import User
    account = await db.get(User, target.user_id) if target else None
    if not account or not account.is_active or account.role != "OFFICER" or not reason.strip():
        raise HTTPException(422, "Active officer and reason required")
    if row.review_status == "LOCKED" or row.officer_id == target_id:
        raise HTTPException(409, "Invalid reassignment state")
    previous = str(row.officer_id) if row.officer_id else None
    row.officer_id = target_id
    row.dossier_generation += 1
    await create_audit_log(db, actor.id, "REASSIGNED", row.id, {"previous": previous, "new": str(target_id), "reason": reason.strip()})
