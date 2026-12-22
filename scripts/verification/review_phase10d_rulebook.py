"""Evaluate the immutable Phase 10D rulebook against offline, dated observations."""

import argparse
from datetime import date
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = ROOT / "docs/legal/PHASE_10D_OBLIGATION_CATALOGUE.json"
LEDGER = ROOT / "docs/legal/PHASE_10D_SOURCE_TO_RULE_LEDGER.json"
MISSING = object()
CONFLICT = object()


def observation(facts, key):
    """Every usable value has a reference. Distinct reported values are a conflict."""
    records = facts.get(key, [])
    if not isinstance(records, list):
        return MISSING
    entries = [entry for entry in records if isinstance(entry, dict) and "value" in entry
               and isinstance(entry.get("reference"), str) and entry["reference"].strip()]
    if not entries:
        return MISSING
    value = entries[0]["value"]
    if any(type(item["value"]) is not type(value) or item["value"] != value for item in entries[1:]):
        return CONFLICT
    return value


def assess_rule(rule, facts):
    event = observation(facts, rule["date_basis"])
    if event is CONFLICT:
        return "CONFLICTING_EVIDENCE"
    try:
        event = date.fromisoformat(event)
    except (ValueError, TypeError):
        return "EVENT_DATE_UNRESOLVED"
    if event < date.fromisoformat(rule["effective_from"]):
        return "NOT_YET_EFFECTIVE"
    end = rule["effective_to_exclusive"]
    if end and event >= date.fromisoformat(end):
        return "SUPERSEDED"
    preconditions = [observation(facts, key) for key in rule.get("review_preconditions", [])]
    if any(value is CONFLICT for value in preconditions):
        return "CONFLICTING_EVIDENCE"
    if any(value is not True for value in preconditions):
        return "SCOPE_UNRESOLVED"
    scope = [(observation(facts, key), expected) for key, expected in rule["scope"].items()]
    if any(value is CONFLICT for value, _ in scope):
        return "CONFLICTING_EVIDENCE"
    if any(type(value) is type(expected) and value != expected for value, expected in scope):
        return "DEFINITELY_NOT_APPLICABLE"
    if any(type(value) is not type(expected) for value, expected in scope):
        return "SCOPE_UNRESOLVED"

    if limit := rule.get("quantity_exemption"):
        form, quantity, unit = [observation(facts, key) for key in ("physical_form", "net_content", "net_unit")]
        if any(value is CONFLICT for value in (form, quantity, unit)):
            return "CONFLICTING_EVIDENCE"
        if not isinstance(form, str) or form not in limit or unit != limit[form]["unit"]:
            return "EXEMPTION_NOT_ESTABLISHED"
        try:
            quantity = Decimal(quantity) if type(quantity) in (int, str) else Decimal("NaN")
        except InvalidOperation:
            return "EXEMPTION_NOT_ESTABLISHED"
        if not quantity.is_finite() or quantity <= 0:
            return "EXEMPTION_NOT_ESTABLISHED"
        return "EXEMPTION_VERIFIED" if quantity <= limit[form]["maximum"] else "EXEMPTION_UNAVAILABLE"

    if rule.get("effect") == "partial_exemption":
        return "EXEMPTION_VERIFIED"
    evidence_keys = rule["evidence_observations"]
    evidence = [observation(facts, key) for key in evidence_keys]
    if any(value is CONFLICT for value in evidence):
        return "CONFLICTING_EVIDENCE"
    if any(type(value) is not bool for value in evidence):
        return "APPLICABLE_EVIDENCE_MISSING"
    if all(evidence):
        return "EVIDENCE_SUPPORTS_REQUIREMENT"
    return "EVIDENCE_SUPPORTS_NONCONFORMITY"


def evaluate(facts):
    catalogue_bytes = CATALOGUE.read_bytes()
    catalogue = json.loads(catalogue_bytes)
    if sha256(LEDGER.read_bytes()).hexdigest() != catalogue["ledger_sha256"]:
        raise ValueError("Phase 10D source ledger hash mismatch")
    results = []
    for obligation in catalogue["obligations"]:
        rule = obligation["rule"]
        keys = set()
        if rule:
            keys = {rule["date_basis"], *rule["scope"], *rule.get("evidence_observations", []),
                    *rule.get("review_preconditions", [])}
            if rule.get("quantity_exemption"):
                keys.update(("physical_form", "net_content", "net_unit"))
        results.append({
            "id": obligation["id"],
            "state": assess_rule(rule, facts) if rule else "LEGAL_REVIEW_REQUIRED",
            "citation": obligation["citation"],
            "required_evidence": obligation["required_evidence"],
            "evidence": {key: facts[key] for key in sorted(keys) if key in facts},
            "exemption_scope": obligation.get("exemption_scope"),
            "qualified_review": obligation["qualified_review"],
            "open_question": obligation["open_question"],
        })
    return {
        "version": f'{catalogue["version"]} {sha256(catalogue_bytes).hexdigest()[:12]}',
        "outcome": "INCONCLUSIVE",
        "reason": "Coverage and legal approval are incomplete. Clause states are review findings only.",
        "findings": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path, help="JSON object mapping fact names to observations with references")
    args = parser.parse_args()
    print(json.dumps(evaluate(json.loads(args.fixture.read_text())), indent=2))
