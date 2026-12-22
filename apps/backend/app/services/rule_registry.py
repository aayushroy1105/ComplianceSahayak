"""Offline registry contracts. No application routes or activation entry point."""
from collections import defaultdict
from datetime import date
from enum import StrEnum
from hashlib import sha256
from typing import Annotated, Callable
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, model_validator

from app.services.assessment_coverage import RequirementOutcome


Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Identifier = Annotated[str, Field(min_length=1)]
Page = Annotated[int, Field(strict=True, ge=1)]


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class ReviewState(StrEnum):
    RESEARCH_CANDIDATE = "RESEARCH_CANDIDATE"
    SOURCE_VERIFIED = "SOURCE_VERIFIED"
    LEGAL_REVIEW_PENDING = "LEGAL_REVIEW_PENDING"
    LEGAL_REVIEW_COMPLETED = "LEGAL_REVIEW_COMPLETED"
    ENGINEERING_VALIDATED = "ENGINEERING_VALIDATED"
    RELEASE_APPROVED = "RELEASE_APPROVED"
    ACTIVE = "ACTIVE"
    SUSPENDED = "SUSPENDED"
    SUPERSEDED = "SUPERSEDED"


class EvidenceKind(StrEnum):
    PACKAGE_PHOTO = "PACKAGE_PHOTO"
    OCR = "OCR"
    OFFICER_OBSERVATION = "OFFICER_OBSERVATION"
    MEASUREMENT = "MEASUREMENT"
    CALIBRATION = "CALIBRATION"
    REGISTRATION = "REGISTRATION"
    TRANSACTION = "TRANSACTION"
    LISTING_CAPTURE = "LISTING_CAPTURE"
    ACTOR_IDENTITY = "ACTOR_IDENTITY"
    JURISDICTION_DOCUMENT = "JURISDICTION_DOCUMENT"
    EXEMPTION = "EXEMPTION"


class ReleasePin(Contract):
    id: Identifier
    sha256: Digest


class Citation(Contract):
    source_id: Identifier
    provision: Identifier
    provision_id: Identifier | None = None
    pages: Annotated[tuple[Page, ...], Field(min_length=1)]
    sha256: Digest


class Applicability(Contract):
    jurisdictions: tuple[Identifier, ...]
    commodities: tuple[Identifier, ...]
    actors: tuple[Identifier, ...]
    triggering_facts: tuple[Identifier, ...] = ()


class EvidenceScope(Contract):
    dossier_id: UUID
    product_id: UUID
    package_id: UUID
    revision_id: UUID
    lot_id: Identifier | None = None
    listing_id: Identifier | None = None
    seller_id: Identifier | None = None


class Measurement(Contract):
    amount: StrictInt | StrictFloat
    unit: Identifier
    instrument_id: Identifier
    calibration_id: UUID


class Calibration(Contract):
    instrument_id: Identifier
    valid_from: date
    valid_through: date

    @model_validator(mode="after")
    def check_dates(self):
        if self.valid_through < self.valid_from:
            raise ValueError("Invalid calibration interval")
        return self


class Evidence(Contract):
    id: UUID
    scope: EvidenceScope
    kind: EvidenceKind
    key: Identifier
    value: StrictBool | StrictInt | StrictFloat | Identifier | Measurement | Calibration
    observed_at: AwareDatetime
    source_sha256: Digest
    derived_from_sha256: Digest | None = None
    verified: StrictBool = False
    verifier_reference: Identifier | None = None

    @model_validator(mode="after")
    def validate_kind(self):
        if self.kind is EvidenceKind.OCR:
            if self.value is False:
                raise ValueError("OCR non-detection cannot assert absence")
            if self.derived_from_sha256 is None:
                raise ValueError("OCR requires upstream image provenance")
        if (self.kind is EvidenceKind.MEASUREMENT) != isinstance(self.value, Measurement):
            raise ValueError("Measurement requires amount, unit and instrument provenance")
        if (self.kind is EvidenceKind.CALIBRATION) != isinstance(self.value, Calibration):
            raise ValueError("Calibration requires instrument and validity interval")
        if self.verified and self.verifier_reference is None:
            raise ValueError("Verified observations require a verifier reference")
        return self


class EvidenceNeed(Contract):
    key: Identifier
    kinds: Annotated[tuple[EvidenceKind, ...], Field(min_length=1)]


class RuleVersion(Contract):
    rule_id: Identifier
    candidate_id: Identifier
    version: Identifier
    citations: Annotated[tuple[Citation, ...], Field(min_length=1)]
    original_text: Identifier
    predecessor: Identifier | None = None
    amendment_references: tuple[Citation, ...] = ()
    event_basis: Identifier
    publication_date: date | None
    commencement_date: date | None
    starts_on: date | None
    ends_before: date | None = None
    transition_unresolved: StrictBool = False
    applicability: Applicability
    evidence_needs: tuple[EvidenceNeed, ...]
    exemption_keys: tuple[Identifier, ...] = ()
    negative_conditions: tuple[Identifier, ...] = ()
    boundary_conditions: tuple[Identifier, ...] = ()
    question_ids: tuple[Identifier, ...] = ()
    quarantine_ids: tuple[Identifier, ...] = ()
    state: ReviewState = ReviewState.RESEARCH_CANDIDATE

    @model_validator(mode="after")
    def validate_interval(self):
        if self.starts_on and self.ends_before and self.ends_before <= self.starts_on:
            raise ValueError("Empty or reversed version interval")
        if self.predecessor == self.version:
            raise ValueError("A version cannot precede itself")
        return self


class Registry(Contract):
    pin: ReleasePin
    versions: tuple[RuleVersion, ...]

    @model_validator(mode="after")
    def validate_versions(self):
        versions = {(rule.rule_id, rule.version): rule for rule in self.versions}
        if len(versions) != len(self.versions):
            raise ValueError("Duplicate rule version")
        for rule in self.versions:
            seen = {rule.version}
            predecessor = rule.predecessor
            while predecessor is not None:
                previous = versions.get((rule.rule_id, predecessor))
                if previous is None or predecessor in seen:
                    raise ValueError("Missing or cyclic version predecessor")
                seen.add(predecessor)
                predecessor = previous.predecessor
        return self


class AssessmentInput(Contract):
    release: ReleasePin
    rule_id: Identifier
    event_basis: Identifier
    event_date: date
    as_of: date
    jurisdiction: Identifier | None = None
    commodity: Identifier | None = None
    actor: Identifier | None = None
    scope: EvidenceScope


class AssessmentPreparation(Contract):
    outcome: RequirementOutcome
    reason: str
    version: str | None = None
    release: ReleasePin
    scope: EvidenceScope
    evidence_ids: tuple[UUID, ...] = ()


def _applicable_version(registry, request):
    possible = [
        rule for rule in registry.versions
        if rule.rule_id == request.rule_id and rule.event_basis == request.event_basis
        and (rule.starts_on is None or rule.starts_on <= request.event_date)
        and (rule.ends_before is None or request.event_date < rule.ends_before)
        and (rule.publication_date is None or rule.publication_date <= request.as_of)
    ]
    if len(possible) != 1:
        return None
    rule = possible[0]
    if (rule.starts_on is None or rule.publication_date is None or rule.commencement_date is None
            or request.event_date < rule.commencement_date or rule.transition_unresolved):
        return None
    return rule


def _evidence_ready(rule, request, observations, read_artifact):
    scoped = [item for item in observations if item.scope == request.scope and item.verified
              and item.observed_at.date() <= request.as_of]
    by_key = defaultdict(list)
    for item in scoped:
        by_key[item.key].append(item)
    expected = list(rule.evidence_needs)
    expected.extend(EvidenceNeed(key=key, kinds=(EvidenceKind.EXEMPTION,)) for key in rule.exemption_keys)
    expected.extend(EvidenceNeed(key=key, kinds=(EvidenceKind.OFFICER_OBSERVATION,))
                    for key in rule.applicability.triggering_facts)
    used = {}
    for need in expected:
        matches = [item for item in by_key[need.key] if item.kind in need.kinds]
        if not matches:
            reason = "EXEMPTION_UNRESOLVED" if need.key in rule.exemption_keys else "MISSING_OR_STALE_EVIDENCE"
            return reason, ()
        if any(type(item.value) != type(matches[0].value) or item.value != matches[0].value for item in matches[1:]):
            return "CONTRADICTORY_EVIDENCE", ()
        for item in matches:
            if isinstance(item.value, Measurement):
                calibration = next((record for record in scoped if record.id == item.value.calibration_id
                                    and isinstance(record.value, Calibration)
                                    and record.value.instrument_id == item.value.instrument_id
                                    and record.value.valid_from <= item.observed_at.date() <= record.value.valid_through), None)
                if calibration is None:
                    return "CALIBRATION_UNRESOLVED", ()
                used[calibration.id] = calibration
            used[item.id] = item
    digests = {checksum for item in used.values() for checksum in (item.source_sha256, item.derived_from_sha256)
               if checksum is not None}
    try:
        if any(sha256(read_artifact(checksum)).hexdigest() != checksum for checksum in digests):
            return "EVIDENCE_INTEGRITY", ()
    except (OSError, ValueError):
        return "EVIDENCE_INTEGRITY", ()
    return None, tuple(sorted(used))


def prepare_assessment(
    registry: Registry, request: AssessmentInput, observations: tuple[Evidence, ...],
    source: Callable[[ReleasePin, str], tuple[bytes, int] | None],
    read_artifact: Callable[[str], bytes],
) -> AssessmentPreparation:
    """Check readiness only. Trusted adapters supply verified corpus and evidence bytes."""
    def result(reason, rule=None, evidence_ids=(), outcome=RequirementOutcome.INCONCLUSIVE):
        return AssessmentPreparation(outcome=outcome, reason=reason, version=rule.version if rule else None,
                                     release=request.release, scope=request.scope, evidence_ids=evidence_ids)

    if registry.pin != request.release:
        return result("RELEASE_PIN_MISMATCH")
    rule = _applicable_version(registry, request)
    if rule is None:
        return result("VERSION_UNRESOLVED")
    try:
        for cite in (*rule.citations, *rule.amendment_references):
            record = source(registry.pin, cite.source_id)
            if record is None or sha256(record[0]).hexdigest() != cite.sha256 or max(cite.pages) > record[1]:
                return result("SOURCE_INTEGRITY", rule)
    except (OSError, ValueError):
        return result("SOURCE_INTEGRITY", rule)
    scope = rule.applicability
    if request.jurisdiction not in scope.jurisdictions or request.commodity not in scope.commodities or request.actor not in scope.actors:
        return result("SCOPE_UNRESOLVED", rule)
    if len({item.id for item in observations}) != len(observations):
        return result("DUPLICATE_EVIDENCE_ID", rule)
    reason, evidence_ids = _evidence_ready(rule, request, observations, read_artifact)
    if reason:
        return result(reason, rule)
    return result("EXECUTION_UNAVAILABLE", rule, evidence_ids, RequirementOutcome.NOT_ASSESSED)


def release_blockers(
    pin: ReleasePin, version: RuleVersion, approval_reference: str | None,
    verify_human_approval: Callable[[ReleasePin, RuleVersion, str], bool],
) -> tuple[str, ...]:
    """Read-only diagnostics. Even verified references cannot activate in this phase."""
    blockers = ["ACTIVATION_UNAVAILABLE"]
    if version.state is not ReviewState.ENGINEERING_VALIDATED:
        blockers.append("ENGINEERING_NOT_VALIDATED")
    if version.question_ids:
        blockers.append("OPEN_QUESTIONS")
    if version.quarantine_ids:
        blockers.append("QUARANTINED")
    if not approval_reference or verify_human_approval(pin, version, approval_reference) is not True:
        blockers.append("APPROVAL_NOT_VERIFIED")
    return tuple(blockers)
