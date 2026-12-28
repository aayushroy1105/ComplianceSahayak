from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from sqlalchemy import delete
from typing import Union
from fastapi import HTTPException
from uuid import UUID
import asyncio
import logging
import os

logger = logging.getLogger(__name__)

from app.models.inspection import Inspection
from app.models.declaration import Declaration
from app.models.violation import Violation
from app.models.evidence import Evidence
from app.models.legal_reference import LegalReference
from app.models.corrective_action import CorrectiveAction
from app.models.audit_log import AuditLog
from app.models.user import User
from app.models.workflow import ExtractionAttempt
from app.core.config import settings

from app.clients.ai_client import AIServiceClient
from app.services.inspection_service import authorize_inspection_access, get_inspection, writable_inspection
from app.services import workflow

async def process_inspection_analysis(
    db: AsyncSession,
    inspection_id: Union[UUID, str],
    current_user: User,
    ai_client: AIServiceClient
) -> Inspection:
    
    inspection = await writable_inspection(db, current_user, inspection_id)
    if inspection.processing_status == "PROCESSING":
        raise HTTPException(409, "Inspection is already being processed")

    images = sorted(inspection.active_images, key=lambda image: image.uploaded_at)
    if not images:
        raise HTTPException(400, "No images uploaded for this inspection")

    insp_id, insp_code = inspection.id, inspection.inspection_code
    actor_user_id = current_user.id
    generation = inspection.dossier_generation
    evidence_revision = inspection.evidence_revision
    expected = await workflow.current_revision(db, inspection)
    expected_revision_id = expected.id if expected else None
    image_ids = [str(image.id) for image in images]
    metadata = {"image_ids": image_ids}
    if inspection.location_text:
        metadata["location"] = inspection.location_text
    files = [(image.storage_path, image.original_filename or f"image_{image.image_type}.jpg",
              image.mime_type or "image/jpeg") for image in images]
    await db.commit()

    ai_response = None
    failure = None
    try:
        images_data = await asyncio.to_thread(_read_images, files)
        ai_response = await ai_client.analyze(images_data=images_data, scan_id=insp_code, metadata=metadata)
    except Exception as error:
        logger.warning("OCR extraction failed for inspection %s (%s)", insp_id, type(error).__name__)
        failure = "OCR_SERVICE_ERROR"

    if ai_response:
        # Older extraction workers can still return the retired declaration.
        ai_response = ai_response.model_copy(update={
            "declarations": [item for item in ai_response.declarations if item.field_name != "PACKER"],
            "evidence": [item for item in ai_response.evidence if item.declaration_reference != "PACKER"],
        })
    inspection = await workflow.lock_by_identifier(db, insp_id)
    if inspection is None:
        raise HTTPException(404, "Inspection not found")
    await db.refresh(current_user, ["role", "is_active", "officer_profile"])
    stale = None
    try:
        if not current_user.is_active or current_user.role != "OFFICER" or not current_user.officer_profile:
            raise HTTPException(403, "Assigned officer required")
        authorize_inspection_access(current_user, inspection)
    except HTTPException as exc:
        stale = exc
    previous = await workflow.current_revision(db, inspection)
    if (inspection.dossier_generation != generation or inspection.evidence_revision != evidence_revision
            or inspection.review_status == "LOCKED" or (previous.id if previous else None) != expected_revision_id):
        stale = stale or HTTPException(409, "Dossier changed during extraction. Retry using current evidence.")

    details = {"image_ids": image_ids}
    if ai_response:
        details["upstream_status"] = ai_response.extraction_outcome
        details["review_reason"] = ai_response.review_reason
        details["diagnostics"] = ai_response.extraction_diagnostics
    if stale:
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, "STALE", details)
        await db.commit()
        raise stale
    gate, invalid_provenance = publication_gate(None if failure else ai_response, image_ids)
    if gate == "FAILED":
        details["reason"] = failure or ai_response.review_reason or "OCR_FAILED"
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, "FAILED", details)
        if inspection.processing_status != "COMPLETED":
            inspection.processing_status = "FAILED"
        await db.commit()
        raise HTTPException(502, "OCR extraction failed. Previous evidence was preserved.")
    if gate == "PARTIAL":
        if invalid_provenance:
            details["reason"] = "UNRECOGNIZED_SOURCE_IMAGE"
        details["proposed_output"] = _snapshot(ai_response)
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, "PARTIAL", details)
        await db.commit()
        raise HTTPException(422, "OCR extraction incomplete. Previous evidence was preserved.")

    # A photo that could not be read must not discard the others: publish, and name it.
    attempt_status = "SUCCESS"
    failed = [item for item in (ai_response.extraction_diagnostics or {}).get("images", [])
              if item.get("image_id") in image_ids]
    if failed:
        attempt_status = "PARTIAL"
        details["failed_photos"] = [
            {"number": image_ids.index(item["image_id"]) + 1, "reason": item.get("reason"),
             "filename": files[image_ids.index(item["image_id"])][1]} for item in failed]

    data = workflow.revision_data(previous)
    before = workflow.effective_fields(data)
    extracted = _snapshot(ai_response)
    extracted["evidence_revision"] = evidence_revision
    extracted["image_ids"] = image_ids
    if extracted == data["ocr"]:
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, attempt_status,
                              {**details, "reused_revision": previous.number})
        await db.commit()
        return await get_inspection(db, current_user, insp_id)

    savepoint = await db.begin_nested()
    try:
        data["ocr"] = extracted
        after = workflow.effective_fields(data)
        changes = {name: {"previous": before[name], "new": field} for name, field in after.items() if field != before[name]}
        await workflow.record_revision(db, inspection, current_user, data, "DECLARATIONS_EXTRACTED",
                                      {"images": image_ids, "fields": len(ai_response.declarations), "changes": changes})
        # 5. Persist Results (Idempotent cleanup first)
        await _cleanup_previous_analysis(db, inspection.id)
        
        import uuid as _uuid_mod

        # Build the set of valid image UUIDs for this inspection.
        # Only these are legitimate values for source_image_id.
        valid_image_ids = {img.id for img in images}

        def _resolve_source_image_id(raw_val):
            """Resolve the AI's source_image_id to a verified InspectionImage UUID.

            Returns the UUID if raw_val is a valid UUID that belongs to this
            inspection's image set.  Returns None otherwise — we must not
            fabricate an association to an arbitrary image.
            """
            if not raw_val:
                return None
            try:
                parsed = _uuid_mod.UUID(str(raw_val))
            except ValueError:
                # Not a UUID at all (e.g. inspection_code string).
                return None
            if parsed in valid_image_ids:
                return parsed
            # Valid UUID format but does not belong to this inspection's images.
            return None

        # Save Declarations
        decl_by_field = {}
        for d in ai_response.declarations:
            resolved_decl_img_id = _resolve_source_image_id(d.source_image_id)
            decl_by_field[d.field_name] = (d, resolved_decl_img_id)
            db.add(Declaration(
                inspection_id=inspection.id,
                field_name=d.field_name,
                raw_value=d.raw_value,
                normalized_value=d.normalized_value,
                normalized_unit=d.normalized_unit,
                confidence=d.confidence,
                bounding_box=d.bounding_box,
                extraction_status=d.extraction_status,
                source_image_id=resolved_decl_img_id
            ))
            
        # Resolve Evidence provenance before OCRResult fallback so evidence text
        # grouping uses the same verified image attributions.
        resolved_evidence_items = []
        for e in ai_response.evidence:
            has_explicit_ev_img = e.image_id is not None and str(e.image_id).strip() != ""
            resolved_ev_img_id = _resolve_source_image_id(e.image_id) if has_explicit_ev_img else None
            resolved_ev_bbox = e.bounding_box
            if e.declaration_reference and e.declaration_reference in decl_by_field:
                matched_decl, matched_decl_img_id = decl_by_field[e.declaration_reference]
                if not has_explicit_ev_img and matched_decl_img_id is not None:
                    resolved_ev_img_id = matched_decl_img_id
                if (
                    resolved_ev_bbox is None
                    and resolved_ev_img_id is not None
                    and resolved_ev_img_id == matched_decl_img_id
                ):
                    resolved_ev_bbox = matched_decl.bounding_box
            resolved_evidence_items.append((e, has_explicit_ev_img, resolved_ev_img_id, resolved_ev_bbox))
            
        # Ensure OCR traceability per verified image UUID (never leak unattributed
        # blocks or texts to images[0].id in multi-image inspections).
        import json
        from app.models.ocr_result import OCRResult

        raw_blocks = list(getattr(ai_response, "raw_ocr_blocks", None) or [])
        ocr_conf = ai_response.package_context.context_confidence if ai_response.package_context else 1.0
        if raw_blocks:
            blocks_by_image = {}
            unassigned_blocks = []
            for blk in raw_blocks:
                blk_src = blk.get("source_image_id") if isinstance(blk, dict) else None
                resolved_blk_img_id = _resolve_source_image_id(blk_src)
                if resolved_blk_img_id is not None:
                    blocks_by_image.setdefault(resolved_blk_img_id, []).append(blk)
                elif not blk_src:
                    unassigned_blocks.append(blk)

            if unassigned_blocks:
                if len(images) == 1:
                    blocks_by_image.setdefault(images[0].id, []).extend(unassigned_blocks)
                else:
                    logger.warning(
                        "Skipping %d OCR blocks without verified source_image_id in multi-image inspection %s",
                        len(unassigned_blocks),
                        inspection.id,
                    )

            for img_uuid, img_blocks in blocks_by_image.items():
                db.add(OCRResult(
                    inspection_id=inspection.id,
                    image_id=img_uuid,
                    full_text=json.dumps(img_blocks),
                    confidence=ocr_conf,
                    ocr_model_version=ai_response.model_info.ocr_version
                ))
        else:
            texts_by_image = {}
            unassigned_texts = []
            for e, has_explicit_ev_img, resolved_ev_img_id, _ in resolved_evidence_items:
                if not e.ocr_text:
                    continue
                if resolved_ev_img_id is not None:
                    texts_by_image.setdefault(resolved_ev_img_id, []).append(e.ocr_text)
                elif not has_explicit_ev_img:
                    unassigned_texts.append(e.ocr_text)

            if unassigned_texts:
                if len(images) == 1:
                    texts_by_image.setdefault(images[0].id, []).extend(unassigned_texts)
                else:
                    logger.warning(
                        "Skipping %d unattributed evidence OCR texts in multi-image inspection %s",
                        len(unassigned_texts),
                        inspection.id,
                    )

            for img_uuid, img_texts in texts_by_image.items():
                db.add(OCRResult(
                    inspection_id=inspection.id,
                    image_id=img_uuid,
                    full_text=" ".join(img_texts),
                    confidence=ocr_conf,
                    ocr_model_version=ai_response.model_info.ocr_version
                ))
            
        for e, _, source_image_id, bbox in resolved_evidence_items:
            db.add(Evidence(
                inspection_id=inspection.id,
                image_id=source_image_id,
                evidence_id_ai=e.evidence_id,
                evidence_type=e.evidence_type,
                ocr_text=e.ocr_text,
                bounding_box=bbox,
                description=e.description,
                declaration_reference=e.declaration_reference,
            ))

        # Update Inspection status
        inspection.processing_status = "COMPLETED"
        inspection.compliance_status = None
        inspection.review_status = "PENDING"
        inspection.review_required = True
        inspection.review_reason = "OCR_UNCERTAIN" if ai_response.review_reason == "OCR_UNCERTAIN" else None
        inspection.applicability_status = None
        inspection.applicable_rule_ids = []

        # Product & Context
        inspection.product_name_ai = ai_response.product.product_name
        inspection.product_category_ai = ai_response.product.product_category
        inspection.classification_confidence = ai_response.product.classification_confidence
        inspection.signals = ai_response.product.signals
        inspection.classification_method = ai_response.product.classification_method
        
        inspection.package_context = ai_response.package_context.package_context
        inspection.context_confidence = ai_response.package_context.context_confidence
        inspection.relevant_metadata = ai_response.package_context.relevant_metadata
        
        # Model versions metadata
        inspection.ocr_version = ai_response.model_info.ocr_version
        inspection.classification_model_version = ai_response.model_info.classification_model_version
        inspection.embedding_model_version = ai_response.model_info.embedding_model_version
        inspection.llm_version = ai_response.model_info.llm_version
        inspection.rag_version = ai_response.model_info.rag_version
        inspection.rule_engine_version = ai_response.model_info.rule_engine_version
        inspection.legal_corpus_version = ai_response.model_info.legal_corpus_version
        
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, attempt_status, details)
        await savepoint.commit()
    except Exception:
        logger.exception("OCR publication failed for inspection %s", insp_id)
        await savepoint.rollback()
        await db.refresh(inspection)
        if inspection.processing_status != "COMPLETED":
            inspection.processing_status = "FAILED"
        await _record_attempt(db, inspection, actor_user_id, evidence_revision, "FAILED",
                              {**details, "reason": "PUBLICATION_FAILED"})
        await db.commit()
        raise HTTPException(502, "OCR publication failed. Previous evidence was preserved.")

    await db.commit()
    db.expire(inspection)
    return await get_inspection(db, current_user, insp_id)

def _read_images(files):
    contents = []
    for path, name, content_type in files:
        if not os.path.isabs(path):
            path = os.path.join(settings.ABSOLUTE_UPLOAD_DIR, os.path.basename(path))
        with open(path, "rb") as stream:
            contents.append((name, stream.read(), content_type))
    return contents


def publication_gate(response, image_ids):
    """Return ("FAILED" | "PARTIAL" | "PUBLISH", invalid_provenance). Only PUBLISH saves evidence."""
    if response is None or not response.success or response.extraction_outcome == "FAILED":
        return "FAILED", False
    useful = any(d.extraction_status == "FOUND" and (d.raw_value or d.normalized_value is not None)
                 for d in response.declarations)
    if response.review_reason == "INVALID_IMAGE" or (response.review_reason == "OCR_UNCERTAIN" and not useful):
        return "FAILED", False
    supplied = {d.source_image_id for d in response.declarations if d.source_image_id}
    supplied.update(e.image_id for e in response.evidence if e.image_id)
    supplied.update(str(b["source_image_id"]) for b in (response.raw_ocr_blocks or []) if b.get("source_image_id"))
    invalid_provenance = response.extraction_outcome in ("SUCCESS", "PARTIAL") and not supplied <= set(image_ids)
    return ("PARTIAL" if not useful or invalid_provenance else "PUBLISH"), invalid_provenance


def _snapshot(response):
    values = response.model_dump(mode="json")
    return {key: values[key] for key in
            ("declarations", "evidence", "raw_ocr_blocks", "model_info", "product", "package_context")}


async def _record_attempt(db, inspection, actor_id, evidence_revision, status, details):
    attempt = ExtractionAttempt(inspection_id=inspection.id, actor_id=actor_id,
                                evidence_revision=evidence_revision, status=status, details=details)
    db.add(attempt)
    await db.flush()
    db.add(AuditLog(inspection_id=inspection.id, user_id=actor_id,
                    action={"SUCCESS": "OCR_COMPLETED", "FAILED": "OCR_FAILED",
                            "PARTIAL": "OCR_PARTIAL", "STALE": "OCR_STALE"}[status],
                    metadata_col={"attempt_id": str(attempt.id), "image_count": len(details["image_ids"]),
                                  "evidence_revision": evidence_revision, "reason": details.get("reason")}))


async def _cleanup_previous_analysis(db: AsyncSession, inspection_id: UUID):
    # Declarations
    await db.execute(delete(Declaration).where(Declaration.inspection_id == inspection_id,
                                               Declaration.field_name != "PACKER"))
    # Violations & Evidence mapping
    v_res = await db.execute(select(Violation).where(Violation.inspection_id == inspection_id))
    violations = v_res.scalars().all()
    for v in violations:
        await db.execute(delete(CorrectiveAction).where(CorrectiveAction.violation_id == v.id))
        
    await db.execute(delete(Violation).where(Violation.inspection_id == inspection_id))
    await db.execute(delete(Evidence).where(Evidence.inspection_id == inspection_id,
                                            Evidence.declaration_reference.is_distinct_from("PACKER")))
    await db.execute(delete(LegalReference).where(LegalReference.inspection_id == inspection_id))
    
    from app.models.ocr_result import OCRResult
    await db.execute(delete(OCRResult).where(OCRResult.inspection_id == inspection_id))
    
    await db.flush()
