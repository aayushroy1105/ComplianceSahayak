from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from hashlib import sha256
from uuid import uuid4

import pytest

from app.services.assessment_coverage import RequirementOutcome as Outcome
from app.services.legal_source_store import LegalSourceStore
from app.services.rule_registry import (
    Applicability, AssessmentInput, Citation, Evidence, EvidenceKind, EvidenceNeed,
    EvidenceScope, Registry, ReleasePin, ReviewState, RuleVersion,
    prepare_assessment, release_blockers,
)


@pytest.fixture
def scenario(tmp_path):
    data = b"synthetic source bytes"
    digest = sha256(data).hexdigest()
    store = LegalSourceStore(tmp_path / "objects")
    store.put(digest, data)
    pin = ReleasePin(id="fixture", sha256="1" * 64)
    scope = EvidenceScope(
        dossier_id=uuid4(), product_id=uuid4(), package_id=uuid4(), revision_id=uuid4(),
    )
    version = RuleVersion(
        rule_id="SYNTHETIC", candidate_id="SYN-01", version="v1",
        citations=(Citation(source_id="SRC-SYN", provision="X.1", pages=(1,), sha256=digest),),
        original_text="Synthetic text only", event_basis="packing", starts_on=date(2025, 1, 1),
        ends_before=date(2026, 1, 1), publication_date=date(2024, 8, 1), commencement_date=date(2025, 1, 1),
        applicability=Applicability(jurisdictions=("IN-MH",), commodities=("demo",), actors=("packer",)),
        evidence_needs=(EvidenceNeed(key="face", kinds=(EvidenceKind.PACKAGE_PHOTO,)),),
    )
    reg = Registry(pin=pin, versions=(version,))
    request = AssessmentInput(
        release=pin, rule_id="SYNTHETIC", event_basis="packing", event_date=date(2025, 3, 1),
        as_of=date(2026, 2, 1), jurisdiction="IN-MH", commodity="demo", actor="packer", scope=scope,
    )
    evidence = Evidence(
        id=uuid4(), scope=scope, kind=EvidenceKind.PACKAGE_PHOTO, key="face", value=True,
        observed_at=datetime(2025, 3, 1, tzinfo=timezone.utc), source_sha256=digest, verified=True, verifier_reference="synthetic verifier",
    )
    return version, reg, request, evidence, store


def run(scenario, *, registry=None, request=None, evidence=None, source=None):
    rule, original, query, item, store = scenario
    return prepare_assessment(registry or original, request or query, (item,) if evidence is None else evidence,
                              source or (lambda _pin, source_id: (store.read(rule.citations[0].sha256), 1)
                                         if source_id == "SRC-SYN" else None), store.read)


def test_pin_and_historical_selection(scenario):
    old, reg, request, _, _ = scenario
    new = RuleVersion.model_validate({**old.model_dump(), "version": "v2", "predecessor": "v1",
                                      "starts_on": date(2026, 1, 1), "ends_before": None,
                                      "commencement_date": date(2026, 1, 1)})
    registry = Registry(pin=reg.pin, versions=(old, new))
    assert run(scenario, registry=registry).version == "v1"
    transition = request.model_copy(update={"event_date": date(2026, 1, 1)})
    assert run(scenario, registry=registry, request=transition).version == "v2"
    wrong_pin = request.model_copy(update={"release": ReleasePin(id=reg.pin.id, sha256="2"*64)})
    assert run(scenario, registry=registry, request=wrong_pin).reason == "RELEASE_PIN_MISMATCH"
    assert run(scenario, registry=registry, request=request.model_copy(
        update={"event_basis": "sale"})).reason == "VERSION_UNRESOLVED"


def test_missing_overlap_or_unverified_timing_stays_unresolved(scenario):
    version, reg, request, _, _ = scenario
    overlap = version.model_copy(update={"version": "v2"})
    assert run(scenario, registry=Registry(pin=reg.pin, versions=(version, overlap))).reason == "VERSION_UNRESOLVED"
    pending = version.model_copy(update={"commencement_date": None})
    assert run(scenario, registry=Registry(pin=reg.pin, versions=(pending,))).reason == "VERSION_UNRESOLVED"
    not_yet_published = request.model_copy(update={"as_of": date(2024, 1, 1)})
    assert run(scenario, request=not_yet_published).reason == "VERSION_UNRESOLVED"


def test_citations_are_required_and_verified(scenario):
    rule, _, _, _, _ = scenario
    with pytest.raises(ValueError):
        RuleVersion.model_validate({**rule.model_dump(), "citations": []})
    assert run(scenario, source=lambda *_: (b"wrong content", 1)).reason == "SOURCE_INTEGRITY"
    assert run(scenario, source=lambda *_: None).reason == "SOURCE_INTEGRITY"


def test_evidence_scope_contradiction_and_ocr_non_detection(scenario):
    _, _, _, evidence, _ = scenario
    assert run(scenario, evidence=()).reason == "MISSING_OR_STALE_EVIDENCE"
    stale = evidence.model_copy(update={"scope": evidence.scope.model_copy(update={"revision_id": uuid4()})})
    assert run(scenario, evidence=(stale,)).reason == "MISSING_OR_STALE_EVIDENCE"
    conflict = evidence.model_copy(update={"id": uuid4(), "value": False})
    assert run(scenario, evidence=(evidence, conflict)).reason == "CONTRADICTORY_EVIDENCE"
    with pytest.raises(ValueError, match="non-detection"):
        Evidence.model_validate({**evidence.model_dump(), "kind": EvidenceKind.OCR, "value": False})
    assert run(scenario, evidence=(evidence.model_copy(
        update={"source_sha256": "e"*64}),)).reason == "EVIDENCE_INTEGRITY"


def test_jurisdiction_and_exemptions_never_imply_a_legal_outcome(scenario):
    rule, reg, request, _, _ = scenario
    wrong = request.model_copy(update={"jurisdiction": "IN-DL"})
    assert run(scenario, request=wrong).reason == "SCOPE_UNRESOLVED"
    exempt = rule.model_copy(update={"exemption_keys": ("exemption",)})
    assert run(scenario, registry=Registry(pin=reg.pin, versions=(exempt,))).reason == "EXEMPTION_UNRESOLVED"
    assert run(scenario).outcome is Outcome.NOT_ASSESSED


def test_approval_references_are_scoped_and_cannot_activate(scenario):
    rule, reg, _, _, _ = scenario
    candidate = rule.model_copy(update={"state": ReviewState.ENGINEERING_VALIDATED,
                                        "question_ids": ("UQ-001",), "quarantine_ids": ("Q-01",)})
    assert set(release_blockers(reg.pin, candidate, "forged", lambda *_: False)) == {
        "ACTIVATION_UNAVAILABLE", "OPEN_QUESTIONS", "QUARANTINED", "APPROVAL_NOT_VERIFIED",
    }
    assert release_blockers(reg.pin, rule, "fake", lambda pin, version, ref: (
        pin == reg.pin and version == rule and ref == "approved-external-record")) == (
        "ACTIVATION_UNAVAILABLE", "ENGINEERING_NOT_VALIDATED", "APPROVAL_NOT_VERIFIED")


def test_duplicate_versions_and_concurrent_preflight(scenario):
    old, reg, *_ = scenario
    with pytest.raises(ValueError, match="Duplicate"):
        Registry(pin=reg.pin, versions=(old, old))
    with ThreadPoolExecutor(max_workers=4) as pool:
        assert set(pool.map(lambda _: run(scenario).outcome, range(12))) == {Outcome.NOT_ASSESSED}


def test_measurement_requires_matching_instrument_and_calibration(scenario):
    from app.services.rule_registry import Calibration, Measurement

    rule, reg, _, photo, _ = scenario
    registry = Registry(pin=reg.pin, versions=(rule.model_copy(update={
        "evidence_needs": (EvidenceNeed(key="face", kinds=(EvidenceKind.MEASUREMENT,)),),
    }),))
    calibration = Evidence.model_validate({
        **photo.model_dump(), "id": uuid4(), "kind": EvidenceKind.CALIBRATION,
        "value": Calibration(instrument_id="fixture-scale", valid_from=date(2025, 1, 1),
                             valid_through=date(2025, 12, 31)),
    })
    measurement = Evidence.model_validate({
        **photo.model_dump(), "kind": EvidenceKind.MEASUREMENT,
        "value": Measurement(amount=12, unit="g", instrument_id="fixture-scale", calibration_id=calibration.id),
    })
    assert run(scenario, registry=registry, evidence=(measurement,)).reason == "CALIBRATION_UNRESOLVED"
    prepared = run(scenario, registry=registry, evidence=(measurement, calibration))
    assert prepared.outcome is Outcome.NOT_ASSESSED
    assert set(prepared.evidence_ids) == {calibration.id, measurement.id}


def test_verified_exemption_is_evidence_only(scenario):
    rule, reg, _, photo, _ = scenario
    registry = Registry(pin=reg.pin, versions=(rule.model_copy(
        update={"exemption_keys": ("exemption",)}),))
    exemption = Evidence.model_validate({
        **photo.model_dump(), "id": uuid4(), "kind": EvidenceKind.EXEMPTION,
        "key": "exemption", "value": True,
    })
    assert run(scenario, registry=registry, evidence=(photo, exemption)).outcome is Outcome.NOT_ASSESSED


def test_page_bounds_and_approved_reference_do_not_create_release(scenario):
    rule, reg, _, _, _ = scenario
    page = rule.citations[0].model_copy(update={"pages": (2,)})
    registry = Registry(pin=reg.pin, versions=(rule.model_copy(update={"amendment_references": (page,)}),))
    assert run(scenario, registry=registry).reason == "SOURCE_INTEGRITY"
    validated = rule.model_copy(update={"state": ReviewState.ENGINEERING_VALIDATED})
    assert release_blockers(reg.pin, validated, "synthetic-reviewed-reference",
                            lambda pin, candidate, ref: pin == reg.pin and candidate == validated
                            and ref == "synthetic-reviewed-reference") == ("ACTIVATION_UNAVAILABLE",)
