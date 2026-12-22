from datetime import date

import pytest

from app.services import gazette_review, workflow
from app.services.assessment_coverage import RequirementOutcome as Outcome, summarize


@pytest.mark.parametrize(("outcomes", "complete", "status"), [
    ([Outcome.PASS, Outcome.PASS], True, "COMPLIANT"),
    ([Outcome.PASS, Outcome.FAIL, Outcome.INCONCLUSIVE], False, "NON_COMPLIANT"),
    ([Outcome.PASS, Outcome.INCONCLUSIVE], True, "INCONCLUSIVE"),
    ([Outcome.PASS, Outcome.NOT_ASSESSED], True, "INCONCLUSIVE"),
    ([Outcome.PASS], False, "INCONCLUSIVE"),
    ([Outcome.NOT_ASSESSED], False, "INCONCLUSIVE"),
    ([Outcome.PASS, Outcome.NOT_APPLICABLE], True, "COMPLIANT"),
    ([Outcome.NOT_APPLICABLE], True, "INCONCLUSIVE"),
    ([], True, "INCONCLUSIVE"),
])
def test_aggregation(outcomes, complete, status):
    summary = summarize(outcomes, approved_scope_complete=complete)
    assert summary["status"] == status
    assert summary["counts"] == {outcome.value: outcomes.count(outcome) for outcome in Outcome}


def test_existing_reviewers_record_coverage_without_legal_determinations():
    data = workflow.revision_data(None)
    data["overrides"]["MANUFACTURING_DATE"] = "November 2026"
    data["applicability"]["MANUFACTURING_DATE"] = "APPLICABLE"
    inspection_date = date(2026, 11, 27)
    for result in (workflow.evaluate(data, inspection_date),
                   gazette_review.review(data, inspection_date, workflow.effective_fields(data))):
        coverage = result["assessment_coverage"]
        counts = coverage["counts"]
        assert result["status"] == "INCONCLUSIVE"
        assert not coverage["approved_scope_complete"]
        assert counts["PASS"] == counts["FAIL"] == counts["NOT_APPLICABLE"] == 0
        assert counts["INCONCLUSIVE"] > 0
        assert sum(counts.values()) == len(result["findings"])
        assert all(finding["requirement_outcome"] in {"INCONCLUSIVE", "NOT_ASSESSED"}
                   for finding in result["findings"])
    bundled = workflow.evaluate(data, inspection_date)
    assert any(f["field"] == "MANUFACTURING_DATE" and f["finding"] == "VALUE_RECORDED"
               and f["requirement_outcome"] == "NOT_ASSESSED" for f in bundled["findings"])
