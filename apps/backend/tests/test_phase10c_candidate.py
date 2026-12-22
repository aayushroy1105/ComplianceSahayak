from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path

import pytest


ROOT = Path(__file__).resolve().parents[3]
LEGAL = ROOT / "docs/legal"
review = run_path(str(ROOT / "scripts/verification/review_legal_candidate.py"))["review"]
CONFIRMED = {"ecommerce_entity": True, "imported": True, "selling": True, "offering_for_sale": True}
INITIAL = "ecommerce-filter-initial"
REPLACEMENT = "ecommerce-filter-substituted"


def findings(day, facts=CONFIRMED, evidence=None, *, date_basis="listing_event"):
    result = review(facts, {date_basis: date.fromisoformat(day)}, evidence or {})
    assert result["outcome"] == "INCONCLUSIVE"
    return {row["id"]: row for row in result["findings"]}


@pytest.mark.parametrize(("day", "initial", "replacement"), [
    ("2026-06-30", "NOT_YET_EFFECTIVE", "NOT_YET_EFFECTIVE"),
    ("2026-07-01", "INSUFFICIENT_EVIDENCE", "NOT_YET_EFFECTIVE"),
    ("2027-06-30", "INSUFFICIENT_EVIDENCE", "NOT_YET_EFFECTIVE"),
    ("2027-07-01", "SUPERSEDED", "INSUFFICIENT_EVIDENCE"),
])
def test_listing_version_boundary(day, initial, replacement):
    rows = findings(day)
    assert rows[INITIAL]["state"] == initial
    assert rows[REPLACEMENT]["state"] == replacement
    assert rows[INITIAL]["reference"]["source_id"] == "PCR-11"
    assert rows[REPLACEMENT]["reference"]["source_id"] == "PCR-12"


@pytest.mark.parametrize(("facts", "expected"), [
    ({"imported": False}, "NOT_APPLICABLE"),
    ({"imported": "UNKNOWN"}, "SCOPE_UNRESOLVED"),
    ({"imported": 0}, "SCOPE_UNRESOLVED"),
    ({"ecommerce_entity": False}, "NOT_APPLICABLE"),
    ({"selling": False}, "NOT_APPLICABLE"),
])
def test_confirmed_scope_only(facts, expected):
    assert findings("2026-11-29", CONFIRMED | facts)[INITIAL]["state"] == expected


def test_actual_listing_date_and_evidence_are_separate():
    rows = findings("2027-07-01", date_basis="inspection")
    assert rows[REPLACEMENT]["state"] == "DATE_UNRESOLVED"
    evidence = {REPLACEMENT: ["fixture:listing-and-filter"]}
    rows = findings("2027-07-01", evidence=evidence)
    assert rows[REPLACEMENT]["state"] == "EVIDENCE_REVIEW_REQUIRED"
    assert rows[REPLACEMENT]["evidence_references"] == evidence[REPLACEMENT]
    assert rows[REPLACEMENT]["reference"]["pdf_page"] == 2


def test_unresolved_scope_does_not_cancel_parallel_obligations():
    rows = findings("2026-11-29", CONFIRMED | {"imported": False})
    assert rows[INITIAL]["state"] == "NOT_APPLICABLE"
    for obligation in ("food-party-explanation", "cosmetic-batch-small", "chapter-ii-exclusions-2017",
                       "pan-masala-material", "pan-masala-small-pack", "dpco-formulations"):
        assert rows[obligation]["state"] == "LEGAL_REVIEW_REQUIRED"


def test_register_links_and_candidate_are_immutable_and_unapproved():
    catalogue_file = LEGAL / "PHASE_10C_OBLIGATION_CATALOGUE.json"
    content = catalogue_file.read_bytes()
    catalogue = json.loads(content)
    original = ROOT / "apps/backend/app/legal/gazette_review.json"
    assert catalogue["baseline_sha256"] == sha256(original.read_bytes()).hexdigest()
    assert catalogue["assessment_grade"] is False
    assert review({}, {}, {})["version"] == f'10C.1 {sha256(content).hexdigest()[:12]}'
    register = json.loads((LEGAL / "PHASE_10C_SOURCE_REGISTER.json").read_text())
    sources = {row["source_id"]: row for row in register["sources"]}
    obligations = {row["id"]: row for row in catalogue["obligations"]}
    assert len(obligations) == len(catalogue["obligations"])
    for row in obligations.values():
        assert row["qualified_review"] == "PENDING"
        citation = row["citation"]
        source = sources[citation["source_id"]]
        assert citation["source_sha256"] == source["sha256"]
        assert 1 <= citation["pdf_page"] <= source["page_count"]
        assert {"obligation_id": row["id"], "pdf_page": citation["pdf_page"],
                "clause": citation["clause"]} in source["references"]
        if supersedes := row["supersedes"]:
            assert obligations[supersedes]["effective_to_exclusive"] == row["effective_from"]
    signoff = json.loads((LEGAL / "PHASE_10C_LEGAL_REVIEW_SIGNOFF.json").read_text())
    assert signoff["state"] == "PENDING"
    assert signoff["signoffs"] == []
