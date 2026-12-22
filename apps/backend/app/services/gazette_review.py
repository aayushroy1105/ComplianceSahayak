"""Evidence review using a versioned, page-cited subset of the supplied Gazette."""
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.assessment_coverage import evidence_review_coverage

def load_catalogue(filename, generation):
    content = (Path(__file__).resolve().parents[1] / "legal" / filename).read_bytes()
    digest = sha256(content).hexdigest()
    return f"PCR Gazette review v{generation} {digest[:12]}", digest, json.loads(content)


VERSION, CATALOGUE_SHA256, CATALOGUE = load_catalogue("gazette_review.json", 3)
PREVIOUS_VERSION, previous_digest, previous_catalogue = load_catalogue("gazette_review_v2.json", 2)
CATALOGUES = {VERSION: (CATALOGUE_SHA256, CATALOGUE), PREVIOUS_VERSION: (previous_digest, previous_catalogue)}


def review(data, inspection_date, fields, *, version=VERSION):
    digest, catalogue = CATALOGUES[version]
    if isinstance(inspection_date, datetime):
        if inspection_date.tzinfo is not None:
            inspection_date = inspection_date.astimezone(ZoneInfo("Asia/Kolkata"))
        inspection_date = inspection_date.date()
    ocr = data["ocr"]
    product = ocr.get("product") or {}
    package = ocr.get("package_context") or {}
    category = product.get("product_category") or "UNKNOWN"
    context = package.get("package_context") if isinstance(package, dict) else package
    context = context or "UNKNOWN"
    imported = data["imported"]
    has_retail_scope = context == "RETAIL"
    scope = {
        "retail": ("REVIEW_REQUIRED", "Confirm Chapter II scope and applicable exceptions.")
        if has_retail_scope else ("UNRESOLVED", "Retail scope is unverified."),
        "imported-retail": ("NOT_APPLICABLE", "Officer recorded a domestic product.")
        if imported == "NO" else ("REVIEW_REQUIRED", "Confirm Chapter II scope and import evidence.")
        if imported == "YES" and has_retail_scope else ("UNRESOLVED", "Import or retail scope is unverified."),
        "electronics": ("REVIEW_REQUIRED", "Confirm electronic category, retail scope, and any QR alternative.")
        if category == "ELECTRONICS" else ("UNRESOLVED", "Electronic-product scope is unverified."),
        "imported": ("REVIEW_REQUIRED", "Confirm the import labelling stage and the bonded warehouse status.")
        if imported == "YES" else ("NOT_APPLICABLE", "Officer recorded a domestic product.")
        if imported == "NO" else ("UNRESOLVED", "Import status is unverified."),
        "cosmetic": ("REVIEW_REQUIRED", "Inspect the principal display panel and confirm product origin and category.")
        if category == "COSMETIC" else ("UNRESOLVED", "Cosmetics and toiletries scope is unverified."),
        "warranty": ("UNRESOLVED", "Verify warranty servicing and that the part or accessory is not sold to end customers."),
        "grouped-package": ("UNRESOLVED", "Confirm the package composition and applicable Rule 2 definition before using the unit sale price exception."),
        "garment": ("UNRESOLVED", "Confirm garment or hosiery, finished product, and loose or open point-of-sale conditions."),
        "ecommerce": ("REVIEW_REQUIRED", "Inspect the online listing and confirm that the product is imported.")
        if context == "ECOMMERCE" and imported == "YES" else
        ("NOT_APPLICABLE", "The listing provision does not apply to an officer-confirmed domestic product.")
        if imported == "NO" else ("UNRESOLVED", "Package photos do not establish online listing applicability."),
    }
    superseded = {p["supersedes"] for p in catalogue if p["supersedes"] and inspection_date
                  and inspection_date >= date.fromisoformat(p["effective"])}
    extracted = {entry["field_name"]: entry for entry in ocr.get("declarations", [])}
    findings = []
    for provision in catalogue:
        identifier = provision["id"]
        if identifier in superseded:
            continue
        if inspection_date and inspection_date < date.fromisoformat(provision["effective"]):
            continue
        applicability, reasoning = scope[provision["context"]]
        if inspection_date is None:
            applicability, reasoning = "UNRESOLVED", "Inspection date is required to establish commencement."
        if applicability == "NOT_APPLICABLE":
            continue
        keys = ["MANUFACTURER", "IMPORTER"] if provision["field"] == "PARTY" else (
            [provision["field"]] if provision["field"] else []
        )
        observed = {key: {**fields[key], "ocr": extracted.get(key)} for key in keys}
        if not observed or all(not field["value"] for field in observed.values()):
            validation = "INSUFFICIENT_EVIDENCE"
        elif any(field["uncertain"] for field in observed.values()):
            validation = "UNCERTAIN_EVIDENCE"
        else:
            validation = "OBSERVED_REVIEW_REQUIRED"
        findings.append({
            "provision_id": identifier,
            "field": provision["field"],
            "finding": validation,
            "reference": provision["reference"] + ", " + provision["notification"],
            "source_document": provision["source_document"],
            "source_sha256": provision["source_sha256"],
            "pdf_page": provision["pdf_page"],
            "publication_date": provision["publication_date"],
            "effective_date": provision["effective"],
            "verification": provision["verification"],
            "requirement": provision["requirement"],
            "applicability": applicability,
            "description": reasoning,
            "observed": observed,
        })
        if conditions := provision.get("review_conditions"):
            findings[-1]["description"] = f"{reasoning} {conditions}"
    assessment_coverage = evidence_review_coverage(findings)
    return {
        "status": assessment_coverage["status"],
        "assessment_coverage": assessment_coverage,
        "coverage": "Verified excerpts from the supplied Gazette. Full consolidated applicability and exceptions require legal review.",
        "outcome_reason": "Package images and recorded declarations do not establish every applicable legal obligation or exception.",
        "inputs": {
            "product_identity": fields["PRODUCT_NAME"]["value"] or product.get("product_name"),
            "category": category,
            "package_context": context,
            "retail_context_signal": has_retail_scope,
            "imported": imported,
        },
        "catalogue_sha256": digest,
        "inspection_date": inspection_date.isoformat() if inspection_date else None,
        "findings": findings,
    }
