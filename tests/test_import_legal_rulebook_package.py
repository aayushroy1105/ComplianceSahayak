"""Offline importer tests. The supplied corpus is read only, when present."""

import csv
from hashlib import sha256
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from scripts.verification import import_legal_rulebook_package as importer


AMENDMENT_CASES = (
    ("AMD-001", "insertion", "SINGLE_OPERATION"),
    ("AMD-002", "substitution", "SINGLE_OPERATION"),
    ("AMD-003", "omission_and_substitution", "MULTIPLE_OPERATIONS"),
    ("AMD-004", "insertion_and_substitution", "MULTIPLE_OPERATIONS"),
    ("AMD-005", "insertion_omission_and_amendment", "MULTIPLE_OPERATIONS"),
    ("AMD-006", "insertion", "SINGLE_OPERATION"),
    ("AMD-007", "insertion", "SINGLE_OPERATION"),
    ("AMD-008", "amendment_insertion_and_omission", "MULTIPLE_OPERATIONS"),
    ("AMD-009", "insertion", "MULTIPLE_OPERATIONS"),
    ("AMD-010", "major_overhaul_substitution_and_insertion", "MULTIPLE_OPERATIONS"),
    ("AMD-011", "omission_substitution_and_insertion", "MULTIPLE_OPERATIONS"),
    ("AMD-012", "insertion_then_substitution", "MULTIPLE_OPERATIONS"),
    ("AMD-013", "insertion_then_amendment", "MULTIPLE_OPERATIONS"),
    ("AMD-014", "insertion_and_substitution", "MULTIPLE_OPERATIONS"),
    ("AMD-015", "insertion", "MULTIPLE_OPERATIONS"),
    ("AMD-016", "insertion", "SINGLE_OPERATION"),
    ("AMD-017", "insertion_then_substitution", "MULTIPLE_OPERATIONS"),
    ("AMD-018", "insertion", "MULTIPLE_OPERATIONS"),
    ("AMD-019", "insertion_and_omission", "MULTIPLE_OPERATIONS"),
)


def fixture():
    sid = "SRC-029"
    pid = "PROV-0062"
    pdf = b"%PDF-synthetic fixture"
    row = {"source_id": sid, "relative_path": "a.pdf", "original_filename": "a.pdf", "page_count": 70,
           "file_size": len(pdf), "sha256": sha256(pdf).hexdigest(), "language": "hi-en"}
    provision = {"provision_id": pid, "source_id": sid, "page_index": "69-70",
                 "qualified_legal_approval_pending": True, "source_visually_verified": True,
                 "visual_verification_status": "inspected", "ocr_confidence_assessed": "synthetic",
                 "effective_date": "2011-04-01", "effective_date_reconciled": "reconciled_from_source"}
    pending = "pending_qualified_legal_review"
    rows = {
        "source_manifest.json": [row],
        "obligations.json": [{"obligation_id": "OBL-001", "linked_provision_ids": [pid],
                              "child_provision_relationships": [{"provision_id": pid}], "legal_approval_status": pending}],
        "amendment_history.json": [{"amendment_id": "AMD-001", "original_provision_id": pid,
                                    "amending_provision_id": pid, "source_references": [sid + ":p70"]}],
        "exemptions.json": [{"exemption_id": "EXM-001", "linked_provision_ids": [pid],
                             "legal_approval_status": pending, "related_obligations_remaining_applicable": ["OBL-001"]}],
        "evidence_requirements.json": [{"obligation_id": "OBL-001", "linked_provision_ids": [pid]}],
        "hindi_comparison.json": [
            {"hindi_page_index": n, "english_page_indices": [70], "linked_provision_ids": [pid],
             "bilingual_review_status": "REQUIRES_BILINGUAL_REVIEW",
             "comparison_status": "DIVERGENT" if n == 24 else "PROVISIONALLY_ALIGNED",
             "unresolved_question_id": "UQ-006" if n == 24 else None} for n in range(1, 37)],
        "applicability_matrix.json": {"dimensions": {}},
    }
    members = {name: importer.encoded(value) for name, value in rows.items()}
    members.update({name: b"synthetic" for name in ("README.md", "FINAL_COMPLETENESS_REPORT.md", "validate_package.py")})
    members["provisions.jsonl"] = importer.encoded(provision)
    members["unresolved_questions.md"] = "".join(f"## {key}: Synthetic question\n" for key in sorted(importer.QUESTIONS)).encode()
    members["source_documents/a.pdf"] = pdf
    stream = io.StringIO()
    writer = csv.writer(stream)
    writer.writerow(["source_id", "pdf_page_index", "filename", "visual_inspection_status", "ocr_status", "provision_ids"])
    for n in range(1, 71):
        status = "completed_hi_IN" if n <= 36 else "not_needed"
        writer.writerow([sid, n, "a.pdf", "inspected" if n == 69 else "not_inspected", status,
                         pid if n <= 36 or n >= 69 else ""])
        suffix = "_ocr_hi" if n <= 36 else ""
        members[f"extracted_text/{sid}/page_{n:04}{suffix}.txt"] = b"synthetic"
    members["page_coverage.csv"] = stream.getvalue().encode()
    return members


class ValidationTests(unittest.TestCase):
    def test_reviewed_operation_forms_and_unknown_labels(self):
        cases = AMENDMENT_CASES + (
            ("AMD-900", "insertion_omission", "MULTIPLE_OPERATIONS"),
            ("AMD-901", "amendment", "AMBIGUOUS_OR_INSUFFICIENTLY_STRUCTURED"),
            ("AMD-902", "unrecognized_and_unstructured", "AMBIGUOUS_OR_INSUFFICIENTLY_STRUCTURED"),
        )
        for key, operation, expected in cases:
            with self.subTest(amendment_id=key, operation=operation):
                self.assertEqual(importer.classify_amendment({"amendment_id": key, "operation": operation}), expected)

    def test_unmatched_repository_digest_rejects_exact_source_id(self):
        with TemporaryDirectory() as directory:
            repository = Path(directory)
            ledger = repository / "docs/legal/PHASE_10D_SOURCE_TO_RULE_LEDGER.json"
            ledger.parent.mkdir(parents=True)
            ledger.write_bytes(importer.encoded({"sources": [{"source_id": "PCR-01", "sha256": "a" * 64}]}))
            source = {"relative_path": "synthetic.pdf", "instrument_date": None, "publication_date": None}
            sources = {"SRC-001": {**source, "sha256": "a" * 64}, "SRC-099": {**source, "sha256": "b" * 64}}
            with self.assertRaisesRegex(ValueError, "^Unmatched repository source IDs: SRC-099$"):
                importer.repository_sources(repository, sources)

    def test_partial_coverage_preserves_assertion_and_counterpart(self):
        records, pages, visual, hindi, questions, _ = importer.validate(fixture())
        self.assertTrue(records["provisions"]["PROV-0062"]["source_visually_verified"])
        self.assertEqual(visual["PROV-0062"]["visual_page_coverage"], "partial")
        self.assertEqual(pages["SRC-029", 24]["direct_provision_ids"], [])
        self.assertEqual(pages["SRC-029", 24]["counterpart_provision_ids"], ["PROV-0062"])
        self.assertEqual(hindi[24]["unresolved_question_id"], "UQ-006")
        self.assertEqual(questions.keys(), importer.QUESTIONS)

    def test_source_hash_and_presence(self):
        for mutation, message in (("changed", "SHA-256"), ("missing", "Missing source PDF")):
            with self.subTest(mutation=mutation):
                members = fixture()
                path = "source_documents/a.pdf"
                if mutation == "changed":
                    members[path] += b"x"
                else:
                    del members[path]
                with self.assertRaisesRegex(ValueError, message):
                    importer.validate(members)

    def test_duplicate_logical_ids_and_json_keys(self):
        members = fixture()
        members["provisions.jsonl"] *= 2
        with self.assertRaisesRegex(ValueError, "Duplicate provision_id"):
            importer.validate(members)
        members = fixture()
        members["applicability_matrix.json"] = b'{"dimensions": {}, "dimensions": {}}'
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            importer.validate(members)

    def test_malformed_json(self):
        members = fixture()
        members["obligations.json"] = b"[{"
        with self.assertRaises(json.JSONDecodeError):
            importer.validate(members)

    def test_dangling_links_and_invalid_pages(self):
        cases = [
            ("provisions.jsonl", "source_id", "SRC-999", "Dangling"),
            ("amendment_history.json", "amending_provision_id", "PROV-9999", "Dangling"),
            ("amendment_history.json", "source_references", ["SRC-029:p71"], "Invalid page"),
            ("obligations.json", "child_provision_relationships", [{"provision_id": "PROV-9999"}], "Dangling"),
            ("exemptions.json", "linked_provision_ids", ["PROV-9999"], "Dangling"),
            ("exemptions.json", "related_obligations_remaining_applicable", ["OBL-999"], "Dangling"),
            ("evidence_requirements.json", "obligation_id", "OBL-999", "Dangling"),
            ("hindi_comparison.json", "english_page_indices", [71], "Invalid English counterpart"),
            ("provisions.jsonl", "page_index", "70-69", "Invalid page"),
        ]
        for name, key, value, message in cases:
            with self.subTest(name=name, key=key):
                members = fixture()
                data = json.loads(members[name])
                row = data[0] if isinstance(data, list) else data
                row[key] = value
                members[name] = importer.encoded(data)
                with self.assertRaisesRegex(ValueError, message):
                    importer.validate(members)
        members = fixture()
        members["page_coverage.csv"] = members["page_coverage.csv"].replace(b"PROV-0062", b"PROV-9999", 1)
        with self.assertRaisesRegex(ValueError, "Dangling reference in page"):
            importer.validate(members)

    def test_path_traversal_and_zip_disagreement(self):
        members = fixture()
        data = json.loads(members["source_manifest.json"])
        data[0]["relative_path"] = "../a.pdf"
        members["source_manifest.json"] = importer.encoded(data)
        with self.assertRaisesRegex(ValueError, "Unsafe package path"):
            importer.validate(members)
        with TemporaryDirectory() as directory:
            base = Path(directory)
            package = base / "package"
            package.mkdir()
            (package / "a").write_bytes(b"a")
            archive = base / "package.zip"
            for name, content, error in (("package/../a", b"a", "Unsafe package path"),
                                         ("package/a", b"different", "disagree")):
                with ZipFile(archive, "w") as output:
                    output.writestr(name, content)
                with self.assertRaisesRegex(ValueError, error):
                    importer.package_members(package, archive)


DOWNLOADS = Path(__file__).resolve().parents[1] / "local/legal-sources"
PACKAGE = DOWNLOADS / importer.NAME
ZIP = DOWNLOADS / f"{importer.NAME}_CLEAN.zip"


@unittest.skipUnless(PACKAGE.is_dir() and ZIP.is_file(), "Supplied corpus unavailable")
class SuppliedCorpusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.release, cls.outputs = importer.build_release(PACKAGE, ZIP, importer.ROOT)

    def test_read_only_import_and_exact_replay(self):
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "candidate"
            self.assertEqual(importer.stage(PACKAGE, ZIP, destination, importer.ROOT), (self.release, "IMPORTED"))
            self.assertEqual(importer.stage(PACKAGE, ZIP, destination, importer.ROOT), (self.release, "REPLAY_VERIFIED"))
            manifest = json.loads((destination / "release_manifest.json").read_bytes())
            self.assertEqual(manifest.pop("release_sha256"), importer.digest(importer.encoded(manifest)))
            for name, digest in manifest["output_sha256"].items():
                self.assertEqual(importer.digest((destination / name).read_bytes()), digest)
            report = destination / "import_validation_report.json"
            report.write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "Existing output preserved"):
                importer.stage(PACKAGE, ZIP, destination, importer.ROOT)
            self.assertEqual(report.read_bytes(), b"changed")

    def test_quarantine_overlay_dates_and_unresolved_questions(self):
        report = json.loads(self.outputs["import_validation_report.json"])
        self.assertEqual(report["record_counts"], importer.EXPECTED)
        self.assertEqual(report["repository_matches"], 41)
        self.assertEqual(report["executable_predicates"], 0)
        overlay = json.loads(self.outputs["proposed_overlay.json"])
        self.assertFalse(overlay["applied"])
        issues = {row["issue_id"]: row for row in overlay["entries"]}
        for key in ("OBL-017", "EXM-009"):
            row = issues["rule26g-link:" + key]
            self.assertIn("PROV-0081", row["original"]["linked_provision_ids"])
            self.assertIn("PROV-0084", row["proposal"]["linked_provision_ids"])
            self.assertTrue(row["blocks_execution"])
        self.assertIn("net quantity", issues["rule26g-retained-quantity"]["proposal"]["required_duty_for_review"])
        date_versions = issues["manufacture-date-versions"]["proposal"]
        self.assertTrue({"PROV-0098", "PROV-0099"} <= set(date_versions["separate"]))
        self.assertIsNone(date_versions["selected_effective_date"])
        dates = issues["gsr418-date-conflict"]
        self.assertEqual(dates["proposal"]["instrument_date"], "2026-05-29")
        self.assertEqual(dates["proposal"]["publication_date"], "2026-06-01")
        self.assertEqual(dates["original"]["amendment"]["commencement_date"], "2026-06-01")
        self.assertIsNone(dates["proposal"]["selected_effective_date"])
        self.assertEqual(report["quarantine_counts"]["visual-coverage"], 27)
        self.assertEqual(report["quarantine_counts"]["evidence-planning"], 23)
        self.assertIn("amendment-edge:AMD-002", issues)
        self.assertIn("exemption-scope:EXM-010", issues)
        self.assertIn("exemption-scope:EXM-011", issues)
        questions = {row["question_id"]: row for row in json.loads(self.outputs["unresolved_questions.json"])}
        self.assertEqual(questions.keys(), importer.QUESTIONS)
        self.assertTrue(all(row["status"] == "OPEN" and row["linked_record_ids"] for row in questions.values()))
        self.assertEqual(len(questions["UQ-001"]["supplemental_sources"]), 2)
        self.assertIn("EXM-005", questions["UQ-005"]["linked_record_ids"])
        raw = (PACKAGE / "obligations.json").read_bytes()
        self.assertEqual(self.outputs["original/obligations.json"], raw)
        self.assertEqual([row["original"] for row in json.loads(self.outputs["canonical_obligations.json"])], json.loads(raw))

    def test_all_original_amendments_and_exact_quarantine_membership(self):
        original = json.loads((PACKAGE / "amendment_history.json").read_bytes())
        canonical = json.loads(self.outputs["canonical_amendments.json"])
        self.assertEqual([row["original"] for row in canonical], original)
        observed = tuple((row["original"]["amendment_id"], row["original"]["operation"],
                          row["normalized"]["operation_classification"]) for row in canonical)
        self.assertEqual(observed, AMENDMENT_CASES)
        expected = {key for key, _, classification in AMENDMENT_CASES if classification == "MULTIPLE_OPERATIONS"} | {"AMD-002"}
        quarantine = json.loads(self.outputs["quarantine_inventory.json"])["entries"]
        self.assertEqual({row["original"]["amendment_id"] for row in quarantine
                          if row["issue_id"].startswith("amendment-edge:") and row["blocks_execution"]}, expected)


if __name__ == "__main__":
    unittest.main()
