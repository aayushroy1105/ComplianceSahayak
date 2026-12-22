"""All observations in this suite are synthetic."""

import json
import unittest
from datetime import date

from evaluate import CONFIG, PACKAGE, RULES, evaluate, filter_version

WHOLESALE = {
    "synthetic": True,
    "event_date": "2026-12-21",
    "jurisdiction": "IN",
    "scope_confirmed": True,
    "exceptions_excluded": True,
    "evidence_consistent": True,
    "wholesale_package": True,
    "similar_declaration_required_by_other_law": False,
    "commodity_and_full_package_verified": True,
    "identity_declaration_satisfies_rule_24_b": True,
}

APPLICATION = {
    "synthetic": True,
    "event_date": "2026-06-02",
    "jurisdiction": "IN",
    "scope_confirmed": True,
    "exceptions_excluded": True,
    "evidence_consistent": True,
    "company_application_completed": True,
    "complete_application_verified": True,
    "responsible_director_name_declared": True,
}


class ReviewTests(unittest.TestCase):
    def test_wholesale_identity(self):
        for value, expected in [(True, "PASS"), (False, "FAIL"), (None, "INCONCLUSIVE")]:
            with self.subTest(value=value):
                result = evaluate("P6-DUTY-021", dict(WHOLESALE, identity_declaration_satisfies_rule_24_b=value))
                self.assertEqual(result.outcome, expected)

    def test_exemption_and_state_scope(self):
        changes = [
            {"similar_declaration_required_by_other_law": True},
            {"similar_declaration_required_by_other_law": None},
            {"jurisdiction": "IN-DL", "scope_confirmed": False},
            {"jurisdiction": "US"},
            {"wholesale_package": False},
            {"exceptions_excluded": False},
        ]
        for change in changes:
            with self.subTest(change=change):
                evidence = dict(WHOLESALE, identity_declaration_satisfies_rule_24_b=False)
                self.assertEqual(evaluate("P6-DUTY-021", dict(evidence, **change)).outcome, "INCONCLUSIVE")

    def test_company_director(self):
        for value, expected in [(True, "PASS"), (False, "FAIL"), (None, "INCONCLUSIVE")]:
            with self.subTest(value=value):
                result = evaluate("P6-DUTY-038", dict(APPLICATION, responsible_director_name_declared=value))
                self.assertEqual(result.outcome, expected)
        self.assertEqual(evaluate("P6-DUTY-038", dict(APPLICATION, company_application_completed=False)).outcome, "INCONCLUSIVE")

    def test_director_publication_day(self):
        for event, after, outcome in [
            ("2026-05-29", True, "INCONCLUSIVE"),
            ("2026-05-31", True, "INCONCLUSIVE"),
            ("2026-06-01", None, "INCONCLUSIVE"),
            ("2026-06-01", False, "INCONCLUSIVE"),
            ("2026-06-01", True, "PASS"),
            ("2026-06-02", None, "PASS"),
            ("2026-12-22", None, "INCONCLUSIVE"),
        ]:
            with self.subTest(event=event, after=after):
                obs = dict(APPLICATION, event_date=event, after_gazette_publication=after)
                self.assertEqual(evaluate("P6-DUTY-038", obs).outcome, outcome)

    def test_uncertain_facts(self):
        cases = [
            {"event_date": None}, {"event_date": "2026-02-29"}, {"event_date": "2011-03-31"},
            {"evidence_consistent": False}, {"scope_confirmed": None},
            {"commodity_and_full_package_verified": False}, {"synthetic": False},
            {"identity_declaration_satisfies_rule_24_b": 0},
        ]
        for change in cases:
            with self.subTest(change=change):
                self.assertEqual(evaluate("P6-DUTY-021", dict(WHOLESALE, **change)).outcome, "INCONCLUSIVE")

    def test_malformed_input_fails_closed(self):
        for candidate, obs in [
            ([], WHOLESALE), ("P6-DUTY-021", None), ("P6-DUTY-021", []),
            ("P6-DUTY-021", dict(WHOLESALE, jurisdiction=[])),
            ("P6-DUTY-021", dict(WHOLESALE, event_date="20261221")),
            ("P6-DUTY-021", dict(WHOLESALE, event_date="2026-W52-1")),
        ]:
            with self.subTest(candidate=candidate, obs=obs):
                self.assertEqual(evaluate(candidate, obs).outcome, "INCONCLUSIVE")

    def test_state_substantive_scope_and_repeated_evaluations(self):
        evidence = dict(WHOLESALE, jurisdiction="IN-DL", central_substantive_scope_confirmed=True)
        candidate = "P6-DUTY-021"
        for changes, expected in [
            ({}, "PASS"),
            ({"identity_declaration_satisfies_rule_24_b": False}, "FAIL"),
            ({"central_substantive_scope_confirmed": None}, "INCONCLUSIVE"),
            ({"jurisdiction": "IN-XX"}, "INCONCLUSIVE"),
            ({"evidence_consistent": False}, "INCONCLUSIVE"),
            ({}, "PASS"),
        ]:
            with self.subTest(changes=changes):
                self.assertEqual(evaluate(candidate, dict(evidence, **changes)).outcome, expected)

    def test_filter_version_and_review(self):
        dates = [
            ("2026-06-30", None), ("2026-07-01", "P6-DUTY-014"), ("2027-06-30", "P6-DUTY-014"),
            ("2027-07-01", "P6-DUTY-015"), ("2027-07-02", "P6-DUTY-015"),
        ]
        for day, version in dates:
            with self.subTest(day=day):
                self.assertEqual(filter_version(date.fromisoformat(day)), version)
        for candidate, day in [("P6-DUTY-014", "2026-07-01"), ("P6-DUTY-015", "2027-07-01")]:
            for imported, searchable, sortable, model in [
                (True, True, True, "inventory"),
                (True, True, False, "marketplace"),
                (True, False, True, "marketplace"),
                (True, None, None, "marketplace"),
                (False, True, True, "inventory"),
            ]:
                with self.subTest(candidate=candidate, model=model, searchable=searchable, sortable=sortable):
                    evidence = dict(WHOLESALE, event_date=day, imported_product=imported,
                                    searchable=searchable, sortable=sortable, model=model)
                    self.assertEqual(evaluate(candidate, evidence).outcome, "INCONCLUSIVE")
        self.assertEqual(evaluate("P6-DUTY-015", dict(WHOLESALE, event_date="2027-06-30")).reason,
                         "filter_version_not_applicable_to_date")

    def test_non_executable_records(self):
        for record in RULES.values():
            if record["category"] == "A":
                continue
            with self.subTest(candidate=record["candidate_id"]):
                result = evaluate(record["candidate_id"], WHOLESALE)
                self.assertEqual(result.outcome, "INCONCLUSIVE")
                if record["category"] == "C":
                    self.assertEqual(result.reason, "quarantined")

    def test_fact_dependent_exemptions_and_historical_rules(self):
        scenarios = [
            ("EXM-005", {"packer": "restaurant", "food": "meal", "packing": "on_order"}),
            ("EXM-005", {"packer": "independent_factory", "seller": "restaurant"}),
            ("EXM-005", {"packer": "cloud_kitchen", "seller": "marketplace"}),
            ("EXM-012", {"event_date": "2017-12-31"}),
            ("EXM-012", {"event_date": "2018-01-01"}),
            ("P6-DUTY-043", {"sop_header_date": "2023-01-15", "sop_signature_date": "2023-12-29"}),
            ("P6-DUTY-040", {"advertised_price": "wholesale"}),
            ("P6-DUTY-041", {"advertised_price": "retail", "font_matches": False}),
            ("P6-DUTY-018", {"event_date": "2023-06-01"}),
            ("P6-DUTY-018", {"event_date": "2023-10-02"}),
        ]
        for candidate, change in scenarios:
            with self.subTest(candidate=candidate, change=change):
                self.assertEqual(evaluate(candidate, dict(WHOLESALE, **change)).outcome, "INCONCLUSIVE")

    def test_manifest_and_isolation(self):
        self.assertEqual(len(RULES), 64)
        self.assertEqual(len(CONFIG["records"]), len(RULES))
        sources = json.loads((PACKAGE / "source_manifest.json").read_text())
        self.assertEqual(sources["archive_sha256"], CONFIG["archive_sha256"])
        pins = {row["source_id"]: row for row in sources["records"]}
        self.assertFalse(CONFIG["enabled_in_production"])
        for row in RULES.values():
            self.assertFalse(row["enabled_in_production"])
            self.assertIsNone(row["qualified_human_approval"])
            for reference in row["source_bindings"]:
                source = pins[reference["source_id"]]
                self.assertEqual(reference["sha256"], source["sha256"])
                self.assertTrue(all(1 <= p <= source["physical_page_count"] for p in reference["pages"]))
        self.assertEqual(evaluate("unknown", WHOLESALE).outcome, "INCONCLUSIVE")


if __name__ == "__main__":
    unittest.main()
