from hashlib import sha256
import json
from pathlib import Path
from runpy import run_path

import pytest


ROOT = Path(__file__).resolve().parents[3]
LEGAL = ROOT / "docs/legal"
evaluate = run_path(str(ROOT / "scripts/verification/review_phase10d_rulebook.py"))["evaluate"]
INITIAL = "ecommerce-filter-initial"
LATER = "ecommerce-filter-substituted"
BATCH = "cosmetic-batch-small"
INGREDIENTS = "cosmetic-ingredient-small"
INFANT = "food-infant-rda-and-servings"


def evidence(**values):
    return {key: [{"value": value, "reference": f"fixture:{key}"}] for key, value in values.items()}


def states(facts):
    result = evaluate(facts)
    assert result["outcome"] == "INCONCLUSIVE"
    return {row["id"]: row["state"] for row in result["findings"]}


@pytest.mark.parametrize(("day", "current", "replacement"), [
    ("2026-06-30", "NOT_YET_EFFECTIVE", "NOT_YET_EFFECTIVE"),
    ("2026-07-01", "EVIDENCE_SUPPORTS_REQUIREMENT", "NOT_YET_EFFECTIVE"),
    ("2027-06-30", "EVIDENCE_SUPPORTS_REQUIREMENT", "NOT_YET_EFFECTIVE"),
    ("2027-07-01", "SUPERSEDED", "EVIDENCE_SUPPORTS_REQUIREMENT"),
])
def test_listing_dates_and_historical_observations(day, current, replacement):
    status = states(evidence(listing_event=day, inspection="2029-01-01",
                             ecommerce_entity=True, imported=True, selling=True, offering_for_sale=True,
                             listing_filter_available=True, listing_origin_searchable=True,
                             listing_origin_sortable=True))
    assert (status[INITIAL], status[LATER]) == (current, replacement)


@pytest.mark.parametrize(("observations", "expected"), [
    ({"imported": False}, "DEFINITELY_NOT_APPLICABLE"),
    ({"imported": "UNKNOWN"}, "SCOPE_UNRESOLVED"),
    ({"listing_origin_sortable": None}, "APPLICABLE_EVIDENCE_MISSING"),
    ({"listing_origin_sortable": False}, "EVIDENCE_SUPPORTS_NONCONFORMITY"),
    ({"listing_origin_sortable": True}, "EVIDENCE_SUPPORTS_REQUIREMENT"),
])
@pytest.mark.parametrize(("rule_id", "day"), [(INITIAL, "2026-07-01"), (LATER, "2027-07-01")])
def test_listing_scope_and_direct_evidence(rule_id, day, observations, expected):
    facts = evidence(listing_event=day, ecommerce_entity=True, imported=True, selling=True,
                     offering_for_sale=True, listing_filter_available=True, listing_origin_searchable=True)
    assert states(facts | evidence(**observations))[rule_id] == expected


def test_conflicting_and_unsourced_evidence():
    facts = evidence(listing_event="2026-11-29", ecommerce_entity=True, imported=True, selling=True,
                     listing_filter_available=True, listing_origin_searchable=True, listing_origin_sortable=False)
    facts["listing_origin_sortable"].extend(evidence(listing_origin_sortable=True)["listing_origin_sortable"])
    assert states(facts)[INITIAL] == "CONFLICTING_EVIDENCE"
    facts["listing_origin_sortable"] = [{"value": True, "reference": ""}]
    assert states(facts)[INITIAL] == "APPLICABLE_EVIDENCE_MISSING"
    facts["listing_event"] = [{"value": "2026-11-29", "reference": ""}]
    assert states(facts)[INITIAL] == "EVENT_DATE_UNRESOLVED"
    facts["listing_event"] = evidence(listing_event="2026-11-29")["listing_event"]
    facts["listing_event"] += evidence(listing_event="2026-11-30")["listing_event"]
    assert states(facts)[INITIAL] == "CONFLICTING_EVIDENCE"


@pytest.mark.parametrize(("form", "quantity", "unit", "batch", "ingredients"), [
    ("solid", "10", "g", "EXEMPTION_VERIFIED", "EXEMPTION_VERIFIED"),
    ("solid", "10.01", "g", "EXEMPTION_UNAVAILABLE", "EXEMPTION_VERIFIED"),
    ("semi-solid", 30, "g", "EXEMPTION_UNAVAILABLE", "EXEMPTION_VERIFIED"),
    ("semi-solid", "30.001", "g", "EXEMPTION_UNAVAILABLE", "EXEMPTION_UNAVAILABLE"),
    ("liquid", 25, "ml", "EXEMPTION_VERIFIED", "EXEMPTION_VERIFIED"),
    ("liquid", "25.01", "ml", "EXEMPTION_UNAVAILABLE", "EXEMPTION_VERIFIED"),
    ("liquid", 60, "ml", "EXEMPTION_UNAVAILABLE", "EXEMPTION_VERIFIED"),
    ("liquid", "60.01", "ml", "EXEMPTION_UNAVAILABLE", "EXEMPTION_UNAVAILABLE"),
    ("liquid", "25", "g", "EXEMPTION_NOT_ESTABLISHED", "EXEMPTION_NOT_ESTABLISHED"),
    ("solid", "0", "g", "EXEMPTION_NOT_ESTABLISHED", "EXEMPTION_NOT_ESTABLISHED"),
    ("solid", "NaN", "g", "EXEMPTION_NOT_ESTABLISHED", "EXEMPTION_NOT_ESTABLISHED"),
    ("solid", None, "g", "EXEMPTION_NOT_ESTABLISHED", "EXEMPTION_NOT_ESTABLISHED"),
])
def test_cosmetic_thresholds_and_parallel_requirements(form, quantity, unit, batch, ingredients):
    facts = evidence(cosmetic_supply_event="2026-11-29", cosmetic=True, non_soap_cosmetic=True,
                     operative_cosmetic_rule34_confirmed=True, physical_form=form,
                     net_content=quantity, net_unit=unit)
    result = states(facts)
    assert (result[BATCH], result[INGREDIENTS]) == (batch, ingredients)
    assert result["retail-quantity"] == "LEGAL_REVIEW_REQUIRED"
    assert result["cosmetic-hazard"] == "LEGAL_REVIEW_REQUIRED"


@pytest.mark.parametrize(("day", "expected"), [
    ("2027-06-30", "NOT_YET_EFFECTIVE"),
    ("2027-07-01", "EXEMPTION_VERIFIED"),
])
def test_infant_limited_exemption_and_transition(day, expected):
    result = states(evidence(food_labelling_event=day, food=True, infant_nutrition_definition_confirmed=True))
    assert result[INFANT] == expected
    assert result["food-nonretail-label"] == "LEGAL_REVIEW_REQUIRED"
    assert result["food-party-explanation"] == "LEGAL_REVIEW_REQUIRED"


def test_out_of_scope_and_unconfirmed_exemptions():
    facts = evidence(food_labelling_event="2027-07-01", food=True,
                     cosmetic_supply_event="2026-11-29", cosmetic=True, non_soap_cosmetic=False,
                     operative_cosmetic_rule34_confirmed=True)
    assert states(facts)[INFANT] == "SCOPE_UNRESOLVED"
    assert states(facts | evidence(infant_nutrition_definition_confirmed=False))[INFANT] == "DEFINITELY_NOT_APPLICABLE"
    assert states(facts)[BATCH] == "SCOPE_UNRESOLVED"
    assert states(facts | evidence(non_soap_cosmetic=True, operative_cosmetic_rule34_confirmed=None))[BATCH] == "SCOPE_UNRESOLVED"
    assert states(facts | evidence(cosmetic_supply_event="2020-12-14"))[INGREDIENTS] == "NOT_YET_EFFECTIVE"
    facts.update(evidence(physical_form="liquid", net_unit="ml", net_content=25))
    facts["net_content"] += evidence(net_content=40)["net_content"]
    assert states(facts)[INGREDIENTS] == "CONFLICTING_EVIDENCE"


def test_ledger_completeness_and_candidate_immutability():
    path = LEGAL / "PHASE_10D_SOURCE_TO_RULE_LEDGER.json"
    ledger = json.loads(path.read_bytes())
    catalogue = json.loads((LEGAL / "PHASE_10D_OBLIGATION_CATALOGUE.json").read_bytes())
    prior = LEGAL / "PHASE_10C_OBLIGATION_CATALOGUE.json"
    assert ledger["prior_catalogue_sha256"] == sha256(prior.read_bytes()).hexdigest()
    assert catalogue["ledger_sha256"] == sha256(path.read_bytes()).hexdigest()
    assert not catalogue["decision_grade"] and not catalogue["activation_supported"]
    sources = {row["source_id"]: row for row in ledger["sources"]}
    rows = {row["id"]: row for row in ledger["provisions"]}
    assert len(sources) == len(ledger["sources"]) and len(rows) == len(ledger["provisions"])
    assert len(ledger["previous_register_ids"]) == 53
    assert set(ledger["previous_register_ids"]) <= sources.keys()
    assert all(source["document_verified"] for source_id, source in sources.items()
               if source_id in ledger["previous_register_ids"])
    assert {r["from_phase_10c"] for r in rows.values() if r["from_phase_10c"]} == {
        r["id"] for r in json.loads(prior.read_bytes())["obligations"]
    }
    for row in rows.values():
        source = sources[row["source_id"]]
        citation = row["citation"]
        assert row["id"] in source["provision_ids"]
        assert row["id"] in source["page_navigation"][str(citation["pdf_page"])]["provision_rows"]
        assert 1 <= citation["pdf_page"] <= source["page_count"]
        assert source["sha256"] == citation["source_sha256"]
        assert not row["stages"]["legal_approval"]
    for row in catalogue["obligations"]:
        disposition = rows[row["ledger_id"]]
        assert row["citation"] == disposition["citation"]
        assert row["requirement"] == disposition["excerpt"]
        assert (row["rule"] is not None) == disposition["stages"]["implementation"]
        if row["rule"]:
            assert row["test_fixture"] == "apps/backend/tests/test_phase10d_rulebook.py"
    assert rows["device-udi"]["legal_status"] == "SUPERSEDED_ORIGINAL_TEXT"
    assert rows["device-udi-appointed"]["stages"]["legal_approval"] is False
    assert rows["jan-legal-metrology-enforcement"]["effective_from"] == "2026-05-01"
    assert json.loads((LEGAL / "PHASE_10D_LEGAL_REVIEW_SIGNOFF.json").read_bytes())["approvals"] == []
