"""Expose the draft's evidence requirements without running synthetic predicates."""

from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from app.services.assessment_coverage import evidence_review_coverage


RULES_PATH = Path(__file__).resolve().parents[4] / "docs/legal/uq-001-uq-002/draft-ruleset-v1/rules.json"
CONTENT = RULES_PATH.read_bytes()
SHA256 = sha256(CONTENT).hexdigest()
VERSION = f"PCR provisional review v1 {SHA256[:16]}"
DRAFT = json.loads(CONTENT)


def review(inspection_date):
    if isinstance(inspection_date, datetime):
        if inspection_date.tzinfo is not None:
            inspection_date = inspection_date.astimezone(ZoneInfo("Asia/Kolkata"))
        inspection_date = inspection_date.date()
    event_date = inspection_date.isoformat() if inspection_date else None
    findings = []
    for rule in DRAFT["records"]:
        if rule["kind"] != "obligation":
            continue
        start = rule["effective_from"]
        end = rule["effective_to_exclusive"]
        if event_date and ((start and event_date < start) or (end and event_date >= end)):
            continue
        primary = rule["source_bindings"][0]
        findings.append({
            "provision_id": rule["candidate_id"],
            "field": rule["provision"],
            "reference": primary["clause"],
            "source": primary["locator"],
            "source_document": primary["source_id"],
            "source_sha256": primary["sha256"],
            "pdf_page": primary["pages"][0],
            "source_bindings": rule["source_bindings"],
            "effective_date": start,
            "requirement": rule["decision"],
            "description": rule["unresolved_review"],
            "finding": "QUARANTINED" if rule["category"] == "C" else "PROVISIONAL_REVIEW_REQUIRED",
            "applicability": "UNRESOLVED",
        })
    coverage = evidence_review_coverage(findings)
    return {
        "status": coverage["status"],
        "assessment_coverage": coverage,
        "outcome_reason": "The provisional ruleset provides research findings for manual review. "
                          "It does not determine legal compliance on a real dossier.",
        "coverage": f"Provisional research through {DRAFT['cutoff']}. Verify the event date and applicable law.",
        "catalogue_sha256": SHA256,
        "inspection_date": event_date,
        "findings": findings,
    }
