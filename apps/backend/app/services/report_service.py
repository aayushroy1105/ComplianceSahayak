from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select
from fastapi import HTTPException
from datetime import datetime, timezone
from app.models.report import Report
from app.models.user import User
from app.services.inspection_service import get_inspection, writable_inspection
from app.services.inspection_projection import declaration_summaries
from app.services.workflow import history
from app.repositories.audit_repository import create_audit_log
from app.services.storage_service import storage_service

PHOTO_STATUS_LABELS = {"DETECTED": "Detected", "NOT_DETECTED_IN_PHOTOS": "Not detected in these photos",
                       "OFFICER_MUST_VERIFY": "Officer must verify", "OBSERVATION": "Observation"}

async def generate_markdown_report(db, inspection) -> bytes:
    md = []
    md.append(f"# Inspection Report: {inspection.inspection_code}")
    md.append(f"**Generated At:** {datetime.now(timezone.utc).isoformat()}")
    md.append("---")
    
    # 1-7: Metadata
    md.append("## 1. Inspection Metadata")
    md.append(f"- **Inspection ID:** {inspection.id}")
    md.append(f"- **Date:** {inspection.inspection_date}")
    loc_text = inspection.location_text or 'N/A'
    md.append(f"- **Location:** {loc_text} (Lat: {inspection.latitude}, Lng: {inspection.longitude})")
    md.append(f"- **Officer Notes:** {inspection.officer_notes or 'None'}")
    
    prod = getattr(inspection, 'product', None)
    summary = (await declaration_summaries(db, [inspection]))[inspection.id]
    prod_name = summary["product_name_ai"] or getattr(prod, 'product_name', getattr(prod, 'name', None)) or 'Unknown'
    manuf_name = summary["manufacturer_name"] or 'Unrecorded'
    source_label = {"OCR": "extracted, unconfirmed", "OFFICER": "officer entry", "REGISTERED": "registered"}
    if source := summary["manufacturer_source"]:
        manuf_name += f" ({source_label[source]})"
    md.append(f"- **Product:** {prod_name}")
    md.append(f"- **Manufacturer:** {manuf_name}")
    md.append(f"- **Product category:** {summary['product_category_ai'] or 'UNKNOWN'}")
    
    # Model Versions
    md.append("\n## 2. Model Versions")
    md.append(f"- OCR Version: {inspection.ocr_version or 'N/A'}")
    md.append(f"- Rule Engine Version: {inspection.rule_engine_version or 'N/A'}")
    
    # Compliance & Review Status
    md.append("\n## 3. Inspection Status")
    md.append(f"- **Extraction:** {inspection.processing_status}")
    md.append(f"- **Dossier lock:** {'Locked' if inspection.review_status == 'LOCKED' else 'Unlocked'}")
    md.append(f"- **Review Required:** {inspection.review_required}")
    md.append(f"- **Review Reason:** {inspection.review_reason or 'N/A'}")
    
    # Extracted Declarations
    md.append("\n## 4. Extracted Declarations")
    if inspection.active_declarations:
        for d in inspection.active_declarations:
            address = getattr(d, "address", None)
            value = f"{str(d.raw_value).rstrip(' ,')}, {address}" if d.raw_value and address else d.raw_value
            md.append(f"- **{d.field_name}**: {value} (Confidence: {d.confidence})")
    else:
        md.append("*No declarations extracted.*")
        
    # Violations & Corrective Actions
    md.append("\n## 5. Historical Findings & Corrective Actions")
    if inspection.violations:
        for v in inspection.violations:
            md.append(f"### Violation: {v.violation_code}")
            md.append(f"- **Rule ID:** {v.rule_id} (Version: {v.rule_version})")
            md.append(f"- **Severity:** {v.severity}")
            md.append(f"- **Description:** {v.description}")
            md.append(f"- **Status:** {v.status}")
            md.append(f"- **Evidence Refs:** {', '.join(v.evidence_references)}")
            
            if v.corrective_actions:
                md.append("**Corrective Actions:**")
                for ca in v.corrective_actions:
                    md.append(f"  - {ca.action_text} (Status: {ca.status})")
            else:
                md.append("**Corrective Actions:** None")
    else:
        md.append("*No historical findings recorded.*")
        
    # Evidence
    md.append("\n## 6. Evidence")
    if inspection.active_evidence:
        for e in inspection.active_evidence:
            md.append(f"- **ID:** {e.evidence_id_ai} | **Type:** {e.evidence_type} | **Rule:** {e.rule_id}")
            if e.ocr_text:
                md.append(f"  - OCR Text: {e.ocr_text}")
    else:
        md.append("*No evidence logged.*")
        
    # Images
    md.append("\n## 7. Inspection Images")
    if inspection.active_images:
        for img in inspection.active_images:
            md.append(f"- {img.image_type} Image: `{img.original_filename}` ({img.id})")  # no server paths
    else:
        md.append("*No images uploaded.*")
        
    if inspection.archived_images:
        md.append("### Archived images")
        for img in inspection.archived_images:
            md.append(f"- {img.id} · {img.original_filename} · archived at evidence revision {img.archived_revision}")

    return "\n".join(md).encode('utf-8')

async def generate_report_for_inspection(db: AsyncSession, current_user: User, inspection_id: str) -> Report:
    # 1. Get inspection (This handles authorization)
    inspection = await writable_inspection(db, current_user, inspection_id)
    
    # 2. Check if previous report exists to increment version
    query = select(Report).where(Report.inspection_id == inspection.id).order_by(Report.version.desc())
    result = await db.execute(query)
    last_report = result.scalars().first()
    new_version = (last_report.version + 1) if last_report else 1
    
    # 3. Generate Markdown content
    md_bytes = await generate_markdown_report(db, inspection)
    
    md_bytes += await workflow_summary(db, inspection)

    # 4. Save file via StorageService
    filename = f"report_{inspection.inspection_code}_v{new_version}.md"
    storage_path = await storage_service.save_file(md_bytes, filename)
    
    # 5. Create DB Record
    report = Report(
        inspection_id=inspection.id,
        report_path=storage_path,
        report_type="MARKDOWN",
        version=new_version,
        generated_by=current_user.id
    )
    
    db.add(report)
    await create_audit_log(db, current_user.id, "REPORT_GENERATED", inspection.id, {"version": new_version})
    await db.commit()
    await db.refresh(report)
    
    return report

async def get_latest_report_for_inspection(db: AsyncSession, current_user: User, inspection_id: str) -> Report:
    # Authorize
    inspection = await get_inspection(db, current_user, inspection_id)
    
    query = select(Report).where(Report.inspection_id == inspection.id).order_by(Report.version.desc())
    result = await db.execute(query)
    report = result.scalars().first()
    
    if not report:
        raise HTTPException(status_code=404, detail="Report not found for this inspection")
        
    return report

async def workflow_summary(db, inspection):
    view = await history(db, inspection, include_activity=False)
    lines = ["", "## Officer review", f"Declaration revision {view['revision']}", f"Evidence revision {view['evidence_revision']}", f"Imported product: {view['imported']}"]
    for key, field in view["fields"].items():
        lines.append(f"- {key}: {field['value'] or 'Unrecorded'} ({field['applicability']})")
    current = next((a for a in view["assessments"] if a["id"] == view["current_assessment_id"]), None)
    decision = next((d for d in view["decisions"] if d["id"] == view["current_decision_id"]), None)
    status = current["result"]["status"] if current else view["assessment_state"].title()
    lines.append(f"Officer decision: {decision['outcome'] if decision else 'Pending'}")
    lines.append(f"System assessment: {status}")
    lines.append(f"Active legal ruleset: {view['active_legal_version']}")
    if current:
        lines.append(f"Legal version: {current['result']['legal_version']}")
        if current['result'].get('coverage'):
            lines.append(f"Assessment coverage: {current['result']['coverage']}")
        if coverage := current["result"].get("assessment_coverage"):
            counts = coverage["counts"]
            lines.append(
                f"Recorded findings: {counts['PASS']} passed, {counts['FAIL']} failed, "
                f"{counts['INCONCLUSIVE']} unresolved, {counts['NOT_ASSESSED']} not assessed, "
                f"{counts['NOT_APPLICABLE']} not applicable"
            )
            if not coverage["approved_scope_complete"]:
                lines.append("Approved legal scope is incomplete. Counts cover recorded findings only.")
        if reason := current['result'].get('outcome_reason'):
            lines.append(f"Assessment rationale: {reason}")
        findings = current['result'].get('findings', [])
        if checklist := [f for f in findings if f.get("kind") == "checklist"]:
            findings = [f for f in findings if f.get("kind") != "checklist"]
        for finding in findings:
            reference, source = finding.get('reference'), finding.get('source')
            citation = f" [{reference}]({source})" if reference and source else f" {reference}" if reference else ""
            if filename := finding.get("source_document"):
                citation += f" ({filename}, PDF page {finding['pdf_page']})"
            outcome = finding.get("requirement_outcome")
            label = f"{outcome} · " if outcome else ""
            status = PHOTO_STATUS_LABELS.get(finding.get("finding"), finding.get("finding", "REVIEW"))
            lines.append(f"- {finding.get('title') or finding.get('field') or 'Finding'}: {label}{status}{citation}")
            if explanation := finding.get("description"):
                lines.append(f"  - Applicability review: {explanation}")
        if checklist:
            lines.append("Officer checklist. Photos cannot settle these; check them on the package or in records:")
            lines.extend(f"- {f['title']}: {f['reference']} ({f['source_document']}, PDF page {f['pdf_page']})"
                         for f in checklist)
    elif view["assessments"]:
        previous = view["assessments"][0]
        lines.append(f"Previous system assessment: {previous['result']['status']} (revision {previous['revision']}, "
                     f"legal version {previous['result'].get('legal_version') or 'unverified'})")
    if decision and decision["reason"]:
        lines.append(f"Decision reason: {decision['reason']} {decision['explanation'] or ''}")
    for previous in view["decisions"]:
        if not previous["current"]:
            lines.append(f"Historical officer decision: {previous['outcome']} (sequence {previous['sequence']})")
    return ("\n".join(lines) + "\n").encode()
