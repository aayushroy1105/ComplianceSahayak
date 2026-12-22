"""Read-only research registry and technical evidence evaluation."""
from datetime import date
from hashlib import sha256
import json
from typing import Annotated
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import Field, model_validator

from app.services.rule_registry import (
    AssessmentInput, Citation, Contract, Evidence, EvidenceKind,
    Identifier, Registry, prepare_assessment,
)

ENGINE_VERSION = "shadow-v1"


class ResearchCatalogue:
    """Own immutable JSON bytes. Each lookup returns a detached projection."""

    def __init__(self, payload: bytes, expected_digest: str):
        self.digest = sha256(payload).hexdigest()
        if self.digest != expected_digest:
            raise ValueError("Research mapping digest mismatch")
        data = json.loads(payload)
        if (data["format"] != "compliancesahayak-phase8-research-mapping/v1"
                or data["production_activation_supported"] is not False
                or data["qualified_legal_approvals"] != 0 or data["executable_predicates"] != 0):
            raise ValueError("Research-only mapping required")
        self.release = (data["research_release_id"], data["archive_sha256"])
        self.parent = (UUID(data["parent_release_id"]), data["parent_release_sha256"])
        self._records = {}
        self.questions = tuple(item["question_id"] for item in data["unresolved_questions"])
        self._operations = tuple(json.dumps(item) for item in data["proposed_amendment_operations"])
        quarantines = {item["issue_id"]: item for item in data["quarantine_entries"]}
        if (len(data["candidates"]), len(data["exemption_records"]), len(self._operations),
                len(self.questions), len(quarantines)) != (43, 12, 9, 6, 79):
            raise ValueError("Unexpected research inventory")
        if (any(item["status"] != "OPEN" for item in data["unresolved_questions"])
                or any(item["blocks_execution"] is not True for item in quarantines.values())):
            raise ValueError("Research blockers must remain open")

        for item in data["candidates"]:
            original = item["research_candidate"]
            if (original["qualified_human_decision"] is not None or original["implementation_authorized"] is not False
                    or item["activation_eligible"] is not False or item["candidate_id"] != original["candidate_id"]):
                raise ValueError("Unexpected candidate authorization")
            self._add(item["candidate_id"], original, [c["citation"] for c in item["citation_checks"]],
                      item["required_evidence"], (), item["classification"], item["related_quarantine_ids"],
                      item["reported_effective_date"], item["missing_engineering_functionality"],
                      item["existing_implementation"], item["exemption_dependencies"])
        for item in data["exemption_records"]:
            refs = item["exact_source_and_pages"]
            linked = [qid for qid, q in quarantines.items() if any(
                a.get("provision_id") and a["provision_id"] == b.get("provision_id")
                for a in q.get("references", ()) for b in refs)]
            self._add(item["exemption_id"], item, refs, [item["evidence_required"]],
                      item["remaining_duties_and_boundaries"], "HISTORICAL_ONLY" if item["exemption_id"] == "EXM-012"
                      else "EXEMPTION_REVIEW", linked, item["effective_interval"],
                      "Eligibility, bounds and legal effect require qualified review", None, None)

    def _add(self, ident, original, refs, evidence, duties, classification, quarantine, period, gap, existing, exemptions):
        if ident in self._records or not refs:
            raise ValueError("Duplicate or uncited research record")
        self._records[ident] = json.dumps({
            "id": ident, "original": original, "normalized": {
                "classification": classification, "evidence_required": evidence,
                "surviving_obligations": duties, "quarantine_ids": quarantine,
                "asserted_interval": period, "operative_interval": None,
                "citations": refs, "engineering_gap": gap, "existing_capability": existing,
                "exemption_dependencies": exemptions,
                "actors": original.get("responsible_actor") or original.get("eligible_actor_and_commodity", {}).get("actors"),
                "commodity_scope": original.get("regulated_commodity_or_package")
                or original.get("eligible_actor_and_commodity", {}).get("scope_and_commodity"),
                "jurisdiction": original.get("jurisdiction"),
                "trigger_assertions": original.get("triggering_facts") or original.get("conditions_and_triggering_facts"),
                "activation_eligible": False,
            },
        })

    def record(self, ident):
        return json.loads(self._records[ident])

    def amendment_operations(self):
        return [json.loads(item) for item in self._operations]

    def inspect(self, ident, verify_citation):
        row = self.record(ident)
        record = row["normalized"]
        unverified = []
        for ref in record["citations"]:
            try:
                cite = Citation(source_id=ref["source_id"], sha256=ref["sha256"], pages=ref["pages"],
                                provision=ref.get("clause") or ref.get("provision_id"),
                                provision_id=ref.get("provision_id"))
                valid = verify_citation(cite) is True
            except (ValueError, KeyError, OSError):
                valid = False
            if not valid:
                unverified.append(ref)
        blockers = ["LEGAL_REVIEW_REQUIRED"]
        if record["classification"] == "HISTORICAL_ONLY":
            blockers.insert(0, "HISTORICAL_VERSION")
        if record["quarantine_ids"]:
            blockers.insert(0, "BLOCKED_BY_QUARANTINE")
        if unverified:
            blockers.insert(0, "SOURCE_UNVERIFIED")
        return {
            "candidate_id": ident, "candidate_version": self.digest,
            "research_release": {"id": self.release[0], "sha256": self.release[1]},
            "technical_state": blockers[0], "blockers": blockers, "unverified_citations": unverified,
            "normalized": record, "release_open_questions": self.questions,
            "evaluator_version": ENGINE_VERSION, "decision_grade": False,
        }


class BoundEvidence(Contract):
    """Trusted adapter input. The HTTP interface does not accept this from clients."""

    observation: Evidence
    surface: Identifier
    event_date: date
    event_basis: Identifier
    actor_id: UUID
    jurisdiction: Identifier
    evidence_revision: Annotated[int, Field(strict=True, ge=0)]

    @model_validator(mode="after")
    def listing_binding(self):
        if self.observation.kind is EvidenceKind.LISTING_CAPTURE:
            if (not self.observation.scope.listing_id or not self.observation.scope.seller_id
                    or self.observation.observed_at.astimezone(ZoneInfo("Asia/Kolkata")).date() != self.event_date):
                raise ValueError("A dated listing and seller must match the event")
        return self


class ObservationContext(Contract):
    subject: AssessmentInput
    surface: Identifier
    actor_id: UUID
    evidence_revision: Annotated[int, Field(strict=True, ge=0)]


def evidence_matches(context, item):
    subject = context.subject
    return (
        item.observation.scope == subject.scope and item.actor_id == context.actor_id
        and item.surface == context.surface
        and item.jurisdiction == subject.jurisdiction and item.event_date == subject.event_date
        and item.event_basis == subject.event_basis and item.evidence_revision == context.evidence_revision
    )


def evaluate_observations(
    registry: Registry, context: ObservationContext, evidence: tuple[BoundEvidence, ...], source, read_artifact,
):
    """Execute synthetic or trusted engineering contracts, never legal predicates."""
    accepted = tuple(item.observation for item in evidence if evidence_matches(context, item))
    prepared = prepare_assessment(registry, context.subject, accepted, source, read_artifact)
    state = {
        "EXECUTION_UNAVAILABLE": "MATCHING_OBSERVATION",
        "CONTRADICTORY_EVIDENCE": "CONTRADICTORY_OBSERVATION",
        "SOURCE_INTEGRITY": "SOURCE_UNVERIFIED",
        "RELEASE_PIN_MISMATCH": "SOURCE_UNVERIFIED",
        "SCOPE_UNRESOLVED": "OUT_OF_SCOPE",
        "VERSION_UNRESOLVED": "LEGAL_REVIEW_REQUIRED",
    }.get(prepared.reason, "INSUFFICIENT_EVIDENCE")
    if state == "MATCHING_OBSERVATION" and not prepared.evidence_ids:
        state = "INSUFFICIENT_EVIDENCE"
    selected = next((r for r in registry.versions if r.rule_id == context.subject.rule_id
                     and r.version == prepared.version), None)
    blockers = []
    if selected:
        if selected.quarantine_ids:
            blockers.append("BLOCKED_BY_QUARANTINE")
            if state == "MATCHING_OBSERVATION":
                state = blockers[0]
        if selected.question_ids:
            blockers.append("LEGAL_REVIEW_REQUIRED")
            if state == "MATCHING_OBSERVATION":
                state = blockers[-1]
        if selected.ends_before and selected.ends_before <= context.subject.as_of:
            blockers.append("HISTORICAL_VERSION")
    return {
        "technical_state": state, "reason": ("NO_OBSERVATIONS_CHECKED"
            if prepared.reason == "EXECUTION_UNAVAILABLE" and not prepared.evidence_ids else prepared.reason), "version": prepared.version,
        "release": prepared.release, "evidence_ids": prepared.evidence_ids,
        "rejected_binding_count": len(evidence) - len(accepted),
        "evidence_scope": context.subject.scope, "event_date": context.subject.event_date,
        "citations": selected.citations if selected else (), "blockers": blockers,
        "evaluator_version": ENGINE_VERSION, "decision_grade": False,
    }


# Only existing observation fields with an explicit technical overlap are reused.
# Presence of these diagnostics never indicates that the full candidate was assessed.
SNAPSHOT_FACTS = {
    "P6-DUTY-003": ("PACKAGE", ("printed_generic_name",)),
    "P6-DUTY-004": ("PACKAGE", ("printed_each_product_name_and_quantity",)),
    "P6-DUTY-013": ("PACKAGE", ("printed_origin_manufacture_or_assembly",)),
    "P6-DUTY-014": ("LISTING", ("listing_filter_available", "listing_origin_searchable", "listing_origin_sortable")),
    "P6-DUTY-015": ("LISTING", ("listing_filter_available", "listing_origin_searchable", "listing_origin_sortable")),
}


def snapshot_observations(identifier, snapshot):
    """Read only vetted existing snapshot roles. Never upgrade an image into a measurement."""
    if not snapshot:
        return {"state": "INSUFFICIENT_EVIDENCE", "reason": "SNAPSHOT_REQUIRED"}
    if snapshot["stale"]:
        return {"state": "INSUFFICIENT_EVIDENCE", "reason": "SNAPSHOT_STALE",
                "stale_reasons": snapshot["stale_reasons"]}
    profile = SNAPSHOT_FACTS.get(identifier)
    if not profile:
        return {"state": "INSUFFICIENT_EVIDENCE", "reason": "NO_MAPPED_SNAPSHOT_OBSERVATION"}
    role, keys = profile
    selected = {}
    for key in keys:
        values = [record for record in snapshot["evidence"] if record["key"] == key and record["role"] == role
                  and record["verified"] is True]
        if not values:
            continue
        serialized = {json.dumps(item["normalized_value"], sort_keys=True) for item in values}
        selected[key] = {"conflicting": len(serialized) > 1,
                         "source_sha256": sorted({item["source_sha256"] for item in values})}
    absent = sorted(set(keys) - selected.keys())
    state = ("CONTRADICTORY_OBSERVATION" if any(row["conflicting"] for row in selected.values())
             else "INSUFFICIENT_EVIDENCE" if absent else "MATCHING_OBSERVATION")
    return {"state": state, "missing_keys": absent, "observations": selected,
            "assurance": "RECORDED_ASSERTIONS_WITH_VERIFIED_SNAPSHOT_AND_SOURCE_BYTES"}
