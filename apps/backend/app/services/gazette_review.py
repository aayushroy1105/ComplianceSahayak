"""Evidence review using a versioned, page-cited subset of the supplied Gazette."""
from datetime import date, datetime
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.assessment_coverage import evidence_review_coverage

def load_catalogue(filename, generation, label="PCR Gazette review"):
    content = (Path(__file__).resolve().parents[1] / "legal" / filename).read_bytes()
    digest = sha256(content).hexdigest()
    return f"{label} v{generation} {digest[:12]}", digest, json.loads(content)


VERSION, CATALOGUE_SHA256, CATALOGUE = load_catalogue("gazette_review_v4.json", 4, "PCR PROVISIONAL Gazette review")
CATALOGUES = {VERSION: (CATALOGUE_SHA256, CATALOGUE)}
# Earlier catalogues stay loadable so that stored assessments keep their meaning.
V3_VERSION, v3_digest, v3_catalogue = load_catalogue("gazette_review.json", 3)
PREVIOUS_VERSION, previous_digest, previous_catalogue = load_catalogue("gazette_review_v2.json", 2)
CATALOGUES.update({V3_VERSION: (v3_digest, v3_catalogue), PREVIOUS_VERSION: (previous_digest, previous_catalogue)})

# Rules that apply to retail packages generally; the others depend on a category the photos cannot confirm.
GENERAL_CONTEXTS = ("retail", "imported-retail")

PHOTO_STATUS_NOTES = {
    "DETECTED": "A value was read from the photos. Its wording, format and correctness are not checked.",
    "NOT_DETECTED_IN_PHOTOS": "Not detected in these photos. This is not a finding of a violation: "
                              "check the package.",
    "OFFICER_MUST_VERIFY": "The officer must verify this on the package.",
}


def photo_status(provision, observed, ocr, applicability):
    """What the photos show for one rule. It never says whether the rule is met."""
    if applicability == "UNRESOLVED" and provision["context"] not in GENERAL_CONTEXTS:
        return "OFFICER_MUST_VERIFY", (f"{PHOTO_STATUS_NOTES['OFFICER_MUST_VERIFY']} "
                                       "First check whether this rule applies to the product.")
    if any(entry["value"] and entry["source"] == "OCR" and not entry["uncertain"] for entry in observed.values()):
        return "DETECTED", PHOTO_STATUS_NOTES["DETECTED"]
    reason = None
    if not observed:
        reason = "This rule cannot be read from extracted values."
    elif "declarations" not in ocr:
        reason = "No current reading of the photos is available."
    elif any(entry["value"] for entry in observed.values()):
        reason = "The value is uncertain or was entered by an officer."
    elif ocr.get("failed_photos"):
        reason = "At least one photo could not be read."
    elif provision.get("conditional"):
        reason = provision["conditional"]
    if reason:
        return "OFFICER_MUST_VERIFY", f"{PHOTO_STATUS_NOTES['OFFICER_MUST_VERIFY']} {reason}"
    return "NOT_DETECTED_IN_PHOTOS", PHOTO_STATUS_NOTES["NOT_DETECTED_IN_PHOTOS"]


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
        "scope-check": ("UNRESOLVED", "Check whether this scope condition or exemption applies to this package."),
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
        if version == VERSION:
            status, note = photo_status(provision, observed, ocr, applicability)
            findings[-1]["title"] = provision["title"]
            findings[-1]["group"] = (0 if provision["context"] in GENERAL_CONTEXTS
                                     else 1 if provision["context"] == "scope-check" else 2)
            findings[-1]["finding"] = status
            findings[-1]["description"] = f"{note} {findings[-1]['description']}"
    findings.sort(key=lambda finding: finding.get("group", 0))  # general retail rules first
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
