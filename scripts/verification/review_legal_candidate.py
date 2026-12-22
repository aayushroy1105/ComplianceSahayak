"""Preview the Phase 10C catalogue using confirmed, offline fixture facts."""

import argparse
from datetime import date
from hashlib import sha256
import json
from pathlib import Path


CATALOGUE = Path(__file__).resolve().parents[2] / "docs/legal/PHASE_10C_OBLIGATION_CATALOGUE.json"


def review(facts, dates, evidence):
    data = CATALOGUE.read_bytes()
    catalogue = json.loads(data)
    findings = []
    for row in catalogue["obligations"]:
        predicate = row["applicability"]
        observed_date = dates.get(row["date_basis"])
        if predicate is None:
            state = "LEGAL_REVIEW_REQUIRED"
        elif observed_date is None:
            state = "DATE_UNRESOLVED"
        elif observed_date < date.fromisoformat(row["effective_from"]):
            state = "NOT_YET_EFFECTIVE"
        elif row["effective_to_exclusive"] and observed_date >= date.fromisoformat(row["effective_to_exclusive"]):
            state = "SUPERSEDED"
        elif any(facts.get(key) is (not value) for key, value in predicate.items()):
            state = "NOT_APPLICABLE"
        elif any(facts.get(key) is not value for key, value in predicate.items()):
            state = "SCOPE_UNRESOLVED"
        elif not evidence.get(row["id"]):
            state = "INSUFFICIENT_EVIDENCE"
        else:
            state = "EVIDENCE_REVIEW_REQUIRED"
        findings.append({
            "id": row["id"],
            "reference": row["citation"],
            "state": state,
            "requirement": row["requirement"],
            "evidence_required": row["evidence_required"],
            "evidence_references": evidence.get(row["id"], []),
            "open_question": row["open_question"],
        })
    return {
        "outcome": "INCONCLUSIVE",
        "reason": "The catalogue has unresolved legal coverage and no qualified sign-off.",
        "version": f'{catalogue["generation"]} {sha256(data).hexdigest()[:12]}',
        "findings": findings,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="JSON with confirmed facts, dates and evidence references")
    args = parser.parse_args()
    inputs = json.loads(args.fixture.read_text())
    dates = {key: date.fromisoformat(value) for key, value in inputs["dates"].items()}
    print(json.dumps(review(inputs["facts"], dates, inputs["evidence"]), indent=2))
