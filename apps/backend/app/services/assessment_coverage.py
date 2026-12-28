"""Summarize the pinned evaluator's support separately from its overall result."""
from collections import Counter
from enum import StrEnum


class RequirementOutcome(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    INCONCLUSIVE = "INCONCLUSIVE"
    NOT_ASSESSED = "NOT_ASSESSED"


def summarize(outcomes: list[RequirementOutcome], *, approved_scope_complete: bool) -> dict:
    """PASS, FAIL and NOT_APPLICABLE require approved checks and adequate evidence."""
    counts = Counter(outcomes)
    if counts[RequirementOutcome.FAIL]:
        status = "NON_COMPLIANT"
    elif (approved_scope_complete and counts[RequirementOutcome.PASS]
          and not counts[RequirementOutcome.INCONCLUSIVE] and not counts[RequirementOutcome.NOT_ASSESSED]):
        status = "COMPLIANT"
    else:
        status = "INCONCLUSIVE"
    return {
        "status": status,
        "approved_scope_complete": approved_scope_complete,
        "counts": {outcome.value: counts[outcome] for outcome in RequirementOutcome},
    }


_REVIEW_GAPS = {
    "APPLICABILITY_UNRESOLVED", "MISSING_EVIDENCE", "INSUFFICIENT_EVIDENCE",
    "UNCERTAIN_EVIDENCE", "NOT_DETECTED_IN_PHOTOS", "OFFICER_MUST_VERIFY", "OBSERVATION",
}


def evidence_review_coverage(findings: list[dict]) -> dict:
    """Classify review observations without deriving legal determinations from them."""
    outcomes = []
    for finding in findings:
        unresolved = (
            finding.get("applicability") in {"UNRESOLVED", "REVIEW_REQUIRED"}
            or finding.get("finding") in _REVIEW_GAPS
            or finding.get("evidence_state") in _REVIEW_GAPS
        )
        outcome = RequirementOutcome.INCONCLUSIVE if unresolved else RequirementOutcome.NOT_ASSESSED
        finding["requirement_outcome"] = outcome.value
        outcomes.append(outcome)
    return summarize(outcomes, approved_scope_complete=False)
