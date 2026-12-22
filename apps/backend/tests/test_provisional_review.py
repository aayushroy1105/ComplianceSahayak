from datetime import date, datetime, timezone

from app.services import provisional_review
from app.services.legal_ruleset import BUNDLED_VERSION, SUPPORTED_VERSIONS


def test_provisional_review_uses_only_bound_draft_obligations():
    result = provisional_review.review(date(2026, 12, 21))
    findings = {finding["provision_id"]: finding for finding in result["findings"]}
    draft = {row["candidate_id"]: row for row in provisional_review.DRAFT["records"]}

    assert provisional_review.VERSION in SUPPORTED_VERSIONS
    assert BUNDLED_VERSION in SUPPORTED_VERSIONS
    assert result["catalogue_sha256"] == provisional_review.SHA256
    assert result["status"] == "INCONCLUSIVE"
    assert result["assessment_coverage"]["approved_scope_complete"] is False
    assert findings.keys() == {key for key, rule in draft.items() if rule["kind"] == "obligation"
                              and key != "P6-DUTY-015"}
    for key, finding in findings.items():
        assert finding["source_bindings"] == draft[key]["source_bindings"]
        assert finding["requirement_outcome"] == "INCONCLUSIVE"
    assert findings["P6-DUTY-021"]["finding"] == "PROVISIONAL_REVIEW_REQUIRED"
    assert findings["P6-DUTY-040"]["finding"] == "QUARANTINED"


def test_ecommerce_version_boundaries_use_indian_event_date():
    def ids(at):
        return {finding["provision_id"] for finding in provisional_review.review(at)["findings"]}

    assert "P6-DUTY-014" not in ids(date(2026, 6, 30))
    interim = ids(datetime(2026, 6, 30, 19, tzinfo=timezone.utc))
    assert "P6-DUTY-014" in interim and "P6-DUTY-015" not in interim
    future = ids(date(2027, 7, 1))
    assert "P6-DUTY-014" not in future and "P6-DUTY-015" in future
