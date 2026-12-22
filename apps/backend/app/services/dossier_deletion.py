from pathlib import Path
from tempfile import mkdtemp

from fastapi import HTTPException
from sqlalchemy import delete, select

from app.core.config import settings
from app.models import (
    Assessment, AuditLog, CorrectiveAction, Declaration, DeclarationRevision, EnforcementNotice,
    Evidence, ExtractionAttempt, Inspection, InspectionImage, LegalReference, OCRResult,
    OfficerDecision, RemediationAssessment, Report, Violation,
)
from app.services.inspection_service import get_inspection
from app.services.storage_service import storage_service


def can_delete_dossier(actor, inspection):
    return bool(
        settings.DEMO_DOSSIER_DELETE_ENABLED and actor.role == "OFFICER"
        and actor.officer_profile and inspection.officer_id == actor.officer_profile.id
        and inspection.processing_status != "PROCESSING"
    )


async def delete_dossier(db, actor, identifier):
    if not settings.DEMO_DOSSIER_DELETE_ENABLED:
        raise HTTPException(404, "Inspection not found")
    if actor.role != "OFFICER" or not actor.officer_profile:
        raise HTTPException(403, "Assigned officer required")
    inspection = await get_inspection(db, actor, identifier, for_update=True)
    if not can_delete_dossier(actor, inspection):
        raise HTTPException(409, "Wait for inspection processing to finish")
    dossier_id = inspection.id
    if await db.scalar(select(RemediationAssessment.id).where(
        RemediationAssessment.inspection_id == dossier_id
    ).limit(1)):
        raise HTTPException(409, "This dossier contains protected remediation assessment history")

    root = storage_service.upload_dir.resolve()
    targets = set()
    retained_names = set()
    for model, column in ((InspectionImage, InspectionImage.storage_path), (Report, Report.report_path)):
        rows = await db.execute(select(model.inspection_id, column))
        for owner, value in rows:
            path = Path(value)
            if owner != dossier_id:
                retained_names.add(path.name)
                continue
            upload = root / path.name
            if (upload.is_symlink() or (upload.exists() and not upload.is_file())
                    or (path.is_absolute() and path.parent.resolve() != root)
                    or (not path.is_absolute() and path.parent != Path(settings.UPLOAD_DIR))):
                raise HTTPException(409, "Dossier contains a file outside the demo evidence store")
            if upload.exists():
                targets.add(upload)

    assessments = select(Assessment.id).join(DeclarationRevision).where(
        DeclarationRevision.inspection_id == dossier_id)
    # Delete referencing rows before their parents. Keep shared product and user records.
    await db.execute(delete(OfficerDecision).where(OfficerDecision.inspection_id == dossier_id))
    await db.execute(delete(Assessment).where(Assessment.id.in_(assessments)))
    for model in (
        DeclarationRevision, ExtractionAttempt, Evidence, LegalReference, CorrectiveAction, OCRResult,
        Declaration, Violation, InspectionImage, Report, EnforcementNotice, AuditLog,
    ):
        await db.execute(delete(model).where(model.inspection_id == dossier_id))
    await db.execute(delete(Inspection).where(Inspection.id == dossier_id))

    stage = None
    moved = []
    try:
        for path in sorted(targets):
            if path.name in retained_names:
                continue
            if stage is None:
                stage = Path(mkdtemp(prefix=f".delete-{dossier_id}-", dir=root))
            path.rename(stage / path.name)
            moved.append(path)
        await db.commit()
    except BaseException:
        for path in reversed(moved):
            (stage / path.name).rename(path)
        if stage is not None:
            stage.rmdir()
        raise

    if stage is not None:
        for path in moved:
            (stage / path.name).unlink()
        stage.rmdir()
