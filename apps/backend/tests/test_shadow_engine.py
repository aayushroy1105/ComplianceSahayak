from hashlib import sha256
import os
from pathlib import Path

import pytest

from app.services.shadow_engine import ResearchCatalogue
from test_legal_corpus_review import corpus_store


MAPPING = Path(__file__).resolve().parents[3] / "docs/architecture/phase8/RULE_CANDIDATE_MAPPING.json"
CANDIDATES = [f"P6-DUTY-{number:03d}" for number in range(1, 44)]
EXEMPTIONS = [f"EXM-{number:03d}" for number in range(1, 13)]


@pytest.fixture(scope="module")
def catalogue():
    payload = MAPPING.read_bytes()
    return ResearchCatalogue(payload, sha256(payload).hexdigest())


@pytest.mark.parametrize("identifier", CANDIDATES + EXEMPTIONS)
def test_research_records_are_independent_and_fail_closed(catalogue, identifier):
    row = catalogue.record(identifier)
    assert row["id"] == identifier
    assert row["original"] and row["normalized"]["evidence_required"]
    assert row["normalized"]["activation_eligible"] is False
    assert catalogue.inspect(identifier, lambda _: None)["technical_state"] == "SOURCE_UNVERIFIED"
    result = catalogue.inspect(identifier, lambda _: True)
    assert result["technical_state"] in ("BLOCKED_BY_QUARANTINE", "LEGAL_REVIEW_REQUIRED", "HISTORICAL_VERSION")
    assert result["blockers"]
    if identifier.startswith("EXM"):
        assert row["normalized"]["surviving_obligations"]
    assert len(row["normalized"]["citations"]) >= 1
    row["original"].clear()
    assert catalogue.record(identifier)["original"]


def test_mapping_pin_rejects_corruption():
    with pytest.raises(ValueError, match="digest"):
        ResearchCatalogue(MAPPING.read_bytes(), "0" * 64)


def test_observation_roles_and_stale_snapshot():
    from app.services.shadow_engine import snapshot_observations

    def fact(value, role="PACKAGE", verified=True):
        return {"key": "printed_generic_name", "role": role, "verified": verified,
                "normalized_value": value, "source_sha256": "a" * 64}

    name = "P6-DUTY-003"
    assert snapshot_observations(name, {"stale": True, "stale_reasons": ["evidence_revision"]})["reason"] == "SNAPSHOT_STALE"
    source = {"stale": False, "evidence": [fact("A", "LISTING"), fact("B", verified=False)]}
    assert snapshot_observations(name, source)["state"] == "INSUFFICIENT_EVIDENCE"
    source["evidence"].append(fact("B"))
    assert snapshot_observations(name, source)["state"] == "MATCHING_OBSERVATION"
    source["evidence"].append(fact("C"))
    assert snapshot_observations(name, source)["state"] == "CONTRADICTORY_OBSERVATION"


@pytest.fixture
def synthetic():
    from datetime import date
    from uuid import uuid4
    from app.services.rule_registry import (
        Applicability, AssessmentInput, Citation, EvidenceScope, Registry, ReleasePin, RuleVersion,
    )
    from app.services.shadow_engine import ObservationContext

    source = b"synthetic contents"
    digest = sha256(source).hexdigest()
    pin = ReleasePin(id="synthetic", sha256="1" * 64)
    scope = EvidenceScope(dossier_id=uuid4(), product_id=uuid4(), package_id=uuid4(), revision_id=uuid4(),
                          listing_id="fixture-listing", seller_id="fixture-seller")
    context = ObservationContext(subject=AssessmentInput(
        release=pin, rule_id="FIX", event_basis="sale", jurisdiction="IN-MH", commodity="fixture", actor="seller",
        event_date=date(2025, 6, 2), as_of=date(2026, 1, 1), scope=scope,
    ), actor_id=uuid4(), evidence_revision=1, surface="front")
    version = RuleVersion(
        rule_id="FIX", version="v1", candidate_id="FIX",
        citations=(Citation(source_id="SYN", provision="Fixture", pages=(1,), sha256=digest),),
        original_text="Synthetic inventory entry",
        event_basis="sale", starts_on=date(2025, 1, 1), publication_date=date(2024, 12, 1),
        commencement_date=date(2025, 1, 1),
        applicability=Applicability(jurisdictions=("IN-MH",), commodities=("fixture",), actors=("seller",)),
        evidence_needs=(),
    )
    return Registry(pin=pin, versions=(version,)), context, source


def observation(context, kind, source, key="observation", value=True, derived=None):
    from datetime import datetime, timezone
    from uuid import uuid4
    from app.services.rule_registry import Evidence
    from app.services.shadow_engine import BoundEvidence

    return BoundEvidence(observation=Evidence(
        id=uuid4(), scope=context.subject.scope, kind=kind, key=key, value=value,
        observed_at=datetime(2025, 6, 2, 10, tzinfo=timezone.utc),
        source_sha256=sha256(source).hexdigest(), derived_from_sha256=derived,
        verified=True, verifier_reference="synthetic fixture",
    ), surface=context.surface, event_date=context.subject.event_date, event_basis=context.subject.event_basis,
       actor_id=context.actor_id, jurisdiction=context.subject.jurisdiction, evidence_revision=context.evidence_revision)


def run(scenario, records=(), kind=None, rule=None, context=None, source_ok=True, evidence_ok=True):
    from app.services.rule_registry import EvidenceNeed
    from app.services.shadow_engine import evaluate_observations

    reg, original_context, content = scenario
    rule = rule or reg.versions[0]
    if kind:
        rule = rule.model_copy(update={"evidence_needs": (EvidenceNeed(key="observation", kinds=(kind,)),)})
    return evaluate_observations(reg.model_copy(update={"versions": (rule,)}), context or original_context, records,
                                 lambda *_: (content, 1) if source_ok else None,
                                 lambda _: content if evidence_ok else b"tampered")


@pytest.mark.parametrize("kind", [kind for kind in (
    "PACKAGE_PHOTO", "OCR", "OFFICER_OBSERVATION", "REGISTRATION", "TRANSACTION", "LISTING_CAPTURE",
    "ACTOR_IDENTITY", "JURISDICTION_DOCUMENT", "EXEMPTION",
)])
def test_typed_evidence_categories(synthetic, kind):
    from app.services.rule_registry import EvidenceKind

    _, ctx, source = synthetic
    kind = EvidenceKind(kind)
    derived = sha256(source).hexdigest() if kind is EvidenceKind.OCR else None
    item = observation(ctx, kind, source, derived=derived)
    assert run(synthetic, (item,), kind)["technical_state"] == "MATCHING_OBSERVATION"
    assert run(synthetic, (item,), kind, evidence_ok=False)["technical_state"] == "INSUFFICIENT_EVIDENCE"
    wrong = item.model_copy(update={"surface": "back"})
    assert run(synthetic, (wrong,), kind)["rejected_binding_count"] == 1


def test_calibration_is_distinct_from_package_photo(synthetic):
    from datetime import date
    from app.services.rule_registry import Calibration, EvidenceKind, Measurement

    _, ctx, source = synthetic
    kind = EvidenceKind.MEASUREMENT
    photo = observation(ctx, EvidenceKind.PACKAGE_PHOTO, source)
    assert run(synthetic, (photo,), kind)["technical_state"] == "INSUFFICIENT_EVIDENCE"
    calibration = observation(ctx, EvidenceKind.CALIBRATION, source, key="calibration",
                              value=Calibration(instrument_id="scale", valid_from=date(2025, 1, 1),
                                                valid_through=date(2025, 12, 31)))
    measured = observation(ctx, kind, source, value=Measurement(amount=3, unit="g", instrument_id="scale",
                                                               calibration_id=calibration.observation.id))
    assert run(synthetic, (measured,), kind)["reason"] == "CALIBRATION_UNRESOLVED"
    assert run(synthetic, (measured, calibration), kind)["technical_state"] == "MATCHING_OBSERVATION"


@pytest.mark.parametrize("identifier", EXEMPTIONS)
def test_exemption_boundaries_are_observations_only(catalogue, synthetic, identifier):
    from app.services.rule_registry import EvidenceKind

    row = catalogue.record(identifier)
    rule, ctx, source = synthetic[0].versions[0], synthetic[1], synthetic[2]
    assert row["original"]["conditions_and_triggering_facts"]
    assert row["original"]["effective_interval"]
    assert catalogue.inspect(identifier, lambda _: False)["technical_state"] == "SOURCE_UNVERIFIED"
    rule = rule.model_copy(update={"candidate_id": identifier, "exemption_keys": ("threshold_observation",),
                                   "question_ids": ("synthetic-review-required",)})
    items = [observation(ctx, EvidenceKind.EXEMPTION, source, key="threshold_observation", value=n)
             for n in (9, 10, 11)]
    for item in items:
        assert run(synthetic, (item,), rule=rule)["technical_state"] == "LEGAL_REVIEW_REQUIRED"
    assert run(synthetic, rule=rule)["reason"] == "EXEMPTION_UNRESOLVED"
    assert run(synthetic, tuple(items), rule=rule)["technical_state"] == "CONTRADICTORY_OBSERVATION"


def test_binding_and_event_versions(synthetic):
    from datetime import date
    from uuid import uuid4
    from app.services.rule_registry import EvidenceKind, Registry
    from app.services.shadow_engine import evaluate_observations

    reg, ctx, content = synthetic
    kind = EvidenceKind.PACKAGE_PHOTO
    item = observation(ctx, kind, content)
    for key in ("product_id", "dossier_id", "package_id", "revision_id"):
        wrong = item.observation.scope.model_copy(update={key: uuid4()})
        bad = item.model_copy(update={"observation": item.observation.model_copy(update={"scope": wrong})})
        assert run(synthetic, (bad,), kind)["technical_state"] == "INSUFFICIENT_EVIDENCE"
    for key, value in (("actor_id", uuid4()), ("jurisdiction", "IN-DL"), ("evidence_revision", 2),
                       ("event_date", date(2025, 1, 1)), ("event_basis", "packing")):
        assert run(synthetic, (item.model_copy(update={key: value}),), kind)["rejected_binding_count"] == 1
    old = reg.versions[0].model_copy(update={"ends_before": date(2025, 7, 1)})
    new = old.model_copy(update={"version": "v2", "predecessor": "v1", "starts_on": date(2025, 7, 1),
                                "commencement_date": date(2025, 7, 1), "publication_date": date(2025, 5, 1),
                                "ends_before": None})
    timeline = Registry(pin=reg.pin, versions=(old, new))
    def evaluate(day, **changes):
        context = ctx.model_copy(update={"subject": ctx.subject.model_copy(update={"event_date": day, **changes})})
        return evaluate_observations(timeline, context, (), lambda *_: (content, 1), lambda _: content)

    assert evaluate(date(2025, 3, 1))["version"] == "v1"
    assert evaluate(date(2025, 6, 30))["blockers"] == ["HISTORICAL_VERSION"]
    assert evaluate(date(2025, 7, 1))["version"] == "v2"
    assert evaluate(date(2025, 7, 3))["version"] == "v2"
    for field, value in (("jurisdiction", "IN-DL"), ("commodity", "other"), ("actor", "manufacturer")):
        assert evaluate(date(2025, 7, 1), **{field: value})["technical_state"] == "OUT_OF_SCOPE"
    assert evaluate(date(2025, 7, 1), as_of=date(2025, 4, 1))["technical_state"] == "LEGAL_REVIEW_REQUIRED"
    with pytest.raises(ValueError, match="Missing or cyclic"):
        Registry(pin=reg.pin, versions=(new,))
    assert run(synthetic, rule=new.model_copy(update={"transition_unresolved": True}))["technical_state"] == "LEGAL_REVIEW_REQUIRED"


@pytest.mark.skipif(not os.getenv("PASS3_CORPUS_STORE"), reason="Requires disposable Pass 3 corpus")
@pytest.mark.asyncio
async def test_shadow_routes_bind_auth_snapshot_and_leave_history_unchanged(client, db, setup_test_users,
                                                                          corpus_store, monkeypatch):
    from sqlalchemy import func, select
    from app.core.config import settings
    from app.models.audit_log import AuditLog
    from app.models.remediation import RemediationAssessment
    from app.models.workflow import Assessment, OfficerDecision
    from test_legal_corpus_review import dossier_input, image, login, OBSERVED

    if not settings.SHADOW_EVALUATION_ENABLED:
        pytest.skip("Shadow routes are opt-in")
    monkeypatch.setattr(settings, "SHADOW_MAPPING_PATH", str(MAPPING))
    monkeypatch.setattr(settings, "SHADOW_MAPPING_SHA256", sha256(MAPPING.read_bytes()).hexdigest())
    dossier, review, body, _ = await dossier_input(client, setup_test_users["officer_token"])
    signed = await client.post(review + "/assessments", json=body)
    assert signed.status_code == 201, signed.text
    snapshot_id = signed.json()["id"]
    read_path = dossier + "/shadow/registry/P6-DUTY-013"
    evaluation = dossier + "/shadow/evaluations/P6-DUTY-013"
    pin = (await client.get(read_path)).json()["research_release"]
    payload = {"snapshot_id": snapshot_id, "event_date": OBSERVED,
               "research_release_id": pin["id"], "research_release_sha256": pin["sha256"]}
    models = [Assessment, OfficerDecision, RemediationAssessment, AuditLog]
    async def counts():
        return [await db.scalar(select(func.count()).select_from(model)) for model in models]

    baseline = await counts()
    for _ in range(2):
        result = await client.post(evaluation, json=payload)
        assert result.status_code == 200, result.text
        report = result.json()
        assert report["technical_state"] == "BLOCKED_BY_QUARANTINE", report
        assert report["evidence_diagnostics"]["state"] == "MATCHING_OBSERVATION"
        assert report["decision_grade"] is report["persisted"] is False
    assert await counts() == baseline
    assert (await client.post(evaluation, json={**payload, "research_release_sha256": "b"*64})).status_code == 409
    foreign, _, _, _ = await dossier_input(client, setup_test_users["officer_token"])
    assert (await client.post(foreign + "/shadow/evaluations/P6-DUTY-013", json=payload)).status_code == 404
    await image(client, dossier, "LABEL", "green")
    stale = await client.post(evaluation, json=payload)
    assert stale.status_code == 200, stale.text
    assert stale.json()["evidence_diagnostics"]["reason"] == "SNAPSHOT_STALE"
    from conftest import issue_fixture_session
    from app.models import Officer, User
    other = User(name="Second research officer", email="shadow-other@example.test", password_hash="unused", role="OFFICER")
    db.add(other)
    await db.flush()
    db.add(Officer(user_id=other.id))
    await db.flush()
    login(client, await issue_fixture_session(db, other.email))
    assert (await client.get(read_path)).status_code == 404
    assert (await client.post(evaluation, json=payload)).status_code == 404
    login(client, setup_test_users["user_token"])
    assert (await client.get(read_path)).status_code == 403
    client.cookies.clear()
    assert (await client.get(read_path)).status_code == 401


def test_concurrent_duplicate_and_quarantined_shadow_observations(synthetic):
    from concurrent.futures import ThreadPoolExecutor
    from app.services.rule_registry import EvidenceKind

    reg, ctx, content = synthetic
    kind = EvidenceKind.PACKAGE_PHOTO
    item = observation(ctx, kind, content)
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(lambda _: run(synthetic, (item,), kind), range(12)))
    assert all(item == results[0] for item in results)
    assert results[0]["technical_state"] == "MATCHING_OBSERVATION"
    assert run(synthetic, (item, item), kind)["reason"] == "DUPLICATE_EVIDENCE_ID"
    quarantine = reg.versions[0].model_copy(update={"quarantine_ids": ("open-issue",)})
    blocked = run(synthetic, (item,), kind, rule=quarantine)
    assert blocked["technical_state"] == "BLOCKED_BY_QUARANTINE"


def test_invalid_citation_binding_is_unverified(synthetic):
    from app.api.routes.shadow import corpus_citation_verifier
    from app.models import legal_corpus as corpus

    cite = synthetic[0].versions[0].citations[0].model_copy(update={"provision_id": "PROV-SYN"})
    projection = {corpus.record: [
        {"kind": "source", "record_id": "SYN", "original": {"sha256": cite.sha256, "page_count": 2}},
        {"kind": "provision", "record_id": "PROV-SYN", "normalized": {"source_id": "SYN", "pdf_page_indices": [1]}},
    ]}
    verify = corpus_citation_verifier(projection)
    assert verify(cite)
    assert not verify(cite.model_copy(update={"pages": (2,)}))
    assert not verify(cite.model_copy(update={"sha256": "f" * 64}))
