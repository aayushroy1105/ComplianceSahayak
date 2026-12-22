import pytest
from ai.schemas.base import Declaration, Evidence, PackageContext
from ai.schemas.applicability import ApplicabilityResult
from ai.schemas.rag import RetrievalResult, RetrievalMode, RetrievedChunk
from ai.services.rules.rule_engine import RuleEngine

@pytest.fixture
def engine():
    return RuleEngine()

@pytest.fixture
def pkg_context():
    return PackageContext(package_context="retail")

# 1. Partial coverage must require review
def test_partial_rule_coverage_cannot_pass(engine, pkg_context):
    declarations = [
        Declaration(field_name="MRP", confidence=0.99, extraction_status="FOUND", raw_value="₹100"),
        Declaration(field_name="NET_QUANTITY", confidence=0.99, extraction_status="FOUND", raw_value="1 kg"),
        Declaration(field_name="MANUFACTURER", confidence=0.99, extraction_status="FOUND", raw_value="Acme Packaging Ltd.")
    ]
    applicability = ApplicabilityResult(
        status="CONFIRMED_APPLICABLE", 
        applicable_rule_ids=["LM-005"]
    )
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "LEGAL_CONTEXT_INSUFFICIENT"
    assert len(violations) == 0

# 2. Missing field is missing evidence
def test_missing_field_requires_review(engine, pkg_context):
    declarations = [
        Declaration(field_name="NET_QUANTITY", confidence=0.99, extraction_status="FOUND", raw_value="1 kg"),
        Declaration(field_name="MANUFACTURER", confidence=0.99, extraction_status="FOUND", raw_value="Acme Packaging Ltd.")
        # MRP is entirely missing from the list
    ]
    applicability = ApplicabilityResult(
        status="CONFIRMED_APPLICABLE", 
        applicable_rule_ids=["LM-005"]
    )
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert violations == evidences == []
    assert review is True
    assert reason == "INSUFFICIENT_EVIDENCE"


# 3. Inconclusive Fallback
def test_inconclusive_fallback(engine, pkg_context):
    applicability = ApplicabilityResult(status="UNABLE_TO_DETERMINE", applicable_rule_ids=[])
    retrieval = RetrievalResult(
        query="test", retrieval_mode=RetrievalMode.AUTOMATIC, chunks=[], corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "APPLICABILITY_UNCERTAIN"

# 4. Extraneous Field Ignore
def test_extraneous_field_ignore(engine, pkg_context):
    declarations = [
        Declaration(field_name="MRP", confidence=0.99, extraction_status="FOUND", raw_value="₹100"),
        Declaration(field_name="NET_QUANTITY", confidence=0.99, extraction_status="FOUND", raw_value="1 kg"),
        Declaration(field_name="MANUFACTURER", confidence=0.99, extraction_status="FOUND", raw_value="Acme Packaging Ltd."),
        Declaration(field_name="RANDOM_FIELD", confidence=0.99, extraction_status="FOUND")
    ]
    applicability = ApplicabilityResult(
        status="CONFIRMED_APPLICABLE", 
        applicable_rule_ids=["LM-005"]
    )
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "LEGAL_CONTEXT_INSUFFICIENT"
    assert len(violations) == 0

# 5. Violation Evidence Mapping
def test_violation_evidence_mapping(engine, pkg_context, monkeypatch):
    evidence = Evidence(evidence_id="verified-finding", evidence_type="VERIFIED", rule_id="LM-005")
    monkeypatch.setattr("ai.services.rules.rule_engine.get_validators_for_rule",
                        lambda _: [lambda *_: (False, "VERIFIED_FAILURE", evidence)])
    declarations = [Declaration(field_name="MRP", confidence=0.99, extraction_status="MISSING")]
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "NON_COMPLIANT"
    assert evidences[0].evidence_id == violations[0].evidence_references[0]
    assert evidences[0].rule_id == violations[0].rule_id

# 6. No Applicability Bypass
def test_no_applicability_bypass(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-001"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.REVIEW_ONLY,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "LEGAL_CONTEXT_INSUFFICIENT"

# 7. Unmapped Rule -> Inconclusive
def test_unmapped_rule_inconclusive(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-999"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-999", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "INSUFFICIENT_EVIDENCE"

# 8. REVIEW_ONLY Prevention
def test_review_only_prevention(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.REVIEW_ONLY,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True
    assert reason == "LEGAL_CONTEXT_INSUFFICIENT"

# 9. Phase 6 Veto
def test_phase_6_veto(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-001"]) # Not LM-005
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"

# 10. Empty Declarations Safety
def test_empty_declarations_safety(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert violations == evidences == []
    assert review is True

# 11. Unsupported Legal Requirement
def test_unsupported_legal_requirement(engine, pkg_context):
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-999"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-999", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert len(violations) == 0

# 12. Conflicting Data
def test_conflicting_data(engine, pkg_context):
    declarations = [
        Declaration(field_name="MRP", confidence=0.99, extraction_status="CONFLICTING"),
        Declaration(field_name="NET_QUANTITY", confidence=0.99, extraction_status="FOUND", raw_value="1 kg"),
        Declaration(field_name="MANUFACTURER", confidence=0.99, extraction_status="FOUND", raw_value="Acme Packaging Ltd.")
    ]
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert review is True

# 13. Confirmed violation takes precedence over an unresolved check.
def test_aggregation_1(engine, pkg_context, monkeypatch):
    evidence = Evidence(evidence_id="verified-finding", evidence_type="VERIFIED", rule_id="LM-005")
    monkeypatch.setattr("ai.services.rules.rule_engine.get_validators_for_rule",
                        lambda _: [lambda *_: (False, "VERIFIED_FAILURE", evidence),
                                   lambda *_: (None, None, None)])
    declarations = [
        Declaration(field_name="MRP", confidence=0.99, extraction_status="MISSING"),
        Declaration(field_name="NET_QUANTITY", confidence=0.99, extraction_status="UNCERTAIN"),
        Declaration(field_name="MANUFACTURER", confidence=0.99, extraction_status="FOUND", raw_value="Acme Packaging Ltd.")
    ]
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "NON_COMPLIANT" # Confirmed violation takes precedence
    assert violations[0].violation_code == "VERIFIED_FAILURE"

def test_candidate_rule_cannot_produce_a_finding(engine, pkg_context, monkeypatch):
    def unexpected_validator_call(_):
        pytest.fail("A candidate rule reached the validator registry")

    monkeypatch.setattr("ai.services.rules.rule_engine.get_validators_for_rule", unexpected_validator_call)
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", candidate_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test", retrieval_mode=RetrievalMode.AUTOMATIC, corpus_hash="test",
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1, source_document="",
                               source_section="", corpus_hash="", chunk_index=0)],
    )
    compliance, violations, evidence, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert violations == evidence == []
    assert review is True
    assert reason == "LEGAL_CONTEXT_INSUFFICIENT"

# 15. Missing Provenance
def test_missing_provenance(engine, pkg_context):
    # Rule engine evaluates only rules that were BOTH in applicable_rule_ids AND actually retrieved
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[], # Missing provenance (not retrieved)
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate([], applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"

# 16. Evidence Integrity
def test_missing_ocr_does_not_fabricate_evidence(engine, pkg_context):
    declarations = [Declaration(field_name="MRP", confidence=0.99, extraction_status="MISSING")]
    applicability = ApplicabilityResult(status="CONFIRMED_APPLICABLE", applicable_rule_ids=["LM-005"])
    retrieval = RetrievalResult(
        query="test",
        retrieval_mode=RetrievalMode.AUTOMATIC,
        chunks=[RetrievedChunk(rule_id="LM-005", text="", score=1.0, source_document="", source_section="", corpus_hash="", chunk_index=0)],
        corpus_hash="test"
    )
    compliance, violations, evidences, review, reason = engine.evaluate(declarations, applicability, retrieval, pkg_context)
    assert compliance.status == "INCONCLUSIVE"
    assert violations == evidences == []
    assert review is True
