"""Offline review of synthetic observations. No application or database imports."""

import csv
import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import NamedTuple

PACKAGE = Path(__file__).resolve().parent
CONFIG = json.loads((PACKAGE / "rules.json").read_text())
RULES = {row["candidate_id"]: row for row in CONFIG["records"]}
CUTOFF = date.fromisoformat(CONFIG["cutoff"])
with (PACKAGE.parent / "STATE_UT_AUTHORITY_MATRIX.csv").open(newline="") as matrix:
    STATE_UT_CODES = {row["code"] for row in csv.DictReader(matrix)}


class Result(NamedTuple):
    outcome: str
    reason: str


def filter_version(event_date):
    """Select wording for research, including the future version stated in 312(E)."""
    for candidate_id in ("P6-DUTY-014", "P6-DUTY-015"):
        if within_interval(RULES[candidate_id], event_date):
            return candidate_id
    return None


def within_interval(rule, event_date):
    end = rule["effective_to_exclusive"]
    return event_date >= date.fromisoformat(rule["effective_from"]) and (
        end is None or event_date < date.fromisoformat(end)
    )


def check_wholesale_identity(observations):
    if observations.get("wholesale_package") is not True:
        return Result("INCONCLUSIVE", "wholesale_scope_unproved")
    if observations.get("similar_declaration_required_by_other_law") is not False:
        return Result("INCONCLUSIVE", "rule_24_proviso_requires_resolution")
    if observations.get("commodity_and_full_package_verified") is not True:
        return Result("INCONCLUSIVE", "commodity_or_package_evidence_incomplete")
    observed = observations.get("identity_declaration_satisfies_rule_24_b")
    if observed is True:
        return Result("PASS", "verified_wholesale_identity_declaration")
    if observed is False:
        return Result("FAIL", "affirmative_wholesale_identity_declaration_defect")
    return Result("INCONCLUSIVE", "declaration_finding_missing")


def check_company_director(event_date, observations):
    if event_date == date(2026, 6, 1) and observations.get("after_gazette_publication") is not True:
        return Result("INCONCLUSIVE", "same_day_publication_order_unproved")
    if observations.get("company_application_completed") is not True:
        return Result("INCONCLUSIVE", "completed_company_application_unproved")
    if observations.get("complete_application_verified") is not True:
        return Result("INCONCLUSIVE", "application_record_incomplete")
    observed = observations.get("responsible_director_name_declared")
    if observed is True:
        return Result("PASS", "verified_director_name_in_application")
    if observed is False:
        return Result("FAIL", "affirmative_omission_in_complete_application")
    return Result("INCONCLUSIVE", "director_field_finding_missing")


def evaluate(candidate_id, observations):
    """Return a scoped synthetic assessment or a reason for manual review."""
    if not isinstance(observations, Mapping):
        return Result("INCONCLUSIVE", "observations_not_a_mapping")
    if observations.get("synthetic") is not True:
        return Result("INCONCLUSIVE", "synthetic_observations_only")
    if not isinstance(candidate_id, str):
        return Result("INCONCLUSIVE", "unknown_candidate")
    rule = RULES.get(candidate_id)
    if rule is None:
        return Result("INCONCLUSIVE", "unknown_candidate")
    if rule["category"] == "C":
        return Result("INCONCLUSIVE", "quarantined")
    try:
        raw_date = observations.get("event_date")
        event_date = date.fromisoformat(raw_date)
        if event_date.isoformat() != raw_date:
            return Result("INCONCLUSIVE", "event_date_missing_or_invalid")
    except (TypeError, ValueError):
        return Result("INCONCLUSIVE", "event_date_missing_or_invalid")

    if candidate_id in ("P6-DUTY-014", "P6-DUTY-015"):
        if filter_version(event_date) != candidate_id:
            return Result("INCONCLUSIVE", "filter_version_not_applicable_to_date")
        if observations.get("imported_product") is not True:
            return Result("INCONCLUSIVE", "imported_product_scope_unproved")
        if observations.get("searchable") is not True or observations.get("sortable") is not True:
            return Result("INCONCLUSIVE", "filter_feature_evidence_requires_review")
        return Result("INCONCLUSIVE", "filter_actor_and_implementation_require_review")
    if rule["category"] != "A":
        return Result("INCONCLUSIVE", "provisional_review_only")

    if event_date > CUTOFF or not within_interval(rule, event_date):
        return Result("INCONCLUSIVE", "outside_verified_draft_window")
    jurisdiction = observations.get("jurisdiction")
    if not isinstance(jurisdiction, str) or observations.get("scope_confirmed") is not True:
        return Result("INCONCLUSIVE", "jurisdiction_or_scope_unproved")
    if jurisdiction != "IN" and (
        jurisdiction not in STATE_UT_CODES or observations.get("central_substantive_scope_confirmed") is not True
    ):
        return Result("INCONCLUSIVE", "jurisdiction_or_scope_unproved")
    if observations.get("exceptions_excluded") is not True:
        return Result("INCONCLUSIVE", "exception_status_unresolved_or_applies")
    if observations.get("evidence_consistent") is not True:
        return Result("INCONCLUSIVE", "missing_or_conflicting_evidence")

    if candidate_id == "P6-DUTY-021":
        return check_wholesale_identity(observations)
    if candidate_id == "P6-DUTY-038":
        return check_company_director(event_date, observations)
    return Result("INCONCLUSIVE", "no_isolated_predicate_defined")
